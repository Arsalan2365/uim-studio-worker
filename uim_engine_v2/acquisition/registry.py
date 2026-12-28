"""Content-addressed Asset Registry (Stage 1.1.2 security-hardened).

Security properties & honest limitations:
- Canonical path validation + directory-relative O_NOFOLLOW FD walking (when supported by OS)
  reduces TOCTOU symlink-swap risk on POSIX systems. On platforms lacking O_NOFOLLOW/dir_fd
  (e.g., Windows), fallback checks rely on lstat/resolve and cannot eliminate kernel races.
- Setting POSIX mode 0o444 provides read-only permission hardening against accidental writes,
  NOT absolute OS immutability (the owning UID or root can still chmod/unlink files in a writable dir).
- Integrity verification reads bounded payloads (max_file_size_bytes) and checks size, MIME
  magic bytes, regular-file mode, and SHA-256.
- Evidence Guard is always enforced on registration, reload, and validate_manifest().
"""

from __future__ import annotations

import copy
import errno
import hashlib
import io
import json
import os
import re
import stat
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from .evidence_guard import check_evidence_policy
from .schemas import (
    SCHEMA_VERSION,
    AssetManifest,
    AssetRecord,
    CatalogReference,
    FailedAcquisition,
    is_valid_iso8601,
    validate_asset_record,
    validate_catalog_reference,
)

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None  # type: ignore[assignment]

DEFAULT_MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MiB
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_HAS_DIR_FD = os.open in getattr(os, "supports_dir_fd", set())
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_DIRECTORY = getattr(os, "O_DIRECTORY", 0)


class DuplicateAssetError(ValueError):
    """Raised when an asset matches an existing SHA-256 digest or asset_id."""


class ImmutabilityError(RuntimeError):
    """Raised when an existing original file fails SHA-256 integrity verification."""


class ContentValidationError(ValueError):
    """Raised when bytes are empty, oversized, corrupt, or mismatch the declared MIME type."""


class PathTraversalError(ValueError):
    """Raised when a path escapes storage_dir via absolute path, '..' traversal, symlink, or directory."""


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_rel_path_parts(rel_path: str) -> tuple[str, ...]:
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise PathTraversalError("Empty path is not allowed.")
    if "\x00" in rel_path or "\\" in rel_path:
        raise PathTraversalError(f"Unsafe characters in storage path: {rel_path!r}")
    if rel_path.startswith("/") or _WIN_DRIVE_RE.match(rel_path):
        raise PathTraversalError(f"Absolute path is not allowed: {rel_path!r}")
    posix = PurePosixPath(rel_path)
    if posix.is_absolute() or ".." in posix.parts:
        raise PathTraversalError(f"Path traversal is not allowed: {rel_path!r}")
    parts = tuple(p for p in posix.parts if p not in ("", "."))
    if not parts:
        raise PathTraversalError(f"Path must point to a file inside storage_dir: {rel_path!r}")
    return parts


def resolve_safe_storage_path(
    storage_dir: Path,
    rel_path: str,
    *,
    expect_file: bool = True,
) -> Path:
    """Resolve a relative storage path canonically and reject traversal, symlinks, and directories."""
    parts = _validate_rel_path_parts(rel_path)
    raw_root = Path(storage_dir)
    if raw_root.is_symlink():
        raise PathTraversalError(f"Storage root cannot be a symlink: {storage_dir!r}")
    root = raw_root.resolve()
    cursor = root
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise PathTraversalError(f"Symlink escape rejected in storage path: {rel_path!r}")

    resolved = cursor.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise PathTraversalError(f"Resolved path escapes storage_dir: {rel_path!r}") from exc
    if resolved == root:
        raise PathTraversalError(f"Path must point to a file inside storage_dir: {rel_path!r}")
    if expect_file and resolved.exists() and resolved.is_dir():
        raise PathTraversalError(f"Path points to a directory where a file is expected: {rel_path!r}")
    return resolved


def read_file_and_stat_safely_no_follow(
    storage_dir: Path,
    rel_path: str,
    *,
    max_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> tuple[bytes, int]:
    """Open, stat, and read a regular file strictly inside storage_dir from one FD.

    On POSIX systems supporting dir_fd + O_NOFOLLOW + O_DIRECTORY, both bytes and
    st_mode come from the exact same open file descriptor (zero TOCTOU re-lookup).
    On non-POSIX platforms without dir_fd/O_NOFOLLOW, falls back to canonical
    path resolution + lstat, which cannot guarantee kernel-level TOCTOU immunity.
    """
    parts = _validate_rel_path_parts(rel_path)
    raw_root = Path(storage_dir)
    if raw_root.is_symlink():
        raise PathTraversalError(f"Storage root cannot be a symlink: {storage_dir!r}")

    if _HAS_DIR_FD and _O_NOFOLLOW and _O_DIRECTORY:
        dir_fd: int | None = None
        file_fd: int | None = None
        try:
            dir_fd = os.open(str(raw_root), os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW)
            for part in parts[:-1]:
                next_fd = os.open(part, os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW, dir_fd=dir_fd)
                os.close(dir_fd)
                dir_fd = next_fd
            file_fd = os.open(parts[-1], os.O_RDONLY | _O_NOFOLLOW, dir_fd=dir_fd)
            st = os.fstat(file_fd)
            if stat.S_ISDIR(st.st_mode):
                raise PathTraversalError(f"Path points to a directory where a file is expected: {rel_path!r}")
            if not stat.S_ISREG(st.st_mode):
                raise PathTraversalError(f"Path is not a regular file: {rel_path!r}")
            if st.st_size > max_bytes:
                raise ContentValidationError(
                    f"File size {st.st_size} exceeds max_bytes ({max_bytes}) for {rel_path!r}."
                )
            file_mode = stat.S_IMODE(st.st_mode)
            with os.fdopen(file_fd, "rb") as fh:
                file_fd = None
                data = fh.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ContentValidationError(f"File size exceeds max_bytes ({max_bytes}) for {rel_path!r}.")
            return data, file_mode
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise PathTraversalError(f"Symlink escape rejected (O_NOFOLLOW): {rel_path!r}") from exc
            if exc.errno == errno.ENOTDIR:
                raise PathTraversalError(f"Invalid directory component in path: {rel_path!r}") from exc
            if exc.errno == errno.EISDIR:
                raise PathTraversalError(f"Path points to a directory where a file is expected: {rel_path!r}") from exc
            if exc.errno == errno.ENOENT:
                raise FileNotFoundError(f"File not found: {rel_path!r}") from exc
            raise
        finally:
            if file_fd is not None:
                os.close(file_fd)
            if dir_fd is not None:
                os.close(dir_fd)

    # Non-POSIX fallback (cannot guarantee kernel-level TOCTOU race immunity)
    resolved = resolve_safe_storage_path(storage_dir, rel_path, expect_file=True)
    if not resolved.exists():
        raise FileNotFoundError(f"File not found: {rel_path!r}")
    st = os.lstat(resolved)
    if stat.S_ISLNK(st.st_mode):
        raise PathTraversalError(f"Symlink escape rejected: {rel_path!r}")
    if not stat.S_ISREG(st.st_mode):
        raise PathTraversalError(f"Path is not a regular file: {rel_path!r}")
    if st.st_size > max_bytes:
        raise ContentValidationError(f"File size {st.st_size} exceeds max_bytes ({max_bytes}) for {rel_path!r}.")
    with resolved.open("rb") as fh:
        data = fh.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ContentValidationError(f"File size exceeds max_bytes ({max_bytes}) for {rel_path!r}.")
    return data, stat.S_IMODE(st.st_mode)


def read_file_safely_no_follow(
    storage_dir: Path,
    rel_path: str,
    *,
    max_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> bytes:
    """Open & read a regular file strictly inside storage_dir using O_NOFOLLOW + dir_fd when supported."""
    data, _ = read_file_and_stat_safely_no_follow(storage_dir, rel_path, max_bytes=max_bytes)
    return data


def detect_mime_from_bytes(data: bytes) -> str:
    """Detect common media/document MIME types strictly from magic bytes."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        return "application/zip"
    head = data[:512].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        return "image/svg+xml"
    if head.startswith((b"<!doctype html", b"<html")):
        return "text/html"
    if head.startswith((b"{", b"[")):
        try:
            json.loads(data.decode("utf-8"))
            return "application/json"
        except Exception:
            return "application/octet-stream"
    return "application/octet-stream"


def _normalize_mime(mime_type: str) -> str:
    m = (mime_type or "").lower().split(";")[0].strip()
    return "image/jpeg" if m == "image/jpg" else m


def _verify_and_probe_image(data: bytes) -> tuple[int, int, str | None]:
    """Verify image decodes cleanly, then return (width, height, dhash)."""
    if Image is None:
        raise ContentValidationError("Pillow is required to validate image assets.")
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            width, height = im.size
            if width <= 0 or height <= 0:
                raise ContentValidationError("Decoded image has invalid dimensions.")
            hash_size = 8
            gray = im.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
            pixels = list(gray.getdata())
            bits = 0
            for row in range(hash_size):
                offset = row * (hash_size + 1)
                for col in range(hash_size):
                    bits = (bits << 1) | (1 if pixels[offset + col] > pixels[offset + col + 1] else 0)
            return width, height, f"{bits:016x}"
    except ContentValidationError:
        raise
    except Exception as exc:
        raise ContentValidationError(f"Corrupt or unreadable image payload: {exc}") from exc


def hamming_distance(hex_a: str, hex_b: str) -> int:
    return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()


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


def _atomic_write_bytes(dest: Path, data: bytes, *, readonly: bool = False) -> None:
    """Atomically write bytes via a temp file in the destination directory + os.replace."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if readonly:
            os.chmod(tmp_path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        os.replace(tmp_path, dest)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def _atomic_write_bytes_in_storage(
    storage_dir: Path,
    rel_path: str,
    data: bytes,
    *,
    readonly: bool = False,
) -> None:
    """Atomically write a file strictly inside storage_dir using dir_fd + O_NOFOLLOW when supported.

    On POSIX systems with dir_fd/O_NOFOLLOW/O_DIRECTORY support, every directory
    component is opened with O_NOFOLLOW, the temp file is created with
    O_CREAT|O_EXCL|O_NOFOLLOW in that directory fd, permissions are set via
    os.fchmod on the temp fd, and os.replace operates strictly relative to dir_fd.
    On non-POSIX platforms, falls back to resolve_safe_storage_path + _atomic_write_bytes
    (cannot guarantee kernel-level TOCTOU immunity).
    """
    import secrets

    parts = _validate_rel_path_parts(rel_path)
    raw_root = Path(storage_dir)
    if raw_root.is_symlink():
        raise PathTraversalError(f"Storage root cannot be a symlink: {storage_dir!r}")

    if _HAS_DIR_FD and _O_NOFOLLOW and _O_DIRECTORY and os.replace in os.supports_dir_fd:
        dir_fd: int | None = None
        tmp_fd: int | None = None
        tmp_name: str | None = None
        try:
            dir_fd = os.open(str(raw_root), os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW)
            for part in parts[:-1]:
                try:
                    os.mkdir(part, dir_fd=dir_fd)
                except FileExistsError:
                    pass
                next_fd = os.open(part, os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW, dir_fd=dir_fd)
                os.close(dir_fd)
                dir_fd = next_fd

            leaf = parts[-1]
            # Create temp file strictly inside dir_fd with O_EXCL | O_NOFOLLOW
            for _ in range(8):
                candidate = f".tmp_{secrets.token_hex(8)}"
                try:
                    tmp_fd = os.open(
                        candidate,
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW,
                        0o600,
                        dir_fd=dir_fd,
                    )
                    tmp_name = candidate
                    break
                except FileExistsError:
                    continue
            if tmp_fd is None or tmp_name is None:
                raise OSError("Failed to allocate unique temporary filename in storage directory.")

            with os.fdopen(tmp_fd, "wb") as fh:
                tmp_fd = None
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
                if readonly:
                    os.fchmod(fh.fileno(), stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)

            # Reject if leaf currently exists as a symlink
            try:
                leaf_st = os.lstat(leaf, dir_fd=dir_fd)
                if stat.S_ISLNK(leaf_st.st_mode):
                    raise PathTraversalError(f"Symlink target rejected on write: {rel_path!r}")
                if stat.S_ISDIR(leaf_st.st_mode):
                    raise PathTraversalError(f"Directory target rejected on write: {rel_path!r}")
            except FileNotFoundError:
                pass

            os.replace(tmp_name, leaf, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            tmp_name = None
            return
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise PathTraversalError(f"Symlink escape rejected on write (O_NOFOLLOW): {rel_path!r}") from exc
            if exc.errno == errno.ENOTDIR:
                raise PathTraversalError(f"Invalid directory component on write: {rel_path!r}") from exc
            raise
        finally:
            if tmp_fd is not None:
                try:
                    os.close(tmp_fd)
                except OSError:
                    pass
            if tmp_name is not None and dir_fd is not None:
                try:
                    os.unlink(tmp_name, dir_fd=dir_fd)
                except OSError:
                    pass
            if dir_fd is not None:
                try:
                    os.close(dir_fd)
                except OSError:
                    pass

    # Non-POSIX fallback (cannot guarantee kernel-level TOCTOU immunity)
    dest = resolve_safe_storage_path(storage_dir, rel_path, expect_file=True)
    _atomic_write_bytes(dest, data, readonly=readonly)


def _rejection_key(item: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(item.get("record_kind", "")),
        str(item.get("attempted_asset_id", "")),
        str(item.get("reason", "")),
    )


class AssetRegistry:
    """Content-addressed registry with restart persistence, O_NOFOLLOW reads, and mandatory Evidence Guard."""

    def __init__(
        self,
        job_id: str,
        storage_dir: Path,
        *,
        dhash_warn_threshold: int = 6,
        max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
        manifest_path: Path | None = None,
    ) -> None:
        raw_storage = Path(storage_dir)
        if raw_storage.is_symlink():
            raise PathTraversalError(f"storage_dir cannot be a symlink: {storage_dir!r}")
        raw_storage.mkdir(parents=True, exist_ok=True)
        raw_originals = raw_storage / "originals"
        if raw_originals.is_symlink():
            raise PathTraversalError(f"originals directory cannot be a symlink: {raw_originals!r}")
        raw_originals.mkdir(parents=True, exist_ok=True)

        self.job_id = job_id
        self.storage_dir = raw_storage
        self.originals_dir = raw_originals
        self.dhash_warn_threshold = dhash_warn_threshold
        self.max_file_size_bytes = max_file_size_bytes
        self.manifest_path = Path(manifest_path) if manifest_path else (self.storage_dir / "asset_manifest.json")

        self.manifest = AssetManifest(job_id=job_id)
        self.reload_errors: list[dict[str, Any]] = []
        self._sha_index: dict[str, str] = {}
        self._id_index: set[str] = set()
        self._ref_id_index: set[str] = set()
        self._dhash_index: list[tuple[str, str]] = []

        if self.manifest_path.exists():
            self._reload_manifest(self.manifest_path)

    def _ensure_storage_boundary_safe(self) -> None:
        if self.storage_dir.is_symlink():
            raise PathTraversalError(f"storage_dir became a symlink: {self.storage_dir!r}")
        if self.originals_dir.is_symlink():
            raise PathTraversalError(f"originals directory became a symlink: {self.originals_dir!r}")

    def _append_rejection_unique(self, target_list: list[dict[str, Any]], entry: dict[str, Any]) -> None:
        key = _rejection_key(entry)
        if not any(_rejection_key(existing) == key for existing in target_list):
            target_list.append(entry)

    def _reload_manifest(self, path: Path) -> None:
        """Atomically parse and validate a persisted manifest; leave existing state intact on fatal errors."""
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Persisted manifest JSON root must be an object.")
        schema = raw.get("schema")
        if schema != SCHEMA_VERSION:
            raise ValueError(f"Unsupported manifest schema on reload: {schema!r}")
        job_id = raw.get("job_id")
        if not isinstance(job_id, str) or not job_id.strip():
            raise ValueError("Persisted manifest missing valid job_id.")
        generated_at = raw.get("generated_at_utc", "")
        if not is_valid_iso8601(generated_at):
            raise ValueError(f"Persisted manifest has invalid generated_at_utc: {generated_at!r}")

        raw_assets = raw.get("acquired_assets", [])
        raw_refs = raw.get("catalog_references", [])
        if not isinstance(raw_assets, list):
            raise ValueError("Persisted manifest 'acquired_assets' must be a list.")
        if not isinstance(raw_refs, list):
            raise ValueError("Persisted manifest 'catalog_references' must be a list.")

        new_rejected: list[dict[str, Any]] = []
        if isinstance(raw.get("rejected_assets"), list):
            for r in raw["rejected_assets"]:
                if isinstance(r, dict):
                    self._append_rejection_unique(new_rejected, r)

        new_manifest = AssetManifest(
            job_id=job_id,
            schema=schema,
            generated_at_utc=generated_at,
            rejected_assets=new_rejected,
        )
        new_reload_errors: list[dict[str, Any]] = []
        new_sha_index: dict[str, str] = {}
        new_id_index: set[str] = set()
        new_ref_id_index: set[str] = set()
        new_dhash_index: list[tuple[str, str]] = []

        def record_rej(entry_kind: str, entry_id: str, reason: str) -> None:
            rejection = {
                "attempted_asset_id": entry_id,
                "record_kind": entry_kind,
                "reason": f"manifest_reload_rejected:{reason}",
            }
            new_reload_errors.append(rejection)
            self._append_rejection_unique(new_manifest.rejected_assets, rejection)

        raw_fails = raw.get("failed_acquisitions", [])
        if isinstance(raw_fails, list):
            for idx, item in enumerate(raw_fails):
                try:
                    new_manifest.failed_acquisitions.append(FailedAcquisition.from_dict(item))
                except Exception as exc:
                    record_rej("failed_acquisition", f"fail_{idx}", str(exc))

        for idx, item in enumerate(raw_assets):
            raw_id = item.get("asset_id", f"idx_{idx}") if isinstance(item, dict) else f"idx_{idx}"
            try:
                rec = AssetRecord.from_dict(item)
            except Exception as exc:
                record_rej("acquired_file", str(raw_id), f"deserialization_error:{exc}")
                continue

            if rec.asset_id in new_id_index:
                record_rej("acquired_file", rec.asset_id, "duplicate_asset_id")
                continue

            errs = validate_asset_record(rec, require_acquired_integrity=True)
            violations = check_evidence_policy(rec)
            all_errs = list(dict.fromkeys(errs + [v.code for v in violations]))
            if all_errs:
                record_rej("acquired_file", rec.asset_id, ",".join(all_errs))
                continue

            if rec.sha256.lower() in new_sha_index:
                record_rej("acquired_file", rec.asset_id, "duplicate_sha256")
                continue

            try:
                data = read_file_safely_no_follow(
                    self.storage_dir,
                    rec.local_original_path,
                    max_bytes=self.max_file_size_bytes,
                )
            except PathTraversalError as exc:
                record_rej("acquired_file", rec.asset_id, f"unsafe_path:{exc}")
                continue
            except FileNotFoundError:
                record_rej("acquired_file", rec.asset_id, "missing_original_file")
                continue
            except ContentValidationError as exc:
                record_rej("acquired_file", rec.asset_id, f"size_limit:{exc}")
                continue

            if len(data) != rec.size_bytes:
                record_rej("acquired_file", rec.asset_id, "size_mismatch")
                continue

            detected_mime = detect_mime_from_bytes(data)
            if detected_mime != _normalize_mime(rec.mime_type):
                record_rej(
                    "acquired_file",
                    rec.asset_id,
                    f"mime_mismatch:declared={_normalize_mime(rec.mime_type)}:detected={detected_mime}",
                )
                continue

            actual_sha = compute_sha256(data)
            if actual_sha.lower() != rec.sha256.lower():
                record_rej("acquired_file", rec.asset_id, "sha256_mismatch")
                continue

            if detected_mime in ("image/jpeg", "image/png", "image/gif", "image/webp"):
                try:
                    dec_w, dec_h, _ = _verify_and_probe_image(data)
                except ContentValidationError as exc:
                    record_rej("acquired_file", rec.asset_id, f"corrupt_image:{exc}")
                    continue
                if (rec.width is not None and dec_w != rec.width) or (rec.height is not None and dec_h != rec.height):
                    record_rej(
                        "acquired_file",
                        rec.asset_id,
                        f"dimension_mismatch:recorded={rec.width}x{rec.height}:decoded={dec_w}x{dec_h}",
                    )
                    continue

            new_sha_index[rec.sha256.lower()] = rec.asset_id
            new_id_index.add(rec.asset_id)
            if rec.dhash:
                new_dhash_index.append((rec.asset_id, rec.dhash))
            new_manifest.acquired_assets.append(rec)

        for idx, item in enumerate(raw_refs):
            raw_id = item.get("reference_id", f"idx_{idx}") if isinstance(item, dict) else f"idx_{idx}"
            try:
                ref = CatalogReference.from_dict(item)
            except Exception as exc:
                record_rej("catalog_reference", str(raw_id), f"deserialization_error:{exc}")
                continue

            if ref.reference_id in new_ref_id_index:
                record_rej("catalog_reference", ref.reference_id, "duplicate_reference_id")
                continue

            errs = validate_catalog_reference(ref)
            if errs:
                record_rej("catalog_reference", ref.reference_id, ",".join(errs))
                continue

            new_ref_id_index.add(ref.reference_id)
            new_manifest.catalog_references.append(ref)

        # Commit validated state atomically onto self
        self.job_id = job_id
        self.manifest = new_manifest
        self.reload_errors = new_reload_errors
        self._sha_index = new_sha_index
        self._id_index = new_id_index
        self._ref_id_index = new_ref_id_index
        self._dhash_index = new_dhash_index

    def _ext_for_mime(self, mime_type: str) -> str:
        mapping = {
            "image/jpeg": ".jpg",
            "image/png": ".png",
            "image/gif": ".gif",
            "image/webp": ".webp",
            "image/svg+xml": ".svg",
            "application/zip": ".zip",
            "application/json": ".json",
            "application/pdf": ".pdf",
        }
        return mapping.get(_normalize_mime(mime_type), ".bin")

    def register_bytes(
        self,
        record: AssetRecord,
        raw_bytes: bytes,
    ) -> AssetRecord:
        """Register validated bytes without mutating caller's record; Evidence Guard is ALWAYS enforced."""
        self._ensure_storage_boundary_safe()
        working = copy.deepcopy(record)

        if not raw_bytes:
            raise ContentValidationError("Cannot register empty asset bytes.")
        if len(raw_bytes) > self.max_file_size_bytes:
            raise ContentValidationError(
                f"Payload size {len(raw_bytes)} exceeds max_file_size_bytes ({self.max_file_size_bytes})."
            )

        if working.asset_id in self._id_index:
            self._append_rejection_unique(
                self.manifest.rejected_assets,
                {
                    "attempted_asset_id": working.asset_id,
                    "source_url": working.source_url,
                    "reason": "duplicate_asset_id",
                },
            )
            raise DuplicateAssetError(f"Duplicate asset_id '{working.asset_id}'.")

        detected_mime = detect_mime_from_bytes(raw_bytes)
        declared_mime = _normalize_mime(working.mime_type)
        if declared_mime and declared_mime != detected_mime:
            self._append_rejection_unique(
                self.manifest.rejected_assets,
                {
                    "attempted_asset_id": working.asset_id,
                    "source_url": working.source_url,
                    "reason": f"mime_mismatch:declared={declared_mime}:detected={detected_mime}",
                },
            )
            raise ContentValidationError(
                f"MIME mismatch for '{working.asset_id}': declared '{declared_mime}', detected '{detected_mime}'."
            )
        working.mime_type = detected_mime

        sha = compute_sha256(raw_bytes)
        if sha in self._sha_index:
            existing_id = self._sha_index[sha]
            self._append_rejection_unique(
                self.manifest.rejected_assets,
                {
                    "attempted_asset_id": working.asset_id,
                    "existing_asset_id": existing_id,
                    "sha256": sha,
                    "source_url": working.source_url,
                    "reason": "exact_sha256_duplicate",
                },
            )
            raise DuplicateAssetError(f"Exact SHA-256 duplicate of existing asset '{existing_id}' ({sha[:12]}).")

        dhash: str | None = None
        if detected_mime in ("image/jpeg", "image/png", "image/gif", "image/webp"):
            try:
                width, height, dhash = _verify_and_probe_image(raw_bytes)
            except ContentValidationError as exc:
                self._append_rejection_unique(
                    self.manifest.rejected_assets,
                    {
                        "attempted_asset_id": working.asset_id,
                        "source_url": working.source_url,
                        "sha256": sha,
                        "reason": f"corrupt_image:{exc}",
                    },
                )
                raise
            working.width = width
            working.height = height
            working.dhash = dhash
            if dhash:
                for prev_id, prev_dh in self._dhash_index:
                    dist = hamming_distance(dhash, prev_dh)
                    if dist <= self.dhash_warn_threshold:
                        working.warnings.append(
                            f"near_duplicate_dhash_warning:matches={prev_id}:hamming={dist}"
                        )

        working.record_kind = "acquired_file"
        working.sha256 = sha
        working.size_bytes = len(raw_bytes)

        # Evidence Guard is mandatory for all registrations — no caller-controlled bypass flag.
        violations = check_evidence_policy(working)
        if violations:
            codes = ", ".join(v.code for v in violations)
            self._append_rejection_unique(
                self.manifest.rejected_assets,
                {
                    "attempted_asset_id": working.asset_id,
                    "source_url": working.source_url,
                    "sha256": sha,
                    "reason": f"evidence_guard:{codes}",
                },
            )
            raise ValueError(f"Evidence guard rejected asset '{working.asset_id}': {codes}")

        ext = self._ext_for_mime(detected_mime)
        rel_path = f"originals/{sha}{ext}"
        # Check existing original safely via dir_fd + O_NOFOLLOW (avoid path-based dest.exists()).
        try:
            existing_bytes = read_file_safely_no_follow(
                self.storage_dir, rel_path, max_bytes=self.max_file_size_bytes
            )
        except FileNotFoundError:
            _atomic_write_bytes_in_storage(self.storage_dir, rel_path, raw_bytes, readonly=True)
        else:
            existing_sha = compute_sha256(existing_bytes)
            if existing_sha != sha:
                raise ImmutabilityError(
                    f"Tampered original detected at {rel_path}: expected {sha}, got {existing_sha}"
                )

        working.local_original_path = rel_path
        self._sha_index[sha] = working.asset_id
        self._id_index.add(working.asset_id)
        if dhash:
            self._dhash_index.append((working.asset_id, dhash))
        self.manifest.acquired_assets.append(working)
        return working

    def register_catalog_reference(self, ref: CatalogReference) -> CatalogReference:
        """Record an unfetched external dataset pointer (never counted as an acquired asset)."""
        working = copy.deepcopy(ref)
        if working.reference_id in self._ref_id_index:
            raise DuplicateAssetError(f"Duplicate catalog reference_id '{working.reference_id}'.")
        errs = validate_catalog_reference(working)
        if errs:
            raise ValueError(f"Invalid catalog reference '{working.reference_id}': {', '.join(errs)}")
        self._ref_id_index.add(working.reference_id)
        self.manifest.catalog_references.append(working)
        return working

    def record_failure(self, failure: FailedAcquisition) -> None:
        self.manifest.failed_acquisitions.append(copy.deepcopy(failure))

    def resolve_path(self, record: AssetRecord) -> Path:
        """Resolve an acquired asset's path canonically inside storage_dir."""
        return resolve_safe_storage_path(self.storage_dir, record.local_original_path, expect_file=True)

    def verify_integrity(self) -> list[str]:
        """Verify every acquired file stays inside storage_dir, respects size limit, matches SHA-256, and is read-only.

        Reads content and st_mode from the exact same safely opened file descriptor
        (dir_fd + O_NOFOLLOW on POSIX) to eliminate the path re-resolution TOCTOU window.
        """
        errors: list[str] = []
        for a in self.manifest.acquired_assets:
            try:
                data, mode = read_file_and_stat_safely_no_follow(
                    self.storage_dir,
                    a.local_original_path,
                    max_bytes=self.max_file_size_bytes,
                )
            except PathTraversalError as exc:
                errors.append(f"{a.asset_id}:unsafe_path:{exc}")
                continue
            except FileNotFoundError:
                errors.append(f"{a.asset_id}:missing_original_file")
                continue
            except ContentValidationError as exc:
                errors.append(f"{a.asset_id}:size_limit:{exc}")
                continue

            if a.size_bytes is not None and len(data) != a.size_bytes:
                errors.append(f"{a.asset_id}:size_mismatch")
            actual = compute_sha256(data)
            if actual != a.sha256:
                errors.append(f"{a.asset_id}:sha256_mismatch")
            if mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH):
                errors.append(f"{a.asset_id}:original_file_writable")
        return errors

    verify_immutability = verify_integrity

    def save_manifest(self, output_path: Path | None = None) -> Path:
        self._ensure_storage_boundary_safe()
        out = Path(output_path) if output_path else self.manifest_path
        payload = json.dumps(self.manifest.to_dict(), indent=2).encode("utf-8")
        try:
            rel = out.resolve().relative_to(self.storage_dir.resolve())
        except ValueError:
            _atomic_write_bytes(out, payload, readonly=False)
        else:
            _atomic_write_bytes_in_storage(self.storage_dir, rel.as_posix(), payload, readonly=False)
        return out
