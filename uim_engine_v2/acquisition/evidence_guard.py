"""Hard Evidence Guard enforcing provenance, licensing, and disclosure rules."""

from __future__ import annotations

from dataclasses import dataclass

from .schemas import ATTRIBUTION_REQUIRED_LICENSES, AssetRecord, validate_asset_record


@dataclass(frozen=True)
class EvidenceViolation:
    code: str
    message: str


def check_evidence_policy(record: AssetRecord) -> list[EvidenceViolation]:
    """Return all policy violations; non-empty list means the asset MUST NOT be promoted as verified evidence."""
    violations: list[EvidenceViolation] = []

    for err in validate_asset_record(record):
        violations.append(EvidenceViolation(code=err, message=f"Schema validation failed: {err}"))

    # Never allow AI reconstructions or unknown assets to be claimed as authentic primary evidence.
    if record.authenticity_class == "ai_reconstruction" and record.claimed_primary:
        violations.append(
            EvidenceViolation(
                code="invalid_authenticity_claim",
                message="AI reconstruction cannot be claimed as a primary/authentic historical source.",
            )
        )
    if record.authenticity_class == "unknown" and record.claimed_primary:
        violations.append(
            EvidenceViolation(
                code="unverified_primary_claim",
                message="Asset with unknown authenticity cannot be claimed as primary evidence.",
            )
        )
    # Never allow synthetic provider markers masquerading as archival/primary.
    provider_l = record.source_provider.lower()
    if any(k in provider_l for k in ("flux", "nano_banana", "gemini_image", "image_gen", "synthetic")):
        if record.authenticity_class in ("primary_source", "archival"):
            violations.append(
                EvidenceViolation(
                    code="synthetic_provider_labeled_authentic",
                    message=f"Provider '{record.source_provider}' cannot be classified as '{record.authenticity_class}'.",
                )
            )
        if not record.disclosure_required or not record.disclosure_label.strip():
            violations.append(
                EvidenceViolation(
                    code="synthetic_provider_missing_disclosure",
                    message=f"Provider '{record.source_provider}' requires mandatory disclosure_label.",
                )
            )

    # License clarity: downloadable != public domain.
    if record.license_status in ("public_domain", "cc0", "government_pd") and not record.license_evidence.strip():
        violations.append(
            EvidenceViolation(
                code="missing_license_evidence",
                message=f"License '{record.license_status}' requires explicit license_evidence from source metadata.",
            )
        )
    if record.license_status in ATTRIBUTION_REQUIRED_LICENSES and not record.attribution_text.strip():
        violations.append(
            EvidenceViolation(
                code="missing_attribution",
                message=f"License '{record.license_status}' requires non-empty attribution_text.",
            )
        )
    if record.license_status == "restricted":
        violations.append(
            EvidenceViolation(
                code="restricted_license",
                message="Restricted asset cannot be cleared for automated documentary reuse.",
            )
        )
    return violations
