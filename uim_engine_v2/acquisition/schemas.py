"""Strict shared schemas and validation for UIM V2 Asset Registry."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

SCHEMA_VERSION = "uim_asset_manifest_v2"

AUTHENTICITY_CLASSES: tuple[str, ...] = (
    "primary_source",
    "secondary_source",
    "archival",
    "dataset",
    "ai_reconstruction",
    "unknown",
)

LICENSE_STATUSES: tuple[str, ...] = (
    "public_domain",
    "cc0",
    "government_pd",
    "open_data",
    "cc_by",
    "cc_by_sa",
    "proprietary_generated",
    "restricted",
    "unknown",
)

ATTRIBUTION_REQUIRED_LICENSES: frozenset[str] = frozenset({"cc_by", "cc_by_sa"})

VERIFICATION_STATUSES: tuple[str, ...] = (
    "verified",
    "partial",
    "uncertain",
    "unverified",
    "failed",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ReusableRegion:
    region_id: str
    label: str
    bbox: tuple[float, float, float, float]  # normalized (x, y, w, h) in [0, 1]
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "region_id": self.region_id,
            "label": self.label,
            "bbox": list(self.bbox),
            "notes": self.notes,
        }


@dataclass
class AssetRecord:
    asset_id: str
    source_provider: str
    source_url: str
    source_page_url: str
    retrieved_at_utc: str
    asset_type: str
    authenticity_class: str
    license_status: str
    license_evidence: str
    attribution_text: str
    source_verification_status: str
    ai_confidence: float | None = None
    historical_date: str | None = None
    mime_type: str = ""
    width: int | None = None
    height: int | None = None
    size_bytes: int | None = None
    sha256: str = ""
    dhash: str | None = None
    local_original_path: str = ""
    disclosure_required: bool = False
    disclosure_label: str = ""
    material_uncertainty: str = ""
    claimed_primary: bool = False
    warnings: list[str] = field(default_factory=list)
    reusable_regions: list[ReusableRegion] = field(default_factory=list)
    extra_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["reusable_regions"] = [r.to_dict() for r in self.reusable_regions]
        return d


@dataclass
class FailedAcquisition:
    source_provider: str
    query: str
    source_url: str
    reason: str
    attempted_at_utc: str = field(default_factory=utc_now_iso)
    metadata_missing: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AssetManifest:
    job_id: str
    schema: str = SCHEMA_VERSION
    generated_at_utc: str = field(default_factory=utc_now_iso)
    assets: list[AssetRecord] = field(default_factory=list)
    rejected_duplicates: list[dict[str, Any]] = field(default_factory=list)
    failed_acquisitions: list[FailedAcquisition] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "job_id": self.job_id,
            "generated_at_utc": self.generated_at_utc,
            "asset_count": len(self.assets),
            "rejected_duplicate_count": len(self.rejected_duplicates),
            "failed_acquisition_count": len(self.failed_acquisitions),
            "assets": [a.to_dict() for a in self.assets],
            "rejected_duplicates": list(self.rejected_duplicates),
            "failed_acquisitions": [f.to_dict() for f in self.failed_acquisitions],
        }


def validate_asset_record(record: AssetRecord) -> list[str]:
    """Validate structural integrity and required provenance/license metadata."""
    errors: list[str] = []
    if not record.asset_id or not record.asset_id.strip():
        errors.append("missing_asset_id")
    if not record.source_provider or not record.source_provider.strip():
        errors.append("missing_source_provider")
    if not record.source_url or not record.source_url.strip():
        errors.append("missing_source_url")
    if not record.source_page_url or not record.source_page_url.strip():
        errors.append("missing_source_page_url")
    if not record.retrieved_at_utc or not record.retrieved_at_utc.strip():
        errors.append("missing_retrieved_at_utc")
    if record.authenticity_class not in AUTHENTICITY_CLASSES:
        errors.append(f"invalid_authenticity_class:{record.authenticity_class}")
    if record.license_status not in LICENSE_STATUSES:
        errors.append(f"invalid_license_status:{record.license_status}")
    if record.source_verification_status not in VERIFICATION_STATUSES:
        errors.append(f"invalid_source_verification_status:{record.source_verification_status}")
    if record.ai_confidence is not None:
        if not isinstance(record.ai_confidence, (int, float)) or not (0.0 <= float(record.ai_confidence) <= 1.0):
            errors.append("invalid_ai_confidence_range")
    if record.license_status in ATTRIBUTION_REQUIRED_LICENSES and not record.attribution_text.strip():
        errors.append("missing_required_attribution")
    if record.license_status == "unknown" and record.source_verification_status == "verified":
        errors.append("unknown_license_cannot_be_fully_verified")
    if record.authenticity_class == "ai_reconstruction":
        if not record.disclosure_required:
            errors.append("ai_reconstruction_missing_disclosure_required_flag")
        if not record.disclosure_label.strip():
            errors.append("ai_reconstruction_missing_disclosure_label")
    if record.sha256 and len(record.sha256) != 64:
        errors.append("invalid_sha256_length")
    for reg in record.reusable_regions:
        x, y, w, h = reg.bbox
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0):
            errors.append(f"invalid_region_bbox:{reg.region_id}")
        if x + w > 1.0001 or y + h > 1.0001:
            errors.append(f"region_bbox_out_of_bounds:{reg.region_id}")
    return errors


def validate_manifest(manifest: AssetManifest) -> list[str]:
    errors: list[str] = []
    if manifest.schema != SCHEMA_VERSION:
        errors.append(f"invalid_schema:{manifest.schema}")
    if not manifest.job_id.strip():
        errors.append("missing_job_id")
    seen_ids: set[str] = set()
    seen_sha: set[str] = set()
    for a in manifest.assets:
        if a.asset_id in seen_ids:
            errors.append(f"duplicate_asset_id:{a.asset_id}")
        seen_ids.add(a.asset_id)
        if a.sha256:
            if a.sha256 in seen_sha:
                errors.append(f"duplicate_sha256:{a.sha256[:12]}")
            seen_sha.add(a.sha256)
        for err in validate_asset_record(a):
            errors.append(f"{a.asset_id}:{err}")
    return errors
