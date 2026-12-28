"""Hard Evidence Guard enforcing provenance, licensing, authenticity, and disclosure rules.

NOTE: Automated provider-token and metadata-consistency checks CANNOT independently prove
that an asset is historically authentic. They exist strictly to block known contradictions,
prevent restricted assets from entering the registry, and enforce mandatory AI disclosure.
"""

from __future__ import annotations

from dataclasses import dataclass

from .schemas import (
    ATTRIBUTION_REQUIRED_LICENSES,
    LICENSE_EVIDENCE_REQUIRED_STATUSES,
    AssetRecord,
    validate_asset_record,
)

_SYNTHETIC_PROVIDER_TOKENS: tuple[str, ...] = (
    "flux",
    "nano_banana",
    "gemini_image",
    "image_gen",
    "synthetic",
    "midjourney",
    "dalle",
    "stable_diffusion",
    "sdxl",
    "ideogram",
)

_DISCLOSURE_AI_MARKERS: tuple[str, ...] = (
    "ai reconstruction",
    "ai-generated",
    "ai generated",
    "synthetic",
)


@dataclass(frozen=True)
class EvidenceViolation:
    code: str
    message: str


def check_evidence_policy(record: AssetRecord) -> list[EvidenceViolation]:
    """Return all policy violations; non-empty list blocks registration, reload, and manifest validation."""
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

    # Synthetic providers cannot masquerade as archival/primary evidence and must carry disclosure.
    provider_l = (record.source_provider or "").lower()
    is_known_synthetic_provider = any(tok in provider_l for tok in _SYNTHETIC_PROVIDER_TOKENS)
    if is_known_synthetic_provider:
        if record.authenticity_class in ("primary_source", "archival"):
            violations.append(
                EvidenceViolation(
                    code="synthetic_provider_labeled_authentic",
                    message=f"Provider '{record.source_provider}' cannot be classified as '{record.authenticity_class}'.",
                )
            )
        if not record.disclosure_required or not (isinstance(record.disclosure_label, str) and record.disclosure_label.strip()):
            violations.append(
                EvidenceViolation(
                    code="synthetic_provider_missing_disclosure",
                    message=f"Provider '{record.source_provider}' requires mandatory disclosure_label.",
                )
            )

    # Provider-agnostic metadata contradiction checks:
    if record.license_status == "proprietary_generated":
        if record.authenticity_class in ("primary_source", "archival"):
            violations.append(
                EvidenceViolation(
                    code="contradictory_generated_license_authenticity",
                    message="Generated license_status='proprietary_generated' contradicts primary_source/archival class.",
                )
            )
        if not record.disclosure_required or not (isinstance(record.disclosure_label, str) and record.disclosure_label.strip()):
            violations.append(
                EvidenceViolation(
                    code="generated_asset_missing_disclosure",
                    message="Generated asset requires disclosure_required=True and non-empty disclosure_label.",
                )
            )

    label_l = (record.disclosure_label or "").lower()
    if any(m in label_l for m in _DISCLOSURE_AI_MARKERS) and record.authenticity_class in (
        "primary_source",
        "archival",
    ):
        violations.append(
            EvidenceViolation(
                code="contradictory_disclosure_authenticity",
                message="AI/synthetic disclosure label contradicts primary_source/archival authenticity_class.",
            )
        )

    if record.ai_confidence is not None and record.authenticity_class == "primary_source" and record.claimed_primary:
        violations.append(
            EvidenceViolation(
                code="contradictory_ai_confidence_primary_claim",
                message="Asset carrying ai_confidence cannot be claimed as unverified primary evidence.",
            )
        )

    # License clarity: downloadable != public domain or cleared for use.
    if record.license_status in LICENSE_EVIDENCE_REQUIRED_STATUSES and not (
        isinstance(record.license_evidence, str) and record.license_evidence.strip()
    ):
        violations.append(
            EvidenceViolation(
                code="missing_license_evidence",
                message=f"License '{record.license_status}' requires explicit license_evidence from source metadata.",
            )
        )
    if record.license_status in ATTRIBUTION_REQUIRED_LICENSES and not (
        isinstance(record.attribution_text, str) and record.attribution_text.strip()
    ):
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
