"""UIM V2 Stage 1 — Asset Registry & Evidence Guard (Subsystem A)."""

from .schemas import (
    AUTHENTICITY_CLASSES,
    LICENSE_STATUSES,
    VERIFICATION_STATUSES,
    SCHEMA_VERSION,
    AssetManifest,
    AssetRecord,
    FailedAcquisition,
    ReusableRegion,
    validate_asset_record,
    validate_manifest,
)
from .evidence_guard import EvidenceViolation, check_evidence_policy
from .registry import (
    AssetRegistry,
    DuplicateAssetError,
    ImmutabilityError,
    compute_dhash,
    compute_sha256,
    hamming_distance,
)

__all__ = [
    "AUTHENTICITY_CLASSES",
    "LICENSE_STATUSES",
    "VERIFICATION_STATUSES",
    "SCHEMA_VERSION",
    "AssetManifest",
    "AssetRecord",
    "FailedAcquisition",
    "ReusableRegion",
    "validate_asset_record",
    "validate_manifest",
    "EvidenceViolation",
    "check_evidence_policy",
    "AssetRegistry",
    "DuplicateAssetError",
    "ImmutabilityError",
    "compute_dhash",
    "compute_sha256",
    "hamming_distance",
]
