"""Public vehicle catalog lookups for trims, variants, equipment, and ratings.

Sources:
- NHTSA vPIC: VIN factory specs and equipment already decoded by ``nhtsa.decode_vin``,
  plus make/model lists used when a listing has no VIN.
- NHTSA NCAP SafetyRatings: crash-tested body/drive variants and star ratings.
- EPA FuelEconomy.gov: powertrain configurations and MPG. The live service is
  optional; a failed lookup does not fail the analysis.
"""

from __future__ import annotations

import asyncio
import csv
import io
import re
import zipfile
from typing import Any
from urllib.parse import quote

import httpx

from listing_validator_api.nhtsa import _HEADERS, _clean
from listing_validator_api.schemas import (
    CatalogSource,
    CatalogVariant,
    EpaMatch,
    EquipmentItem,
    SafetyRating,
    VehicleProfile,
    VinDecoded,
)

VPIC_MAKES_URL = "https://vpic.nhtsa.dot.gov/api/vehicles/GetMakesForVehicleType/{vehicle_type}?format=json"
VPIC_MODELS_URL = (
    "https://vpic.nhtsa.dot.gov/api/vehicles/GetModelsForMakeYear/make/{make}/modelyear/{year}?format=json"
)
NCAP_MODELS_URL = "https://api.nhtsa.gov/SafetyRatings/modelyear/{year}/make/{make}?format=json"
NCAP_VARIANTS_URL = (
    "https://api.nhtsa.gov/SafetyRatings/modelyear/{year}/make/{make}/model/{model}?format=json"
)
NCAP_DETAIL_URL = "https://api.nhtsa.gov/SafetyRatings/VehicleId/{vehicle_id}?format=json"
EPA_MODELS_URL = "https://www.fueleconomy.gov/ws/rest/vehicle/menu/model"
EPA_OPTIONS_URL = "https://www.fueleconomy.gov/ws/rest/vehicle/menu/options"
EPA_VEHICLE_URL = "https://www.fueleconomy.gov/ws/rest/vehicle/{vehicle_id}"
EPA_CSV_ZIP_URL = "https://www.fueleconomy.gov/feg/epadata/vehicles.csv.zip"

_YEAR_RE = re.compile(r"\b((?:19[89]\d)|(?:20[0-3]\d))\b")
_MAKE_TYPES = ("car", "truck", "multipurpose passenger vehicle")
_makes_cache: list[str] | None = None
_epa_rows_cache: list[dict[str, str]] | None = None
_cache_lock = asyncio.Lock()


def _norm(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def _tokens(value: str | None) -> set[str]:
    return {part for part in re.split(r"[^a-z0-9]+", (value or "").lower()) if part}


async def _get_json(client: httpx.AsyncClient, url: str, **kwargs: Any) -> Any:
    resp = await client.get(url, headers=_HEADERS, **kwargs)
    resp.raise_for_status()
    return resp.json()


def _year_from_text(text: str) -> str | None:
    match = _YEAR_RE.search(text)
    return match.group(1) if match else None


def _phrase_in_text(text: str, phrase: str) -> bool:
    if not phrase:
        return False
    pattern = re.escape(phrase.lower()).replace(r"\-", r"[\s\-]*").replace(r"\ ", r"[\s\-]*")
    return re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", text.lower()) is not None


async def _load_makes(client: httpx.AsyncClient) -> list[str]:
    global _makes_cache
    if _makes_cache is not None:
        return _makes_cache
    async with _cache_lock:
        if _makes_cache is not None:
            return _makes_cache
        names: set[str] = set()
        for vehicle_type in _MAKE_TYPES:
            payload = await _get_json(client, VPIC_MAKES_URL.format(vehicle_type=quote(vehicle_type)))
            for row in payload.get("Results") or []:
                name = _clean(row.get("MakeName") or row.get("Make_Name"))
                if name:
                    names.add(name)
        _makes_cache = sorted(names, key=len, reverse=True)
        return _makes_cache


async def resolve_listing_identity(listing_text: str) -> tuple[str, str, str] | None:
    """Best-effort year/make/model from listing text using NHTSA vPIC name lists."""
    year = _year_from_text(listing_text)
    if not year:
        return None
    async with httpx.AsyncClient(timeout=20.0) as client:
        makes = await _load_makes(client)
        make = next((name for name in makes if _phrase_in_text(listing_text, name)), None)
        if not make:
            return None
        payload = await _get_json(
            client,
            VPIC_MODELS_URL.format(make=quote(make), year=quote(year)),
        )
        models = [
            _clean(row.get("Model_Name") or row.get("ModelName"))
            for row in payload.get("Results") or []
        ]
        models = [name for name in models if name]
        models.sort(key=len, reverse=True)
        model = next((name for name in models if _phrase_in_text(listing_text, name)), None)
        if not model:
            return None
        return year, make, model


def pick_ncap_model(
    models: list[str],
    decoded_model: str,
    *,
    trim: str | None = None,
    series: str | None = None,
    cab: str | None = None,
    fuel: str | None = None,
) -> str | None:
    target = _norm(decoded_model)
    if not target or not models:
        return None
    hints = " ".join(part for part in (trim, series, cab, fuel, decoded_model) if part).lower()
    scored: list[tuple[int, str]] = []
    for model in models:
        normalized = _norm(model)
        if not normalized:
            continue
        if normalized == target:
            score = 40
        elif normalized.startswith(target) or target.startswith(normalized):
            score = 24
        elif target in normalized or normalized in target:
            score = 12
        else:
            continue
        extra = _tokens(model) - _tokens(decoded_model)
        for token in extra:
            hinted = token in hints or token.replace("hev", "hybrid") in hints
            if hinted:
                score += 20
            elif token in {"hybrid", "hev", "electric", "bev", "si", "type"}:
                score -= 8
        if cab:
            cab_l = cab.lower()
            if "crew" in cab_l and "crew" in model.lower():
                score += 10
            if "super" in cab_l and "super" in model.lower():
                score += 4
            if "regular" in cab_l and "regular" in model.lower():
                score += 10
        scored.append((score, model))
    if not scored:
        return None
    scored.sort(key=lambda item: (-item[0], -len(item[1])))
    return scored[0][1]


def pick_safety_variant(
    variants: list[dict[str, Any]],
    *,
    doors: str | None,
    drive: str | None,
    body: str | None,
) -> dict[str, Any] | None:
    if not variants:
        return None
    if len(variants) == 1:
        return variants[0]
    drive_l = (drive or "").lower()
    body_l = (body or "").lower()
    best: tuple[int, dict[str, Any]] | None = None
    for row in variants:
        desc = str(row.get("VehicleDescription") or "")
        desc_l = desc.lower()
        score = 0
        hatch_body = "hatch" in body_l
        hatch_variant = "hb" in desc_l or "hatch" in desc_l
        if hatch_body and hatch_variant:
            score += 12
        elif hatch_body and not hatch_variant:
            score -= 4
        if doors and re.search(rf"\b{re.escape(doors)}\s*dr\b", desc_l):
            score += 6
        if doors == "2" and ("2 dr" in desc_l or "coupe" in desc_l):
            score += 3
        if doors == "4" and "4 dr" in desc_l and not hatch_body:
            score += 3
        wants_awd = any(tok in drive_l for tok in ("awd", "4wd", "4x4", "all wheel"))
        wants_2wd = any(tok in drive_l for tok in ("4x2", "fwd", "rwd", "2wd"))
        if wants_awd and any(tok in desc_l for tok in ("awd", "4wd", "4x4")):
            score += 6
        if wants_2wd and any(tok in desc_l for tok in ("fwd", "rwd", "2wd")):
            score += 4
        if wants_2wd and any(tok in desc_l for tok in ("awd", "4wd", "4x4")):
            score -= 4
        if best is None or score > best[0]:
            best = (score, row)
    return best[1] if best else variants[0]


def _rating_value(value: object) -> str | None:
    text = _clean(value)
    if not text or text.lower() in {"not rated", "n/a"}:
        return None
    return text


def safety_from_detail(row: dict[str, Any]) -> SafetyRating:
    return SafetyRating(
        vehicle_id=_clean(row.get("VehicleId")),
        description=_clean(row.get("VehicleDescription")),
        overall=_rating_value(row.get("OverallRating")),
        frontal=_rating_value(row.get("OverallFrontCrashRating")),
        side=_rating_value(row.get("OverallSideCrashRating")),
        rollover=_rating_value(row.get("RolloverRating")),
        electronic_stability_control=_clean(row.get("NHTSAElectronicStabilityControl")),
        forward_collision_warning=_clean(row.get("NHTSAForwardCollisionWarning")),
        lane_departure_warning=_clean(row.get("NHTSALaneDepartureWarning")),
    )


def merge_equipment(base: list[EquipmentItem], extra: list[EquipmentItem]) -> list[EquipmentItem]:
    seen = {item.name.lower() for item in base}
    merged = list(base)
    for item in extra:
        if item.name.lower() in seen:
            continue
        seen.add(item.name.lower())
        merged.append(item)
    return merged


def ncap_equipment(rating: SafetyRating) -> list[EquipmentItem]:
    items: list[EquipmentItem] = []
    mapping = {
        "Electronic stability control": rating.electronic_stability_control,
        "Forward collision warning": rating.forward_collision_warning,
        "Lane departure warning": rating.lane_departure_warning,
    }
    for name, status in mapping.items():
        if status:
            items.append(EquipmentItem(name=name, status=status, source="nhtsa_ncap"))
    return items


async def _fetch_safety(
    client: httpx.AsyncClient,
    year: str,
    make: str,
    model: str,
    decoded: VinDecoded | None,
) -> tuple[list[CatalogVariant], SafetyRating | None, str]:
    models_payload = await _get_json(
        client,
        NCAP_MODELS_URL.format(year=quote(year), make=quote(make.lower())),
    )
    model_names = [_clean(row.get("Model")) for row in models_payload.get("Results") or []]
    model_names = [name for name in model_names if name]
    chosen = pick_ncap_model(
        model_names,
        model,
        trim=decoded.trim if decoded else None,
        series=decoded.series if decoded else None,
        cab=decoded.body_cab_type if decoded else None,
        fuel=decoded.fuel_type if decoded else None,
    )
    lookup_model = chosen or model
    variants_payload = await _get_json(
        client,
        NCAP_VARIANTS_URL.format(
            year=quote(year),
            make=quote(make.lower()),
            model=quote(lookup_model.lower()),
        ),
    )
    rows = list(variants_payload.get("Results") or [])
    variants = [
        CatalogVariant(
            label=str(row.get("VehicleDescription") or lookup_model),
            source="nhtsa_ncap",
            vehicle_id=_clean(row.get("VehicleId")),
        )
        for row in rows
        if row.get("VehicleDescription") or row.get("VehicleId")
    ]
    picked = pick_safety_variant(
        rows,
        doors=decoded.doors if decoded else None,
        drive=decoded.drive_type if decoded else None,
        body=decoded.body_class if decoded else None,
    )
    rating = None
    if picked and picked.get("VehicleId") is not None:
        detail_payload = await _get_json(
            client,
            NCAP_DETAIL_URL.format(vehicle_id=quote(str(picked.get("VehicleId")))),
        )
        detail_rows = detail_payload.get("Results") or []
        if detail_rows:
            rating = safety_from_detail(detail_rows[0])
            for variant in variants:
                if variant.vehicle_id and variant.vehicle_id == rating.vehicle_id:
                    variant.matched = True
    detail = (
        f"Matched {rating.description}."
        if rating and rating.description
        else f"{len(variants)} crash-test variant(s) for {year} {make} {lookup_model}."
    )
    if not variants and rating is None:
        detail = f"No NCAP crash-test variants for {year} {make} {model}."
    return variants, rating, detail


def _epa_model_matches(epa_model: str, decoded_model: str, doors: str | None) -> bool:
    epa_n = _norm(epa_model)
    target = _norm(decoded_model)
    if not epa_n or not target:
        return False
    if not (epa_n == target or epa_n.startswith(target) or target in epa_n):
        return False
    if doors == "2" and "4dr" in epa_n:
        return False
    if doors == "4" and "2dr" in epa_n:
        return False
    return True


def _score_epa_row(row: dict[str, str], decoded: VinDecoded | None) -> int:
    if decoded is None:
        return 0
    score = 0
    displ = row.get("displ") or row.get("displacement") or ""
    if decoded.displacement_l and displ:
        try:
            if abs(float(decoded.displacement_l) - float(displ)) < 0.15:
                score += 5
        except ValueError:
            pass
    cylinders = row.get("cylinders") or ""
    if decoded.engine_cylinders and cylinders and decoded.engine_cylinders == cylinders:
        score += 3
    drive = (row.get("drive") or "").lower()
    drive_l = (decoded.drive_type or "").lower()
    if drive and drive_l:
        if any(tok in drive_l for tok in ("awd", "4wd", "4x4")) and any(
            tok in drive for tok in ("awd", "4wd", "4-wheel", "4x4")
        ):
            score += 4
        if any(tok in drive_l for tok in ("4x2", "fwd")) and "front" in drive:
            score += 3
        if "rwd" in drive_l and "rear" in drive:
            score += 3
    trany = (row.get("trany") or row.get("transmission") or "").lower()
    trans = (decoded.transmission or "").lower()
    if trany and trans:
        if "cvt" in trans and ("cvt" in trany or "variable" in trany):
            score += 3
        if "auto" in trans and "auto" in trany:
            score += 2
        if "manual" in trans and ("man" in trany or "manual" in trany):
            score += 3
    return score


def _epa_label(row: dict[str, str]) -> str:
    parts = [
        row.get("model") or row.get("baseModel"),
        row.get("trany") or row.get("transmission"),
        f"{row['displ']}L" if row.get("displ") else None,
        f"{row['cylinders']} cyl" if row.get("cylinders") else None,
        row.get("drive"),
        row.get("fuelType"),
    ]
    return " · ".join(part for part in parts if part)


async def _epa_rest(
    client: httpx.AsyncClient,
    year: str,
    make: str,
    model: str,
    decoded: VinDecoded | None,
) -> tuple[list[CatalogVariant], EpaMatch | None]:
    models_payload = await _get_json(
        client,
        EPA_MODELS_URL,
        params={"year": year, "make": make},
    )
    menu = models_payload if isinstance(models_payload, list) else models_payload.get("menuItem") or []
    if isinstance(menu, dict):
        menu = [menu]
    epa_models = []
    for item in menu:
        text = str(item.get("text") or item.get("value") or "")
        if text and _epa_model_matches(text, model, decoded.doors if decoded else None):
            epa_models.append(text)
    if not epa_models:
        epa_models = [model]
    rows: list[dict[str, str]] = []
    for epa_model in epa_models[:6]:
        options_payload = await _get_json(
            client,
            EPA_OPTIONS_URL,
            params={"year": year, "make": make, "model": epa_model},
        )
        options = options_payload if isinstance(options_payload, list) else options_payload.get("menuItem") or []
        if isinstance(options, dict):
            options = [options]
        for option in options:
            vehicle_id = str(option.get("value") or "")
            label = str(option.get("text") or epa_model)
            detail: dict[str, Any] = {}
            if vehicle_id:
                try:
                    detail = await _get_json(client, EPA_VEHICLE_URL.format(vehicle_id=quote(vehicle_id)))
                except Exception:
                    detail = {}
            rows.append(
                {
                    "id": vehicle_id,
                    "model": epa_model,
                    "label": label,
                    "displ": str(detail.get("displ") or ""),
                    "cylinders": str(detail.get("cylinders") or ""),
                    "drive": str(detail.get("drive") or ""),
                    "trany": str(detail.get("trany") or label),
                    "fuelType": str(detail.get("fuelType") or ""),
                    "city08": str(detail.get("city08") or ""),
                    "highway08": str(detail.get("highway08") or ""),
                    "comb08": str(detail.get("comb08") or ""),
                }
            )
    return _epa_variants_from_rows(rows, decoded)


async def _load_epa_csv(client: httpx.AsyncClient) -> list[dict[str, str]]:
    global _epa_rows_cache
    if _epa_rows_cache is not None:
        return _epa_rows_cache
    async with _cache_lock:
        if _epa_rows_cache is not None:
            return _epa_rows_cache
        resp = await client.get(EPA_CSV_ZIP_URL, headers={"User-Agent": _HEADERS["User-Agent"]})
        resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as archive:
            name = next(item for item in archive.namelist() if item.lower().endswith(".csv"))
            raw = archive.read(name).decode("utf-8", errors="replace")
        _epa_rows_cache = list(csv.DictReader(io.StringIO(raw)))
        return _epa_rows_cache


async def _epa_csv(
    client: httpx.AsyncClient,
    year: str,
    make: str,
    model: str,
    decoded: VinDecoded | None,
) -> tuple[list[CatalogVariant], EpaMatch | None]:
    rows = await _load_epa_csv(client)
    matched_rows: list[dict[str, str]] = []
    for row in rows:
        if str(row.get("year") or "") != str(year):
            continue
        if _norm(row.get("make")) != _norm(make):
            continue
        base = row.get("baseModel") or row.get("model") or ""
        model_name = row.get("model") or ""
        if not (
            _epa_model_matches(base, model, decoded.doors if decoded else None)
            or _epa_model_matches(model_name, model, decoded.doors if decoded else None)
        ):
            continue
        matched_rows.append(
            {
                "id": str(row.get("id") or ""),
                "model": model_name or base,
                "label": _epa_label(row),
                "displ": str(row.get("displ") or ""),
                "cylinders": str(row.get("cylinders") or ""),
                "drive": str(row.get("drive") or ""),
                "trany": str(row.get("trany") or ""),
                "fuelType": str(row.get("fuelType") or ""),
                "city08": str(row.get("city08") or ""),
                "highway08": str(row.get("highway08") or ""),
                "comb08": str(row.get("comb08") or ""),
            }
        )
    return _epa_variants_from_rows(matched_rows, decoded)


def _epa_variants_from_rows(
    rows: list[dict[str, str]],
    decoded: VinDecoded | None,
) -> tuple[list[CatalogVariant], EpaMatch | None]:
    if not rows:
        return [], None
    ranked = sorted(rows, key=lambda row: _score_epa_row(row, decoded), reverse=True)
    best = ranked[0]
    best_score = _score_epa_row(best, decoded)
    variants = [
        CatalogVariant(
            label=row.get("label") or row.get("model") or "EPA configuration",
            source="epa_fueleconomy",
            vehicle_id=row.get("id") or None,
            matched=best_score > 0 and row is best,
        )
        for row in ranked[:12]
    ]
    match = None
    if best_score > 0 or len(ranked) == 1:
        chosen = best if best_score > 0 else ranked[0]
        match = EpaMatch(
            vehicle_id=chosen.get("id") or None,
            label=chosen.get("label") or chosen.get("model"),
            city_mpg=_clean(chosen.get("city08")),
            highway_mpg=_clean(chosen.get("highway08")),
            combined_mpg=_clean(chosen.get("comb08")),
            fuel_type=_clean(chosen.get("fuelType")),
            drive=_clean(chosen.get("drive")),
            transmission=_clean(chosen.get("trany")),
            displacement_l=_clean(chosen.get("displ")),
        )
        if match and len(ranked) == 1:
            variants[0].matched = True
    return variants, match


async def _fetch_epa(
    client: httpx.AsyncClient,
    year: str,
    make: str,
    model: str,
    decoded: VinDecoded | None,
) -> tuple[list[CatalogVariant], EpaMatch | None, CatalogSource]:
    try:
        variants, match = await _epa_rest(client, year, make, model, decoded)
        if variants:
            return variants, match, CatalogSource(
                name="EPA FuelEconomy.gov",
                ok=True,
                detail=f"{len(variants)} powertrain configuration(s) from the EPA menu service.",
            )
    except Exception:
        pass
    try:
        variants, match = await _epa_csv(client, year, make, model, decoded)
        if variants:
            return variants, match, CatalogSource(
                name="EPA FuelEconomy.gov",
                ok=True,
                detail=f"{len(variants)} powertrain configuration(s) from the EPA vehicles CSV.",
            )
        return [], None, CatalogSource(
            name="EPA FuelEconomy.gov",
            ok=False,
            detail="EPA lookup found no configurations for this year, make, and model.",
        )
    except Exception:
        return [], None, CatalogSource(
            name="EPA FuelEconomy.gov",
            ok=False,
            detail="EPA fuel-economy lookup unavailable.",
        )


def _hints_from_listing(text: str) -> VinDecoded:
    lower = text.lower()
    doors = None
    body = None
    if any(token in lower for token in ("coupe", "2-door", "2 door", "two door")):
        doors, body = "2", "Coupe"
    elif "hatch" in lower:
        doors, body = "4", "Hatchback"
    elif any(token in lower for token in ("sedan", "4-door", "4 door", "four door")):
        doors, body = "4", "Sedan"
    drive = None
    if any(token in lower for token in ("awd", "4wd", "4x4", "all-wheel", "all wheel")):
        drive = "AWD"
    elif any(token in lower for token in ("fwd", "front-wheel", "front wheel")):
        drive = "FWD"
    return VinDecoded(doors=doors, body_class=body, drive_type=drive)


async def fetch_vehicle_profile(
    decoded: VinDecoded | None,
    listing_text: str,
) -> VehicleProfile:
    sources: list[CatalogSource] = []
    identity_source: str = "none"
    year = make = model = None
    trim = decoded.trim if decoded else None

    if decoded and decoded.model_year and decoded.make and decoded.model:
        year, make, model = decoded.model_year, decoded.make, decoded.model
        identity_source = "vin"
        sources.append(
            CatalogSource(
                name="NHTSA vPIC",
                ok=True,
                detail="Year, make, model, trim, and factory equipment decoded from the VIN.",
            )
        )
    else:
        try:
            resolved = await resolve_listing_identity(listing_text)
        except Exception as exc:
            return VehicleProfile(
                checked=False,
                sources=[
                    CatalogSource(
                        name="NHTSA vPIC",
                        ok=False,
                        detail=f"Could not resolve year/make/model from the listing ({exc}).",
                    )
                ],
                note="Public catalog lookup needs a decoded VIN or a listing that names year, make, and model.",
            )
        if resolved:
            year, make, model = resolved
            identity_source = "listing"
            sources.append(
                CatalogSource(
                    name="NHTSA vPIC",
                    ok=True,
                    detail="Year, make, and model matched from the listing text against the vPIC catalog.",
                )
            )

    if not (year and make and model):
        return VehicleProfile(
            checked=False,
            sources=sources,
            note="Public catalog lookup needs a decoded VIN or a listing that names year, make, and model.",
        )

    catalog_hints = decoded if decoded is not None else _hints_from_listing(listing_text)
    equipment = list(decoded.equipment) if decoded else []
    variants: list[CatalogVariant] = []
    rating: SafetyRating | None = None
    epa_variants: list[CatalogVariant] = []
    epa_match: EpaMatch | None = None

    async with httpx.AsyncClient(timeout=20.0) as client:
        try:
            variants, rating, detail = await _fetch_safety(client, year, make, model, catalog_hints)
            sources.append(CatalogSource(name="NHTSA NCAP", ok=bool(variants or rating), detail=detail))
            if rating:
                equipment = merge_equipment(equipment, ncap_equipment(rating))
        except Exception as exc:
            sources.append(
                CatalogSource(
                    name="NHTSA NCAP",
                    ok=False,
                    detail=f"Safety-rating lookup failed ({exc}).",
                )
            )
        epa_variants, epa_match, epa_source = await _fetch_epa(client, year, make, model, catalog_hints)
        sources.append(epa_source)

    checked = bool(equipment or variants or rating or epa_variants or identity_source != "none")
    return VehicleProfile(
        checked=checked,
        identity_source=identity_source,  # type: ignore[arg-type]
        year=year,
        make=make,
        model=model,
        trim=trim,
        equipment=equipment,
        safety=rating,
        safety_variants=variants,
        epa_configurations=epa_variants,
        epa_match=epa_match,
        sources=sources,
    )
