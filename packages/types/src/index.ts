/** Shared API contract types for web + mobile clients. */

export type ListingStatus = "pending" | "processing" | "completed" | "failed";

export type ClaimVerdict = "supported" | "contradicted" | "unclear";

export type PhotoEvidence = "supported" | "contradicted" | "unclear" | "not_applicable";

export interface ClaimCheck {
  claim: string;
  verdict: ClaimVerdict;
  detail: string;
}

export interface AttributeCheck {
  attribute: string;
  expected: string | null;
  source: "vin" | "listing";
  listingMatch: boolean | null;
  photoEvidence: PhotoEvidence;
  detail: string;
}

export interface RiskFlag {
  code: string;
  severity: "low" | "medium" | "high";
  message: string;
}

export interface EquipmentItem {
  name: string;
  status: string;
  source: string;
}

export interface VinDecoded {
  make?: string;
  model?: string;
  modelYear?: string;
  bodyClass?: string;
  trim?: string;
  series?: string;
  driveType?: string;
  doors?: string;
  fuelType?: string;
  displacementL?: string;
  engineCylinders?: string;
  engineHp?: string;
  transmission?: string;
  plantCity?: string;
  plantState?: string;
  plantCountry?: string;
  vehicleType?: string;
  errorText?: string;
  transmissionSpeeds?: string;
  engineModel?: string;
  engineConfiguration?: string;
  turbo?: string;
  electrificationLevel?: string;
  fuelTypeSecondary?: string;
  seats?: string;
  gvwr?: string;
  bodyCabType?: string;
  wheelbaseIn?: string;
  manufacturer?: string;
  equipment?: EquipmentItem[];
}

export interface CatalogVariant {
  label: string;
  source: string;
  vehicleId?: string | null;
  matched: boolean;
}

export interface SafetyRating {
  vehicleId?: string | null;
  description?: string | null;
  overall?: string | null;
  frontal?: string | null;
  side?: string | null;
  rollover?: string | null;
  electronicStabilityControl?: string | null;
  forwardCollisionWarning?: string | null;
  laneDepartureWarning?: string | null;
}

export interface EpaMatch {
  vehicleId?: string | null;
  label?: string | null;
  cityMpg?: string | null;
  highwayMpg?: string | null;
  combinedMpg?: string | null;
  fuelType?: string | null;
  drive?: string | null;
  transmission?: string | null;
  displacementL?: string | null;
}

export interface CatalogSource {
  name: string;
  ok: boolean;
  detail: string;
}

export interface VehicleProfile {
  checked: boolean;
  identitySource: "vin" | "listing" | "none";
  year?: string | null;
  make?: string | null;
  model?: string | null;
  trim?: string | null;
  equipment: EquipmentItem[];
  safety?: SafetyRating | null;
  safetyVariants: CatalogVariant[];
  epaConfigurations: CatalogVariant[];
  epaMatch?: EpaMatch | null;
  sources: CatalogSource[];
  note: string;
}

export interface AnalysisReport {
  riskScore: number;
  confidence: number;
  summary: string;
  flags: RiskFlag[];
  claimChecks: ClaimCheck[];
  attributeChecks: AttributeCheck[];
  vinMatch: {
    checked: boolean;
    matchesListing: boolean | null;
    decoded?: VinDecoded;
    attributeChecks?: AttributeCheck[];
  };
  recalls: {
    checked: boolean;
    count: number;
    parkIt: boolean;
    parkOutside: boolean;
    campaigns?: Array<{
      campaignNumber?: string;
      component?: string;
      summary?: string;
      consequence?: string;
      parkIt?: boolean;
      parkOutside?: boolean;
    }>;
  };
  modelIssues: {
    checked: boolean;
    complaintCount: number;
    crashCount: number;
    fireCount: number;
    injuryCount: number;
    deathCount: number;
    topComponents: Array<{ component: string; count: number }>;
    note: string;
  };
  vehicleProfile?: VehicleProfile;
  imageFindings: string[];
  historyChecked: false;
  titleVerified: false;
  disclaimer: string;
}

export interface ListingImage {
  id: string;
  path: string;
  contentType: string;
}

export interface Listing {
  id: string;
  userId?: string | null;
  title: string;
  price: number | null;
  description: string;
  vin: string | null;
  sourceUrl: string | null;
  status: ListingStatus;
  error: string | null;
  images: ListingImage[];
  report: AnalysisReport | null;
  createdAt: string;
  updatedAt: string;
}

export interface ListingSummary {
  id: string;
  title: string;
  price: number | null;
  status: ListingStatus;
  riskScore: number | null;
  createdAt: string;
  updatedAt: string;
}

export interface AuthUser {
  id: string;
  email: string | null;
  authRequired: boolean;
}

export interface CreateListingRequest {
  title: string;
  description: string;
  price?: number | null;
  vin?: string | null;
  sourceUrl?: string | null;
}

export interface MarketplaceImportRequest {
  url: string;
}

export interface MarketplaceImportResult {
  sourceUrl: string;
  title: string;
  description: string;
  price: number | null;
  vin: string | null;
  imageUrls: string[];
  warnings: string[];
  partial: boolean;
}
