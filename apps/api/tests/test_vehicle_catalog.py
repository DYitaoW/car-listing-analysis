import pytest

from listing_validator_api.analysis import analyze_listing, _equipment_checks
from listing_validator_api.nhtsa import equipment_from_vpic
from listing_validator_api.schemas import (
    CatalogSource,
    CatalogVariant,
    EquipmentItem,
    SafetyRating,
    VehicleProfile,
    VinDecoded,
)
from listing_validator_api.vehicle_catalog import (
    pick_ncap_model,
    pick_safety_variant,
    safety_from_detail,
)
from listing_validator_api.vision import ImagePayload

from test_analysis import _noise, _payload, _png


def test_vpic_equipment_keeps_reported_features_and_skips_blanks():
    items = equipment_from_vpic(
        {
            "BlindSpotMon": "Standard",
            "AdaptiveCruiseControl": "Optional",
            "BackupCamera": "",
            "ESC": "Not Applicable",
            "RearVisibilitySystem": "Standard",
            "TPMS": "Direct",
        }
    )
    by_name = {item.name: item.status for item in items}
    assert by_name["Blind-spot monitoring"] == "Standard"
    assert by_name["Adaptive cruise control"] == "Optional"
    assert by_name["Rear visibility camera"] == "Standard"
    assert by_name["Tire pressure monitoring"] == "Direct"
    assert "Backup camera" not in by_name
    assert "Electronic stability control" not in by_name


def test_ncap_model_prefers_trim_and_cab_hints():
    honda = ["ACCORD", "ACCORD HYBRID", "CIVIC", "CIVIC TYPE R"]
    assert pick_ncap_model(honda, "Civic") == "CIVIC"
    assert pick_ncap_model(honda, "Civic", trim="Type R") == "CIVIC TYPE R"
    assert pick_ncap_model(honda, "Accord", fuel="Hybrid") == "ACCORD HYBRID"

    ford = ["F-150 REGULAR CAB", "F-150 SUPER CREW", "F-150 SUPERCAB"]
    assert (
        pick_ncap_model(ford, "F-150", cab="Crew/Super Crew/Crew Max") == "F-150 SUPER CREW"
    )


def test_listing_sedan_hint_does_not_pick_the_coupe():
    from listing_validator_api.vehicle_catalog import _hints_from_listing

    hints = _hints_from_listing("2018 Honda Civic LX sedan")
    variants = [
        {"VehicleDescription": "2018 Honda Civic 2 DR FWD", "VehicleId": 1},
        {"VehicleDescription": "2018 Honda Civic 4 DR FWD", "VehicleId": 2},
        {"VehicleDescription": "2018 Honda Civic 5 HB FWD", "VehicleId": 3},
    ]
    picked = pick_safety_variant(
        variants, doors=hints.doors, drive=hints.drive_type, body=hints.body_class
    )
    assert picked is not None and picked["VehicleId"] == 2


def test_safety_variant_matches_doors_and_drive():
    variants = [
        {"VehicleDescription": "2018 Honda Civic 2 DR FWD", "VehicleId": 1},
        {"VehicleDescription": "2018 Honda Civic 4 DR FWD", "VehicleId": 2},
        {"VehicleDescription": "2018 Honda Civic 5 HB FWD", "VehicleId": 3},
    ]
    sedan = pick_safety_variant(variants, doors="4", drive="4x2", body="Sedan")
    hatch = pick_safety_variant(variants, doors="4", drive="FWD", body="Hatchback")
    assert sedan is not None and sedan["VehicleId"] == 2
    assert hatch is not None and hatch["VehicleId"] == 3


def test_safety_detail_maps_star_ratings():
    rating = safety_from_detail(
        {
            "VehicleId": 12636,
            "VehicleDescription": "2018 Honda Civic 4 DR FWD",
            "OverallRating": "5",
            "OverallFrontCrashRating": "5",
            "OverallSideCrashRating": "5",
            "RolloverRating": "4",
            "NHTSAElectronicStabilityControl": "Standard",
            "NHTSAForwardCollisionWarning": "Optional",
            "NHTSALaneDepartureWarning": "Not Rated",
        }
    )
    assert rating.overall == "5"
    assert rating.forward_collision_warning == "Optional"
    assert rating.lane_departure_warning == "Not Rated"


def test_listing_denial_of_standard_camera_is_a_conflict():
    checks = _equipment_checks(
        "Clean sedan, no backup camera.",
        [EquipmentItem(name="Rear visibility camera", status="Standard", source="nhtsa_vpic")],
        source="vin",
    )
    assert len(checks) == 1
    assert checks[0].listing_match is False
    assert "Standard" in checks[0].detail


@pytest.mark.asyncio
async def test_analysis_attaches_catalog_profile_and_flags_equipment_conflict(monkeypatch):
    async def fake_decode(_vin: str) -> VinDecoded:
        return VinDecoded(
            make="Honda",
            model="Accord",
            model_year="2018",
            trim="Sport",
            equipment=[
                EquipmentItem(name="Rear visibility camera", status="Standard", source="nhtsa_vpic")
            ],
        )

    async def fake_recalls(_make: str, _model: str, _year: str):
        from listing_validator_api.schemas import RecallsInfo

        return RecallsInfo(checked=True, count=0)

    async def fake_issues(*_a, **_k):
        from listing_validator_api.schemas import ModelIssuesInfo

        return ModelIssuesInfo(checked=True, complaint_count=0)

    async def fake_profile(_decoded, _text) -> VehicleProfile:
        return VehicleProfile(
            checked=True,
            identity_source="vin",
            year="2018",
            make="Honda",
            model="Accord",
            trim="Sport",
            equipment=[
                EquipmentItem(name="Rear visibility camera", status="Standard", source="nhtsa_vpic")
            ],
            safety=SafetyRating(
                description="2018 Honda Accord 4 DR FWD",
                overall="5",
                frontal="5",
                side="5",
                rollover="5",
            ),
            safety_variants=[
                CatalogVariant(
                    label="2018 Honda Accord 4 DR FWD",
                    source="nhtsa_ncap",
                    vehicle_id="12650",
                    matched=True,
                )
            ],
            sources=[CatalogSource(name="NHTSA vPIC", ok=True, detail="decoded")],
        )

    monkeypatch.setattr("listing_validator_api.analysis.decode_vin", fake_decode)
    monkeypatch.setattr("listing_validator_api.analysis.fetch_recalls", fake_recalls)
    monkeypatch.setattr("listing_validator_api.analysis.fetch_model_issues", fake_issues)
    monkeypatch.setattr("listing_validator_api.analysis.fetch_vehicle_profile", fake_profile)

    photo = _payload(_png((640, 480), _noise))
    report = await analyze_listing(
        title="2018 Honda Accord Sport",
        description="Sport sedan, no backup camera, garage kept.",
        price=17000,
        vin="1HGCV1F34JA000001",
        images=[photo, photo, photo],
    )
    assert report.vehicle_profile.checked is True
    assert report.vehicle_profile.safety is not None
    assert report.vehicle_profile.safety.overall == "5"
    assert any(flag.code.startswith("equipment_conflict_") for flag in report.flags)
    assert "5-star" in report.summary
    assert report.history_checked is False
    assert report.title_verified is False
    assert any("Public vehicle catalog" in line for line in report.image_findings)
