"""Strict shared schemas and validation for UIM V2.1 Asset Registry (Stage 1.1.1 hardened)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse

SCHEMA_VERSION = "uim_asset_manifest_v2_1"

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
LICENSE_EVIDENCE_REQUIRED_STATUSES: frozenset[str] = frozenset(
    {"public_domain", "cc0", "government_pd", "open_data", "cc_by", "cc_by_sa", "proprietary_generated"}
)
RASTER_IMAGE_MIMES: frozenset[str] = frozenset({"image/jpeg", "image/png", "image/gif", "image/webp"})

VERIFICATION_STATUSES: tuple[str, ...] = (
    "verified",
    "partial",
    "uncertain",
    "unverified",
    "failed",
)

# Unfetched catalog references must NEVER claim "verified" status.
CATALOG_ALLOWED_VERIFICATION_STATUSES: tuple[str, ...] = (
    "partial",
    "uncertain",
    "unverified",
    "failed",
)

_HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def is_valid_http_url(url: str) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc) and "." in parsed.netloc


def is_valid_iso8601(ts: str) -> bool:
    if not isinstance(ts, str) or not ts.strip():
        return False
    try:
        datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def is_valid_sha256(digest: str) -> bool:
    return isinstance(digest, str) and bool(_HEX64_RE.fullmatch(digest))


def _is_positive_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val > 0


def _check_relative_storage_path_syntax(rel_path: str) -> list[str]:
    if not isinstance(rel_path, str) or not rel_path.strip():
        return ["missing_local_original_path"]
    if "\x00" in rel_path or "\\" in rel_path:
        return ["unsafe_local_original_path"]
    if rel_path.startswith("/") or _WIN_DRIVE_RE.match(rel_path):
        return ["local_original_path_must_be_relative"]
    posix = PurePosixPath(rel_path)
    if posix.is_absolute() or ".." in posix.parts:
        return ["unsafe_local_original_path"]
    return []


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

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReusableRegion":
        bbox = data["bbox"]
        return cls(
            region_id=str(data["region_id"]),
            label=str(data["label"]),
            bbox=(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])),
            notes=str(data.get("notes", "")),
        )


@dataclass
class AssetRecord:
    """An actually downloaded and content-validated local media/data file."""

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
    record_kind: str = "acquired_file"
    ai_confidence: float | None = None
    historical_date: str | None = None
    mime_type: str = ""
    width: int | None = None
    height: int | None = None
    size_bytes: int | None = None
    sha256: str = ""
    dhash: str | None = None
    local_original_path: str = ""  # relative to registry storage_dir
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

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AssetRecord":
        if not isinstance(data, dict):
            raise TypeError("AssetRecord data must be a dict")
        regions = [ReusableRegion.from_dict(r) for r in data.get("reusable_regions", [])]
        return cls(
            asset_id=data["asset_id"],
            source_provider=data["source_provider"],
            source_url=data["source_url"],
            source_page_url=data["source_page_url"],
            retrieved_at_utc=data["retrieved_at_utc"],
            asset_type=data["asset_type"],
            authenticity_class=data["authenticity_class"],
            license_status=data["license_status"],
            license_evidence=data["license_evidence"],
            attribution_text=data["attribution_text"],
            source_verification_status=data["source_verification_status"],
            record_kind=data.get("record_kind", "acquired_file"),
            ai_confidence=data.get("ai_confidence"),
            historical_date=data.get("historical_date"),
            mime_type=data.get("mime_type", ""),
            width=data.get("width"),
            height=data.get("height"),
            size_bytes=data.get("size_bytes"),
            sha256=data.get("sha256", ""),
            dhash=data.get("dhash"),
            local_original_path=data.get("local_original_path", ""),
            disclosure_required=bool(data.get("disclosure_required", False)),
            disclosure_label=data.get("disclosure_label", ""),
            material_uncertainty=data.get("material_uncertainty", ""),
            claimed_primary=bool(data.get("claimed_primary", False)),
            warnings=list(data.get("warnings", [])),
            reusable_regions=regions,
            extra_metadata=dict(data.get("extra_metadata", {})),
        )


@dataclass
class CatalogReference:
    """An unfetched external dataset pointer (NEVER counted as an acquired media asset)."""

    reference_id: str
    source_provider: str
    title: str
    source_url: str
    source_page_url: str
    retrieved_at_utc: str
    asset_type: str
    authenticity_class: str
    license_status: str
    license_evidence: str
    attribution_text: str
    source_verification_status: str = "unverified"
    record_kind: str = "catalog_reference"
    historical_date: str | None = None
    expected_mime_type: str = ""
    material_uncertainty: str = ""
    extra_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CatalogReference":
        if not isinstance(data, dict):
            raise TypeError("CatalogReference data must be a dict")
        return cls(
            reference_id=data["reference_id"],
            source_provider=data["source_provider"],
            title=data["title"],
            source_url=data["source_url"],
            source_page_url=data["source_page_url"],
            retrieved_at_utc=data["retrieved_at_utc"],
            asset_type=data["asset_type"],
            authenticity_class=data["authenticity_class"],
            license_status=data["license_status"],
            license_evidence=data["license_evidence"],
            attribution_text=data["attribution_text"],
            source_verification_status=data.get("source_verification_status", "unverified"),
            record_kind=data.get("record_kind", "catalog_reference"),
            historical_date=data.get("historical_date"),
            expected_mime_type=data.get("expected_mime_type", ""),
            material_uncertainty=data.get("material_uncertainty", ""),
            extra_metadata=dict(data.get("extra_metadata", {})),
        )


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

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FailedAcquisition":
        if not isinstance(data, dict):
            raise TypeError("FailedAcquisition data must be a dict")
        return cls(
            source_provider=data["source_provider"],
            query=data["query"],
            source_url=data["source_url"],
            reason=data["reason"],
            attempted_at_utc=data.get("attempted_at_utc", utc_now_iso()),
            metadata_missing=list(data.get("metadata_missing", [])),
        )


@dataclass
class AssetManifest:
    job_id: str
    schema: str = SCHEMA_VERSION
    generated_at_utc: str = field(default_factory=utc_now_iso)
    acquired_assets: list[AssetRecord] = field(default_factory=list)
    catalog_references: list[CatalogReference] = field(default_factory=list)
    rejected_assets: list[dict[str, Any]] = field(default_factory=list)
    failed_acquisitions: list[FailedAcquisition] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "job_id": self.job_id,
            "generated_at_utc": self.generated_at_utc,
            "acquired_asset_count": len(self.acquired_assets),
            "catalog_reference_count": len(self.catalog_references),
            "rejected_asset_count": len(self.rejected_assets),
            "failed_acquisition_count": len(self.failed_acquisitions),
            "acquired_assets": [a.to_dict() for a in self.acquired_assets],
            "catalog_references": [c.to_dict() for c in self.catalog_references],
            "rejected_assets": list(self.rejected_assets),
            "failed_acquisitions": [f.to_dict() for f in self.failed_acquisitions],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AssetManifest":
        if not isinstance(data, dict):
            raise TypeError("Manifest JSON root must be an object")
        return cls(
            job_id=data["job_id"],
            schema=data.get("schema", SCHEMA_VERSION),
            generated_at_utc=data.get("generated_at_utc", utc_now_iso()),
            acquired_assets=[AssetRecord.from_dict(a) for a in data.get("acquired_assets", [])],
            catalog_references=[CatalogReference.from_dict(c) for c in data.get("catalog_references", [])],
            rejected_assets=list(data.get("rejected_assets", [])),
            failed_acquisitions=[FailedAcquisition.from_dict(f) for f in data.get("failed_acquisitions", [])],
        )


def validate_asset_record(
    record: AssetRecord,
    *,
    require_acquired_integrity: bool = False,
) -> list[str]:
    """Validate structural integrity, URLs, timestamps, hex SHA-256, paths, and provenance metadata."""
    errors: list[str] = []
    if record.record_kind != "acquired_file":
        errors.append(f"invalid_record_kind:{record.record_kind}")
    if not isinstance(record.asset_id, str) or not record.asset_id.strip():
        errors.append("missing_asset_id")
    if not isinstance(record.source_provider, str) or not record.source_provider.strip():
        errors.append("missing_source_provider")
    if not is_valid_http_url(record.source_url):
        errors.append("invalid_or_missing_source_url")
    if not is_valid_http_url(record.source_page_url):
        errors.append("invalid_or_missing_source_page_url")
    if not is_valid_iso8601(record.retrieved_at_utc):
        errors.append("invalid_or_missing_retrieved_at_utc")
    if not isinstance(record.asset_type, str) or not record.asset_type.strip():
        errors.append("missing_asset_type")
    if record.authenticity_class not in AUTHENTICITY_CLASSES:
        errors.append(f"invalid_authenticity_class:{record.authenticity_class}")
    if record.license_status not in LICENSE_STATUSES:
        errors.append(f"invalid_license_status:{record.license_status}")
    if record.source_verification_status not in VERIFICATION_STATUSES:
        errors.append(f"invalid_source_verification_status:{record.source_verification_status}")
    if record.ai_confidence is not None:
        if isinstance(record.ai_confidence, bool) or not isinstance(record.ai_confidence, (int, float)):
            errors.append("invalid_ai_confidence_type")
        elif not (0.0 <= float(record.ai_confidence) <= 1.0):
            errors.append("invalid_ai_confidence_range")
    if record.license_status in LICENSE_EVIDENCE_REQUIRED_STATUSES and not (
        isinstance(record.license_evidence, str) and record.license_evidence.strip()
    ):
        errors.append("missing_license_evidence")
    if record.license_status in ATTRIBUTION_REQUIRED_LICENSES and not (
        isinstance(record.attribution_text, str) and record.attribution_text.strip()
    ):
        errors.append("missing_required_attribution")
    if record.license_status in ("unknown", "restricted") and record.source_verification_status == "verified":
        errors.append(f"{record.license_status}_license_cannot_be_verified")
    if record.authenticity_class == "ai_reconstruction":
        if not record.disclosure_required:
            errors.append("ai_reconstruction_missing_disclosure_required_flag")
        if not (isinstance(record.disclosure_label, str) and record.disclosure_label.strip()):
            errors.append("ai_reconstruction_missing_disclosure_label")

    if require_acquired_integrity:
        if not record.sha256:
            errors.append("missing_sha256")
        elif not is_valid_sha256(record.sha256):
            errors.append("invalid_sha256_format")
        errors.extend(_check_relative_storage_path_syntax(record.local_original_path))
        if not isinstance(record.mime_type, str) or not record.mime_type.strip():
            errors.append("missing_mime_type")
        if not _is_positive_int(record.size_bytes):
            errors.append("invalid_size_bytes")
        norm_mime = (record.mime_type or "").lower().split(";")[0].strip()
        if norm_mime in RASTER_IMAGE_MIMES:
            if not _is_positive_int(record.width) or not _is_positive_int(record.height):
                errors.append("invalid_dimensions")
    else:
        if record.sha256 and not is_valid_sha256(record.sha256):
            errors.append("invalid_sha256_format")
        if record.local_original_path:
            errors.extend(_check_relative_storage_path_syntax(record.local_original_path))

    for reg in record.reusable_regions:
        x, y, w, h = reg.bbox
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0):
            errors.append(f"invalid_region_bbox:{reg.region_id}")
        if x + w > 1.0001 or y + h > 1.0001:
            errors.append(f"region_bbox_out_of_bounds:{reg.region_id}")
    return errors


def validate_catalog_reference(ref: CatalogReference) -> list[str]:
    """Validate an unfetched external catalog pointer; never allow verified status."""
    errors: list[str] = []
    if ref.record_kind != "catalog_reference":
        errors.append(f"invalid_catalog_record_kind:{ref.record_kind}")
    if not isinstance(ref.reference_id, str) or not ref.reference_id.strip():
        errors.append("missing_reference_id")
    if not isinstance(ref.source_provider, str) or not ref.source_provider.strip():
        errors.append("missing_source_provider")
    if not isinstance(ref.title, str) or not ref.title.strip():
        errors.append("missing_title")
    if not is_valid_http_url(ref.source_url):
        errors.append("invalid_or_missing_source_url")
    if not is_valid_http_url(ref.source_page_url):
        errors.append("invalid_or_missing_source_page_url")
    if not is_valid_iso8601(ref.retrieved_at_utc):
        errors.append("invalid_or_missing_retrieved_at_utc")
    if ref.authenticity_class not in AUTHENTICITY_CLASSES:
        errors.append(f"invalid_authenticity_class:{ref.authenticity_class}")
    if ref.license_status not in LICENSE_STATUSES:
        errors.append(f"invalid_license_status:{ref.license_status}")
    if ref.source_verification_status not in CATALOG_ALLOWED_VERIFICATION_STATUSES:
        errors.append(f"unfetched_catalog_cannot_be_{ref.source_verification_status}")
    return errors


def _verify_file_inside_storage(
    storage_dir: Path,
    rel_path: str,
    expected_sha256: str,
    *,
    expected_size_bytes: int | None = None,
    expected_mime_type: str | None = None,
    max_file_size_bytes: int = 50 * 1024 * 1024,
) -> list[str]:
    from .registry import (
        ContentValidationError,
        PathTraversalError,
        _normalize_mime,
        detect_mime_from_bytes,
        read_file_safely_no_follow,
    )

    syntax_errs = _check_relative_storage_path_syntax(rel_path)
    if syntax_errs:
        return syntax_errs
    try:
        data = read_file_safely_no_follow(storage_dir, rel_path, max_bytes=max_file_size_bytes)
    except PathTraversalError as exc:
        msg = str(exc).lower()
        if "symlink" in msg:
            return ["symlink_escape_rejected"]
        if "directory" in msg:
            return ["path_is_directory"]
        return ["path_outside_storage_root"]
    except FileNotFoundError:
        return ["missing_original_file"]
    except ContentValidationError as exc:
        if "exceeds max_bytes" in str(exc):
            return ["file_size_limit_exceeded"]
        return [f"content_validation_error:{exc}"]
    except OSError as exc:
        return [f"file_read_error:{exc}"]

    errs: list[str] = []
    if expected_size_bytes is not None and len(data) != expected_size_bytes:
        errs.append("size_mismatch")
    if expected_mime_type:
        detected_mime = detect_mime_from_bytes(data)
        declared_mime = _normalize_mime(expected_mime_type)
        if detected_mime != declared_mime:
            errs.append(f"mime_mismatch:declared={declared_mime}:detected={detected_mime}")
    actual = hashlib.sha256(data).hexdigest()
    if actual.lower() != expected_sha256.lower():
        errs.append("sha256_mismatch")
    return errs


def validate_manifest(
    manifest: AssetManifest,
    *,
    storage_dir: Path | None = None,
    max_file_size_bytes: int = 50 * 1024 * 1024,
) -> list[str]:
    """Validate manifest schema, evidence policy, acquired-asset integrity, catalog separation, and optional disk files."""
    from .evidence_guard import check_evidence_policy

    errors: list[str] = []
    if manifest.schema != SCHEMA_VERSION:
        errors.append(f"invalid_schema:{manifest.schema}")
    if not isinstance(manifest.job_id, str) or not manifest.job_id.strip():
        errors.append("missing_job_id")
    if not is_valid_iso8601(manifest.generated_at_utc):
        errors.append("invalid_generated_at_utc")

    seen_ids: set[str] = set()
    seen_sha: set[str] = set()
    for a in manifest.acquired_assets:
        if a.asset_id in seen_ids:
            errors.append(f"duplicate_asset_id:{a.asset_id}")
        seen_ids.add(a.asset_id)
        if a.sha256:
            if a.sha256.lower() in seen_sha:
                errors.append(f"duplicate_sha256:{a.sha256[:12]}")
            seen_sha.add(a.sha256.lower())
        rec_errs = validate_asset_record(a, require_acquired_integrity=True)
        policy_errs = [v.code for v in check_evidence_policy(a)]
        combined = list(dict.fromkeys(rec_errs + policy_errs))
        for err in combined:
            errors.append(f"{a.asset_id}:{err}")
        if storage_dir is not None and not rec_errs:
            for ferr in _verify_file_inside_storage(
                storage_dir,
                a.local_original_path,
                a.sha256,
                expected_size_bytes=a.size_bytes,
                expected_mime_type=a.mime_type,
                max_file_size_bytes=max_file_size_bytes,
            ):
                errors.append(f"{a.asset_id}:{ferr}")

    seen_refs: set[str] = set()
    for c in manifest.catalog_references:
        if c.reference_id in seen_refs:
            errors.append(f"duplicate_reference_id:{c.reference_id}")
        seen_refs.add(c.reference_id)
        for err in validate_catalog_reference(c):
            errors.append(f"{c.reference_id}:{err}")
    return errors
