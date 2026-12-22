import type { Listing } from "@listing-validator/types";

/** Sample marketplace listing shown on the homepage and preloadable in /check?demo=1 */
export const DEMO_LISTING_INPUT = {
  title: "2016 Honda Accord EX — garage kept, like new",
  price: "8900",
  description:
    "One-owner coupe. Garage kept, no rust, like new interior. Clean title in hand. Asking $8,900 OBO.",
  vin: "1HGCT1B86GA000001",
  sourceUrl: "https://example.com/marketplace/demo-accord",
};

export const DEMO_LISTING: Listing = {
  id: "demo-listing",
  userId: null,
  title: DEMO_LISTING_INPUT.title,
  price: 8900,
  description: DEMO_LISTING_INPUT.description,
  vin: DEMO_LISTING_INPUT.vin,
  sourceUrl: DEMO_LISTING_INPUT.sourceUrl,
  status: "completed",
  error: null,
  images: [],
  createdAt: new Date(0).toISOString(),
  updatedAt: new Date(0).toISOString(),
  report: {
    riskScore: 42,
    confidence: 0.64,
    summary:
      "Sample report: photos look usable, optimistic seller claims stay unclear without a live vision model, and the VIN text should be cross-checked against NHTSA on a real run.",
    flags: [
      {
        code: "few_images",
        severity: "medium",
        message: "Fewer than 3 readable photos; damage and angle coverage may be limited.",
      },
      {
        code: "open_recalls",
        severity: "medium",
        message: "NHTSA often lists recall campaigns for popular Accords — always verify on a live check.",
      },
    ],
    claimChecks: [
      {
        claim: "no rust",
        verdict: "unclear",
        detail: "Demo mode records the claim. A live check can compare it with the photos.",
      },
      {
        claim: "like new claim",
        verdict: "unclear",
        detail: "Demo mode records the claim. A live check can compare it with the photos.",
      },
      {
        claim: "garage kept claim",
        verdict: "unclear",
        detail: "Demo mode records the claim. A live check can compare it with the photos.",
      },
    ],
    attributeChecks: [
      {
        attribute: "trim",
        expected: "EX",
        source: "vin",
        listingMatch: true,
        photoEvidence: "unclear",
        detail: "VIN trim is EX. Photos would be checked for EX badging when a vision model is enabled.",
      },
      {
        attribute: "color",
        expected: null,
        source: "listing",
        listingMatch: null,
        photoEvidence: "unclear",
        detail: "No exterior color named in the demo listing text. Paint color is never in the VIN.",
      },
    ],
    vinMatch: {
      checked: true,
      matchesListing: true,
      decoded: {
        make: "Honda",
        model: "Accord",
        modelYear: "2016",
        bodyClass: "Coupe",
        trim: "EX",
        driveType: "4x2",
        doors: "2",
        fuelType: "Gasoline",
      },
      attributeChecks: [],
    },
    recalls: {
      checked: true,
      count: 3,
      parkIt: false,
      parkOutside: false,
      campaigns: [
        {
          campaignNumber: "DEMO-0001",
          component: "AIR BAGS",
          summary: "Demo recall summary for sample report only.",
          parkIt: false,
          parkOutside: false,
        },
      ],
    },
    vehicleProfile: {
      checked: true,
      identitySource: "vin",
      year: "2016",
      make: "Honda",
      model: "Accord",
      trim: "EX",
      equipment: [
        { name: "Rear visibility camera", status: "Standard", source: "nhtsa_vpic" },
        { name: "Electronic stability control", status: "Standard", source: "nhtsa_vpic" },
      ],
      safety: {
        description: "2016 Honda Accord 2 DR",
        overall: "5",
        frontal: "5",
        side: "5",
        rollover: "4",
      },
      safetyVariants: [
        { label: "2016 Honda Accord 2 DR", source: "nhtsa_ncap", vehicleId: "demo", matched: true },
      ],
      epaConfigurations: [],
      epaMatch: null,
      sources: [
        {
          name: "NHTSA vPIC",
          ok: true,
          detail: "Demo catalog snapshot. A live check queries NHTSA and EPA.",
        },
      ],
      note: "Catalog facts come from public NHTSA and EPA records for this year, make, and model. They describe factory patterns and tested variants, not this vehicle's history or title.",
    },
    modelIssues: {
      checked: true,
      complaintCount: 120,
      crashCount: 4,
      fireCount: 1,
      injuryCount: 2,
      deathCount: 0,
      topComponents: [
        { component: "Electrical System", count: 28 },
        { component: "Engine", count: 19 },
      ],
      note: "Complaint totals are for the make/model/year, not proof this VIN has those problems.",
    },
    imageFindings: [
      "front.jpg: 1280×720 JPEG.",
      "side.jpg: 1280×720 JPEG.",
      "Demo mode does not upload files — run a real check to inspect your photos.",
    ],
    historyChecked: false,
    titleVerified: false,
    disclaimer:
      "This is an AI risk assessment, not a certified inspection or title verification. Vehicle history and title status were not checked.",
  },
};
