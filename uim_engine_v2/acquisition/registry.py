"""Immutable content-addressed Asset Registry with SHA-256 rejection and dHash warnings."""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
from pathlib import Path
from typing import Any

from .evidence_guard import check_evidence_policy
from .schemas import AssetManifest, AssetRecord, FailedAcquisition

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None  # type: ignore[assignment]


class DuplicateAssetError(ValueError):
    """Raised when an asset matches an existing SHA-256 digest."""


class ImmutabilityError(RuntimeError):
    """Raised if an existing immutable original file would be overwritten or tampered with."""


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_dhash(data: bytes, hash_size: int = 8) -> str | None:
    """Compute a 64-bit difference hash for near-duplicate warnings only (never rejection)."""
    if Image is None:
        return None
    try:
        with Image.open(io.BytesIO(data)) as im:
            gray = im.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
            pixels = list(gray.getdata())
        bits = 0
        for row in range(hash_size):
            offset = row * (hash_size + 1)
            for col in range(hash_size):
                bits = (bits << 1) | (1 if pixels[offset + col] > pixels[offset + col + 1] else 0)
        return f"{bits:016x}"
    except Exception:
        return None


def hamming_distance(hex_a: str, hex_b: str) -> int:
    return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()


def probe_image_dimensions(data: bytes) -> tuple[int | None, int | None]:
    if Image is None:
        return None, None
    try:
        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except Exception:
        return None, None


class AssetRegistry:
    """Stores immutable originals, rejects exact SHA-256 duplicates, warns on dHash near-duplicates."""

    def __init__(self, job_id: str, storage_dir: Path, dhash_warn_threshold: int = 6) -> None:
        self.job_id = job_id
        self.storage_dir = Path(storage_dir)
        self.originals_dir = self.storage_dir / "originals"
        self.originals_dir.mkdir(parents=True, exist_ok=True)
        self.dhash_warn_threshold = dhash_warn_threshold
        self.manifest = AssetManifest(job_id=job_id)
        self._sha_index: dict[str, str] = {}
        self._dhash_index: list[tuple[str, str]] = []

    def _ext_for_mime(self, mime_type: str) -> str:
        mapping = {
            "image/jpeg": ".jpg",
            "image/jpg": ".jpg",
            "image/png": ".png",
            "image/webp": ".webp",
            "image/svg+xml": ".svg",
            "application/zip": ".zip",
            "application/json": ".json",
            "application/geo+json": ".geojson",
            "application/pdf": ".pdf",
        }
        return mapping.get((mime_type or "").lower().split(";")[0].strip(), ".bin")

    def register_bytes(
        self,
        record: AssetRecord,
        raw_bytes: bytes,
        *,
        enforce_evidence_guard: bool = True,
    ) -> AssetRecord:
        if not raw_bytes:
            raise ValueError("Cannot register empty asset bytes.")

        sha = compute_sha256(raw_bytes)
        if sha in self._sha_index:
            existing_id = self._sha_index[sha]
            self.manifest.rejected_duplicates.append(
                {
                    "attempted_asset_id": record.asset_id,
                    "existing_asset_id": existing_id,
                    "sha256": sha,
                    "source_url": record.source_url,
                    "reason": "exact_sha256_duplicate",
                }
            )
            raise DuplicateAssetError(f"Exact SHA-256 duplicate of existing asset '{existing_id}' ({sha[:12]}).")

        record.sha256 = sha
        record.size_bytes = len(raw_bytes)
        if record.width is None or record.height is None:
            w, h = probe_image_dimensions(raw_bytes)
            if w is not None and h is not None:
                record.width, record.height = w, h

        dhash = compute_dhash(raw_bytes)
        if dhash:
            record.dhash = dhash
            for prev_id, prev_dh in self._dhash_index:
                dist = hamming_distance(dhash, prev_dh)
                if dist <= self.dhash_warn_threshold:
                    record.warnings.append(
                        f"near_duplicate_dhash_warning:matches={prev_id}:hamming={dist}"
                    )

        if enforce_evidence_guard:
            violations = check_evidence_policy(record)
            if violations:
                codes = ", ".join(v.code for v in violations)
                raise ValueError(f"Evidence guard rejected asset '{record.asset_id}': {codes}")

        ext = self._ext_for_mime(record.mime_type)
        dest = self.originals_dir / f"{sha}{ext}"
        if dest.exists():
            existing_sha = compute_sha256(dest.read_bytes())
            if existing_sha != sha:
                raise ImmutabilityError(f"Tampered original detected at {dest}: expected {sha}, got {existing_sha}")
        else:
            dest.write_bytes(raw_bytes)
            os.chmod(dest, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)

        record.local_original_path = str(dest)
        self._sha_index[sha] = record.asset_id
        if dhash:
            self._dhash_index.append((record.asset_id, dhash))
        self.manifest.assets.append(record)
        return record

    def record_failure(self, failure: FailedAcquisition) -> None:
        self.manifest.failed_acquisitions.append(failure)

    def verify_immutability(self) -> list[str]:
        """Verify every registered original file still matches its recorded SHA-256 verbatim."""
        errors: list[str] = []
        for a in self.manifest.assets:
            p = Path(a.local_original_path)
            if not p.exists():
                errors.append(f"{a.asset_id}:missing_original_file")
                continue
            actual = compute_sha256(p.read_bytes())
            if actual != a.sha256:
                errors.append(f"{a.asset_id}:sha256_mismatch")
        return errors

    def save_manifest(self, output_path: Path) -> Path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(self.manifest.to_dict(), indent=2), encoding="utf-8")
        return out
