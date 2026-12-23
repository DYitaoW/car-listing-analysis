from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from pydantic.alias_generators import to_camel


ClaimVerdict = Literal["supported", "contradicted", "unclear"]
ListingStatus = Literal["pending", "processing", "completed", "failed"]
Severity = Literal["low", "medium", "high"]


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
    )


class ClaimCheck(CamelModel):
    claim: str
    verdict: ClaimVerdict
    detail: str


class RiskFlag(CamelModel):
    code: str
    severity: Severity
    message: str


class EquipmentItem(CamelModel):
    """Factory equipment reported by a public source. Blank source fields are omitted."""

    name: str
    status: str
    source: str


class VinDecoded(CamelModel):
    make: str | None = None
    model: str | None = None
    model_year: str | None = None
    body_class: str | None = None
    trim: str | None = None
    series: str | None = None
    drive_type: str | None = None
    doors: str | None = None
    fuel_type: str | None = None
    displacement_l: str | None = None
    engine_cylinders: str | None = None
    engine_hp: str | None = None
    transmission: str | None = None
    plant_city: str | None = None
    plant_state: str | None = None
    plant_country: str | None = None
    vehicle_type: str | None = None
    error_text: str | None = None
    transmission_speeds: str | None = None
    engine_model: str | None = None
    engine_configuration: str | None = None
    turbo: str | None = None
    electrification_level: str | None = None
    fuel_type_secondary: str | None = None
    seats: str | None = None
    gvwr: str | None = None
    body_cab_type: str | None = None
    wheelbase_in: str | None = None
    manufacturer: str | None = None
    equipment: list[EquipmentItem] = Field(default_factory=list)


PhotoEvidence = Literal["supported", "contradicted", "unclear", "not_applicable"]
AttributeSource = Literal["vin", "listing"]


class AttributeCheck(CamelModel):
    """Cross-check a VIN- or listing-derived attribute against text and/or photos."""

    attribute: str
    expected: str | None = None
    source: AttributeSource
    listing_match: bool | None = None
    photo_evidence: PhotoEvidence = "unclear"
    detail: str


class VinMatch(CamelModel):
    checked: bool
    matches_listing: bool | None = None
    decoded: VinDecoded | None = None
    attribute_checks: list[AttributeCheck] = Field(default_factory=list)


class RecallCampaign(CamelModel):
    campaign_number: str | None = None
    component: str | None = None
    summary: str | None = None
    consequence: str | None = None
    park_it: bool = False
    park_outside: bool = False


class RecallsInfo(CamelModel):
    checked: bool
    count: int = 0
    park_it: bool = False
    park_outside: bool = False
    campaigns: list[RecallCampaign] = Field(default_factory=list)


class ComplaintComponent(CamelModel):
    component: str
    count: int


class ModelIssuesInfo(CamelModel):
    """NHTSA owner-complaint signals for this make/model/year (not VIN-specific history)."""

    checked: bool
    complaint_count: int = 0
    crash_count: int = 0
    fire_count: int = 0
    injury_count: int = 0
    death_count: int = 0
    top_components: list[ComplaintComponent] = Field(default_factory=list)
    note: str = (
        "Complaint totals are for the make/model/year, not proof this VIN has those problems."
    )


class CatalogVariant(CamelModel):
    label: str
    source: str
    vehicle_id: str | None = None
    matched: bool = False


class SafetyRating(CamelModel):
    vehicle_id: str | None = None
    description: str | None = None
    overall: str | None = None
    frontal: str | None = None
    side: str | None = None
    rollover: str | None = None
    electronic_stability_control: str | None = None
    forward_collision_warning: str | None = None
    lane_departure_warning: str | None = None


class EpaMatch(CamelModel):
    vehicle_id: str | None = None
    label: str | None = None
    city_mpg: str | None = None
    highway_mpg: str | None = None
    combined_mpg: str | None = None
    fuel_type: str | None = None
    drive: str | None = None
    transmission: str | None = None
    displacement_l: str | None = None


class CatalogSource(CamelModel):
    name: str
    ok: bool
    detail: str


class VehicleProfile(CamelModel):
    """Public year/make/model catalog facts. Not a title or history report."""

    checked: bool = False
    identity_source: Literal["vin", "listing", "none"] = "none"
    year: str | None = None
    make: str | None = None
    model: str | None = None
    trim: str | None = None
    equipment: list[EquipmentItem] = Field(default_factory=list)
    safety: SafetyRating | None = None
    safety_variants: list[CatalogVariant] = Field(default_factory=list)
    epa_configurations: list[CatalogVariant] = Field(default_factory=list)
    epa_match: EpaMatch | None = None
    sources: list[CatalogSource] = Field(default_factory=list)
    note: str = (
        "Catalog facts come from public NHTSA and EPA records for this year, make, and model. "
        "They describe factory patterns and tested variants, not this vehicle's history or title."
    )


class AnalysisReport(CamelModel):
    risk_score: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    summary: str
    flags: list[RiskFlag]
    claim_checks: list[ClaimCheck]
    attribute_checks: list[AttributeCheck] = Field(default_factory=list)
    vin_match: VinMatch
    recalls: RecallsInfo
    model_issues: ModelIssuesInfo = Field(
        default_factory=lambda: ModelIssuesInfo(checked=False)
    )
    vehicle_profile: VehicleProfile = Field(default_factory=VehicleProfile)
    image_findings: list[str] = Field(default_factory=list)
    history_checked: Literal[False] = False
    title_verified: Literal[False] = False
    disclaimer: str = (
        "This is an AI risk assessment, not a certified inspection or title verification. "
        "Vehicle history and title status were not checked."
    )


class ListingImageOut(CamelModel):
    id: str
    path: str
    content_type: str


class ListingCreate(CamelModel):
    title: str = Field(min_length=1, max_length=512)
    description: str = Field(min_length=1)
    price: float | None = None
    vin: str | None = Field(default=None, max_length=32)
    source_url: HttpUrl | None = None


class MarketplaceImportRequest(CamelModel):
    url: str = Field(min_length=8, max_length=2048)


class MarketplaceImportOut(CamelModel):
    source_url: str
    title: str
    description: str
    price: float | None = None
    vin: str | None = None
    image_urls: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    partial: bool = False


class ImageUrlsIn(CamelModel):
    urls: list[str] = Field(default_factory=list, max_length=12)


class ListingOut(CamelModel):
    id: str
    user_id: str | None = None
    title: str
    price: float | None
    description: str
    vin: str | None
    source_url: str | None
    status: ListingStatus
    error: str | None
    images: list[ListingImageOut]
    report: AnalysisReport | None
    created_at: datetime
    updated_at: datetime


class ListingSummaryOut(CamelModel):
    id: str
    title: str
    price: float | None
    status: ListingStatus
    risk_score: int | None = None
    created_at: datetime
    updated_at: datetime


class MeOut(CamelModel):
    id: str
    email: str | None = None
    auth_required: bool


class HealthOut(CamelModel):
    status: str
    storage: Literal["supabase", "local"]
    llm_provider: str
    job_backend: str
    auth: Literal["required", "optional", "disabled"]
