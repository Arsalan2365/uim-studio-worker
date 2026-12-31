"""Deterministic Canonical Google Drive Source Sync, Artifact Bundle & Chapter Integrity.

Single authoritative implementation imported directly by:
- `.github/workflows/uim_canonical_drive_runner.yml`
- `uim_engine_v2/qa/test_canonical_drive_sync.py`

Guarantees:
1. Exact `drive_file_id` resolution when pinned in SOURCE_MANIFEST.json.
2. Hard failure (`AmbiguousDriveMappingError`) on unpinned duplicate sibling filenames.
3. Strict SHA-256 verification against both SOURCE_MANIFEST.json and SHA256SUMS.txt.
4. Strict path-traversal, drive-letter, absolute-path, and symlink-escape rejection.
5. Strict manifest provenance check (`version == source_version`, unique paths, exact count).
6. Single predictable artifact bundle layout (`bundle_dir/runtime/` and `bundle_dir/plan/`).
7. Atomic promotion of isolated chapter retry attempts (never reusing partial output).
8. Strict assembly verification (exact planned chapter count/order, zero missing/extra/duplicate
   chapter dirs, zero unlisted files inside chapter dirs, symlink-escape & SHA-256 checks).
9. Recursive, deterministic `FINAL_SHA256SUMS.txt` generation excluding itself.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import re
import shutil
from dataclasses import dataclass
from typing import Any, Protocol


class DriveSyncError(RuntimeError):
    """Base error for canonical Drive source synchronization and artifact integrity."""


class AmbiguousDriveMappingError(DriveSyncError):
    """Raised when multiple Drive files match a path without an explicit file ID."""


class MissingDriveFileError(DriveSyncError):
    """Raised when a required manifest, bundle, or chapter file cannot be found."""


class ChecksumMismatchError(DriveSyncError):
    """Raised when a file's SHA-256 does not match the manifest or checksum file."""


class UnsafePathError(DriveSyncError):
    """Raised when a path attempts traversal, absolute escape, symlink escape, or invalid chars."""


class ManifestProvenanceError(DriveSyncError):
    """Raised when manifest metadata, version fields, counts, or chapter sets are invalid."""


class DriveBackend(Protocol):
    """Minimal Drive client interface (satisfied by Google Drive v3 adapter or test fake)."""

    def list_children(self, folder_id: str) -> list[dict[str, Any]]:
        ...

    def download_file(self, file_id: str) -> bytes:
        ...


class GoogleDriveV3Adapter:
    """Thin adapter around `googleapiclient.discovery` Drive v3 service."""

    def __init__(self, service: Any) -> None:
        self._svc = service

    def list_children(self, folder_id: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        token: str | None = None
        while True:
            res = (
                self._svc.files()
                .list(
                    q=f"'{folder_id}' in parents and trashed=false",
                    fields="nextPageToken,files(id,name,mimeType,modifiedTime,size)",
                    pageSize=200,
                    pageToken=token,
                )
                .execute()
            )
            items.extend(res.get("files") or [])
            token = res.get("nextPageToken")
            if not token:
                return items

    def download_file(self, file_id: str) -> bytes:
        from googleapiclient.http import MediaIoBaseDownload

        request = self._svc.files().get_media(fileId=file_id)
        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        return buf.getvalue()


FOLDER_MIME = "application/vnd.google-apps.folder"
GOOGLE_APP_MIME_PREFIX = "application/vnd.google-apps."
DRIVE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,200}$")
SHA256_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})  (.+)$")
CHAPTER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_safe_relative_path(raw_path: str, label: str = "path") -> pathlib.PurePosixPath:
    """Validate that `raw_path` is a safe, non-escaping relative POSIX path."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise UnsafePathError(f"Empty or non-string {label}.")
    if "\x00" in raw_path or "\\" in raw_path:
        raise UnsafePathError(f"Unsafe character in {label}: {raw_path!r}")
    if re.match(r"^[A-Za-z]:", raw_path):
        raise UnsafePathError(f"Drive-letter path rejected for {label}: {raw_path!r}")
    rel = pathlib.PurePosixPath(raw_path)
    if rel.is_absolute() or not rel.parts:
        raise UnsafePathError(f"Absolute or empty {label} rejected: {raw_path!r}")
    for part in rel.parts:
        if part in ("", ".", "..") or "/" in part or "\\" in part or "\x00" in part:
            raise UnsafePathError(f"Unsafe path component {part!r} in {label}: {raw_path!r}")
    return rel


def safe_join(root: pathlib.Path, rel: pathlib.PurePosixPath, *, reject_symlinks: bool = True) -> pathlib.Path:
    """Join `root` and validated `rel`, rejecting symlinks and paths escaping `root`."""
    root_resolved = root.resolve()
    cur = root_resolved
    for part in rel.parts:
        cur = cur / part
        if reject_symlinks and cur.is_symlink():
            raise UnsafePathError(f"Symlink rejected for {rel.as_posix()} under {root_resolved}")
    resolved = cur.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise UnsafePathError(f"Path escapes root {root_resolved}: {rel.as_posix()}") from exc
    return resolved


def parse_sha256sums(text: str) -> dict[str, str]:
    """Parse standard `SHA256SUMS.txt` (`<64-hex>  <relative_path>`)."""
    checksum_map: dict[str, str] = {}
    for line_no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        m = SHA256_LINE_RE.fullmatch(line)
        if not m:
            raise ManifestProvenanceError(f"Invalid SHA256SUMS record on line {line_no}: {line!r}")
        digest, raw_rel = m.groups()
        rel = validate_safe_relative_path(raw_rel, label="checksum path")
        norm = rel.as_posix()
        if norm in checksum_map:
            raise ManifestProvenanceError(f"Duplicate checksum path in SHA256SUMS.txt: {norm}")
        checksum_map[norm] = digest.lower()
    return checksum_map


def _resolve_unique_child(
    backend: DriveBackend,
    parent_id: str,
    name: str,
    want_folder: bool,
    context_path: str,
) -> dict[str, Any]:
    children = backend.list_children(parent_id)
    matches = []
    for item in children:
        if item.get("name") != name:
            continue
        mime = item.get("mimeType", "")
        if want_folder:
            if mime == FOLDER_MIME:
                matches.append(item)
        else:
            if mime == FOLDER_MIME or mime.startswith(GOOGLE_APP_MIME_PREFIX):
                continue
            matches.append(item)

    if not matches:
        kind = "folder" if want_folder else "file"
        raise MissingDriveFileError(
            f"Missing canonical Drive {kind} for '{context_path}' under parent '{parent_id}'."
        )
    if len(matches) > 1:
        details = ", ".join(
            f"id={m.get('id')} (modifiedTime={m.get('modifiedTime', 'unknown')})"
            for m in matches
        )
        raise AmbiguousDriveMappingError(
            f"Ambiguous Drive mapping for '{context_path}': {len(matches)} siblings share name "
            f"'{name}' under parent '{parent_id}': [{details}]. "
            "Pin explicit `drive_file_id` in SOURCE_MANIFEST.json or deduplicate Drive siblings."
        )
    return matches[0]


def _resolve_path_deterministically(
    backend: DriveBackend,
    root_folder_id: str,
    rel: pathlib.PurePosixPath,
    folder_cache: dict[tuple[str, str], str],
) -> str:
    cur_parent = root_folder_id
    built_parts: list[str] = []
    for folder_name in rel.parts[:-1]:
        built_parts.append(folder_name)
        key = (cur_parent, folder_name)
        if key not in folder_cache:
            folder_item = _resolve_unique_child(
                backend,
                cur_parent,
                folder_name,
                want_folder=True,
                context_path="/".join(built_parts),
            )
            folder_cache[key] = folder_item["id"]
        cur_parent = folder_cache[key]

    file_item = _resolve_unique_child(
        backend,
        cur_parent,
        rel.parts[-1],
        want_folder=False,
        context_path=rel.as_posix(),
    )
    return file_item["id"]


@dataclass(frozen=True)
class SyncResult:
    canonical_folder_id: str
    source_version: str
    manifest_sha256: str
    sums_sha256: str
    synced_files: int
    materialized_files: int
    used_explicit_file_ids: int
    sync_dir: pathlib.Path
    runtime_dir: pathlib.Path


def sync_canonical_source(
    backend: DriveBackend,
    folder_id: str,
    sync_dir: pathlib.Path,
    runtime_dir: pathlib.Path,
    *,
    manifest_file_id: str | None = None,
    sums_file_id: str | None = None,
    strict_version_match: bool = True,
) -> SyncResult:
    """Deterministically download, verify, and materialize canonical Drive source."""
    if not DRIVE_ID_RE.fullmatch(folder_id or ""):
        raise UnsafePathError(f"Invalid canonical Drive folder ID: {folder_id!r}")

    sync_dir.mkdir(parents=True, exist_ok=True)
    runtime_dir.mkdir(parents=True, exist_ok=True)
    folder_cache: dict[tuple[str, str], str] = {}

    if manifest_file_id:
        if not DRIVE_ID_RE.fullmatch(manifest_file_id):
            raise UnsafePathError(f"Invalid manifest_file_id: {manifest_file_id!r}")
        resolved_manifest_id = manifest_file_id
    else:
        resolved_manifest_id = _resolve_path_deterministically(
            backend, folder_id, pathlib.PurePosixPath("SOURCE_MANIFEST.json"), folder_cache
        )
    manifest_bytes = backend.download_file(resolved_manifest_id)
    manifest_sha = sha256_bytes(manifest_bytes)
    (sync_dir / "SOURCE_MANIFEST.json").write_bytes(manifest_bytes)

    if sums_file_id:
        if not DRIVE_ID_RE.fullmatch(sums_file_id):
            raise UnsafePathError(f"Invalid sums_file_id: {sums_file_id!r}")
        resolved_sums_id = sums_file_id
    else:
        resolved_sums_id = _resolve_path_deterministically(
            backend, folder_id, pathlib.PurePosixPath("SHA256SUMS.txt"), folder_cache
        )
    sums_bytes = backend.download_file(resolved_sums_id)
    sums_sha = sha256_bytes(sums_bytes)
    (sync_dir / "SHA256SUMS.txt").write_bytes(sums_bytes)

    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ManifestProvenanceError(f"SOURCE_MANIFEST.json is not valid UTF-8 JSON: {exc}") from exc

    if manifest.get("canonical_folder_id") != folder_id:
        raise ManifestProvenanceError(
            f"Manifest canonical_folder_id {manifest.get('canonical_folder_id')!r} "
            f"does not match requested folder_id {folder_id!r}."
        )

    version_field = str(manifest.get("version") or "").strip()
    source_version_field = str(manifest.get("source_version") or "").strip()
    if strict_version_match and version_field and source_version_field and version_field != source_version_field:
        raise ManifestProvenanceError(
            f"Manifest version mismatch: version={version_field!r} != "
            f"source_version={source_version_field!r}. Reconcile manifest before execution."
        )
    resolved_version = version_field or source_version_field
    if not resolved_version:
        raise ManifestProvenanceError("Manifest is missing both 'version' and 'source_version'.")

    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        raise ManifestProvenanceError("SOURCE_MANIFEST.json has no valid 'files' list.")
    if manifest.get("file_count") is not None and len(entries) != manifest.get("file_count"):
        raise ManifestProvenanceError(
            f"Manifest file_count={manifest.get('file_count')} != len(files)={len(entries)}."
        )

    checksum_map = parse_sha256sums(sums_bytes.decode("utf-8"))

    seen_drive_paths: set[str] = set()
    seen_runtime_paths: set[str] = set()
    explicit_id_count = 0

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ManifestProvenanceError(f"Manifest entry #{idx} is not an object.")
        raw_dp = entry.get("drive_path", "")
        raw_rp = entry.get("runtime_path", "")
        expected_sha = str(entry.get("sha256", "")).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
            raise ManifestProvenanceError(f"Invalid SHA-256 in manifest for {raw_dp!r}: {expected_sha!r}")

        drive_rel = validate_safe_relative_path(raw_dp, label="manifest drive_path")
        runtime_rel = validate_safe_relative_path(raw_rp, label="manifest runtime_path")
        dp_norm = drive_rel.as_posix()
        rp_norm = runtime_rel.as_posix()

        if dp_norm in seen_drive_paths:
            raise ManifestProvenanceError(f"Duplicate manifest drive_path: {dp_norm}")
        if rp_norm in seen_runtime_paths:
            raise ManifestProvenanceError(f"Duplicate manifest runtime_path: {rp_norm}")
        seen_drive_paths.add(dp_norm)
        seen_runtime_paths.add(rp_norm)

        if checksum_map.get(dp_norm) != expected_sha:
            raise ChecksumMismatchError(
                f"Manifest/SHA256SUMS disagreement for {dp_norm}: "
                f"manifest={expected_sha}, sums={checksum_map.get(dp_norm)}"
            )

        explicit_fid = entry.get("drive_file_id") or entry.get("file_id")
        if explicit_fid:
            if not DRIVE_ID_RE.fullmatch(str(explicit_fid)):
                raise UnsafePathError(f"Invalid drive_file_id for {dp_norm}: {explicit_fid!r}")
            target_fid = str(explicit_fid)
            explicit_id_count += 1
        else:
            target_fid = _resolve_path_deterministically(backend, folder_id, drive_rel, folder_cache)

        raw_bytes = backend.download_file(target_fid)
        actual_sha = sha256_bytes(raw_bytes)
        if actual_sha != expected_sha:
            raise ChecksumMismatchError(
                f"SHA-256 mismatch for {dp_norm} (file_id={target_fid}): "
                f"expected={expected_sha}, actual={actual_sha}"
            )

        sync_dest = safe_join(sync_dir, drive_rel)
        sync_dest.parent.mkdir(parents=True, exist_ok=True)
        sync_dest.write_bytes(raw_bytes)

        runtime_dest = safe_join(runtime_dir, runtime_rel)
        runtime_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sync_dest, runtime_dest)

    if seen_drive_paths != set(checksum_map.keys()):
        only_sums = sorted(set(checksum_map.keys()) - seen_drive_paths)
        only_manifest = sorted(seen_drive_paths - set(checksum_map.keys()))
        raise ManifestProvenanceError(
            f"Manifest and SHA256SUMS file sets differ: only_in_sums={only_sums[:5]}, "
            f"only_in_manifest={only_manifest[:5]}"
        )

    return SyncResult(
        canonical_folder_id=folder_id,
        source_version=resolved_version,
        manifest_sha256=manifest_sha,
        sums_sha256=sums_sha,
        synced_files=len(entries),
        materialized_files=len(entries),
        used_explicit_file_ids=explicit_id_count,
        sync_dir=sync_dir,
        runtime_dir=runtime_dir,
    )


def verify_bundle_layout(bundle_dir: pathlib.Path, *, require_plan: bool = True) -> tuple[pathlib.Path, pathlib.Path]:
    """Verify exact uploaded/downloaded single-directory artifact layout:
    - `<bundle_dir>/runtime/canonical_entrypoint.py`
    - `<bundle_dir>/runtime/requirements.txt`
    - `<bundle_dir>/plan/plan_summary.json` (when `require_plan=True`)
    - `<bundle_dir>/plan/SOURCE_MANIFEST.json` (when `require_plan=True`)
    """
    runtime_dir = safe_join(bundle_dir, pathlib.PurePosixPath("runtime"))
    plan_dir = safe_join(bundle_dir, pathlib.PurePosixPath("plan"))
    for req_rel in ("runtime/canonical_entrypoint.py", "runtime/requirements.txt"):
        p = safe_join(bundle_dir, pathlib.PurePosixPath(req_rel))
        if not p.is_file():
            raise MissingDriveFileError(f"Missing required bundle runtime file: {p}")
    if require_plan:
        for req_rel in ("plan/plan_summary.json", "plan/SOURCE_MANIFEST.json"):
            p = safe_join(bundle_dir, pathlib.PurePosixPath(req_rel))
            if not p.is_file():
                raise MissingDriveFileError(f"Missing required bundle plan file: {p}")
    return runtime_dir, plan_dir


def promote_chapter_attempt_atomically(attempt_dir: pathlib.Path, final_chapter_dir: pathlib.Path) -> pathlib.Path:
    """Atomically promote a successful fresh retry attempt directory and write its checksums.

    Never merges into or reuses an existing partial directory.
    """
    if not attempt_dir.is_dir():
        raise MissingDriveFileError(f"Successful chapter attempt dir does not exist: {attempt_dir}")
    files = [p for p in attempt_dir.rglob("*") if p.is_file()]
    if not files:
        raise MissingDriveFileError(f"Chapter attempt dir is empty: {attempt_dir}")

    # Compute checksums inside the isolated attempt dir BEFORE promotion
    write_chapter_checksum_manifest(attempt_dir)

    final_chapter_dir.parent.mkdir(parents=True, exist_ok=True)
    if final_chapter_dir.exists():
        # Atomic swap using sibling backup name
        backup_dir = final_chapter_dir.with_name(f".{final_chapter_dir.name}.old.{os.getpid()}")
        if backup_dir.exists():
            shutil.rmtree(backup_dir)
        os.replace(final_chapter_dir, backup_dir)
        try:
            os.replace(attempt_dir, final_chapter_dir)
        except Exception:
            os.replace(backup_dir, final_chapter_dir)
            raise
        shutil.rmtree(backup_dir, ignore_errors=True)
    else:
        os.replace(attempt_dir, final_chapter_dir)
    return final_chapter_dir


def extract_ordered_chapter_ids(plan_summary_path: pathlib.Path) -> list[str]:
    """Return validated, deterministically ordered chapter IDs from plan_summary.json."""
    data = json.loads(plan_summary_path.read_text(encoding="utf-8"))
    chapters = data.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        raise ManifestProvenanceError("plan_summary.json contains no chapters list.")
    ordered: list[str] = []
    seen: set[str] = set()
    for ch in chapters:
        cid = ch if isinstance(ch, str) else ch.get("chapter_id", ch.get("id", ""))
        if not isinstance(cid, str) or not CHAPTER_ID_RE.fullmatch(cid):
            raise UnsafePathError(f"Invalid chapter_id in plan_summary.json: {cid!r}")
        if cid in seen:
            raise ManifestProvenanceError(f"Duplicate chapter_id in plan_summary.json: {cid!r}")
        seen.add(cid)
        ordered.append(cid)
    return ordered


def write_checksum_manifest(root_dir: pathlib.Path, manifest_filename: str) -> pathlib.Path:
    """Recursively and deterministically write `<64-hex>  <posix_rel_path>` excluding itself."""
    out_path = safe_join(root_dir, validate_safe_relative_path(manifest_filename, label="checksum filename"))
    root_resolved = root_dir.resolve()
    entries: list[tuple[str, str]] = []
    for p in root_resolved.rglob("*"):
        if p.is_symlink():
            raise UnsafePathError(f"Symlink encountered while generating checksums: {p}")
        if not p.is_file():
            continue
        rel = p.relative_to(root_resolved).as_posix()
        if rel == manifest_filename:
            continue
        entries.append((rel, sha256_bytes(p.read_bytes())))
    if not entries:
        raise MissingDriveFileError(f"Cannot write checksum manifest for empty directory: {root_dir}")
    entries.sort(key=lambda kv: kv[0])
    out_path.write_text("".join(f"{digest}  {rel}\n" for rel, digest in entries), encoding="utf-8")
    return out_path


def write_chapter_checksum_manifest(chapter_dir: pathlib.Path) -> pathlib.Path:
    """Write deterministic `chapter_sha256sums.txt` for all files inside a chapter dir."""
    return write_checksum_manifest(chapter_dir, "chapter_sha256sums.txt")


def write_final_checksum_manifest(final_dir: pathlib.Path) -> pathlib.Path:
    """Recursively & deterministically write `FINAL_SHA256SUMS.txt` excluding itself."""
    return write_checksum_manifest(final_dir, "FINAL_SHA256SUMS.txt")


def verify_all_chapters_for_assembly(
    plan_summary_path: pathlib.Path,
    chapters_root: pathlib.Path,
) -> list[pathlib.Path]:
    """Strictly verify all chapters before final assembly:
    - Exact planned chapter count and ordering.
    - Reject missing, extra, or duplicate chapter directories.
    - Reject absolute paths, traversal, and symlink escapes.
    - Verify every checksum entry AND verify ALL produced files are represented.
    """
    ordered_ids = extract_ordered_chapter_ids(plan_summary_path)
    expected_set = set(ordered_ids)

    if not chapters_root.is_dir():
        raise MissingDriveFileError(f"Chapters root directory does not exist: {chapters_root}")

    actual_entries = sorted(p.name for p in chapters_root.iterdir() if not p.name.startswith("."))
    actual_set = set(actual_entries)
    extra_dirs = sorted(actual_set - expected_set)
    missing_dirs = sorted(expected_set - actual_set)
    if missing_dirs:
        raise MissingDriveFileError(f"Missing required chapter directories for assembly: {missing_dirs}")
    if extra_dirs:
        raise ManifestProvenanceError(f"Unexpected extra chapter artifacts in chapters_root: {extra_dirs}")

    verified_dirs: list[pathlib.Path] = []
    for cid in ordered_ids:
        cdir = safe_join(chapters_root, pathlib.PurePosixPath(cid), reject_symlinks=True)
        if not cdir.is_dir():
            raise MissingDriveFileError(f"Required chapter '{cid}' is not a directory.")
        sums_file = safe_join(cdir, pathlib.PurePosixPath("chapter_sha256sums.txt"), reject_symlinks=True)
        if not sums_file.is_file():
            raise MissingDriveFileError(
                f"Required chapter '{cid}' is missing chapter_sha256sums.txt."
            )
        expected_map = parse_sha256sums(sums_file.read_text(encoding="utf-8"))
        if not expected_map:
            raise ManifestProvenanceError(f"Chapter '{cid}' has empty chapter_sha256sums.txt.")

        # 1. Verify every checksum entry exists, is not a symlink escape, and matches SHA-256
        for rel_str, expected_sha in expected_map.items():
            fpath = safe_join(cdir, pathlib.PurePosixPath(rel_str), reject_symlinks=True)
            if not fpath.is_file():
                raise MissingDriveFileError(f"Chapter '{cid}' missing checksummed file: {rel_str}")
            actual_sha = sha256_bytes(fpath.read_bytes())
            if actual_sha != expected_sha:
                raise ChecksumMismatchError(
                    f"Chapter '{cid}' checksum mismatch for {rel_str}: "
                    f"expected={expected_sha}, actual={actual_sha}"
                )

        # 2. Verify ALL produced files in chapter dir are covered by chapter_sha256sums.txt
        actual_files: set[str] = set()
        for p in cdir.rglob("*"):
            if p.is_symlink():
                raise UnsafePathError(f"Symlink detected inside chapter '{cid}': {p}")
            if not p.is_file():
                continue
            rel_str = p.relative_to(cdir).as_posix()
            if rel_str == "chapter_sha256sums.txt":
                continue
            actual_files.add(rel_str)

        unlisted = sorted(actual_files - set(expected_map.keys()))
        if unlisted:
            raise ManifestProvenanceError(
                f"Chapter '{cid}' contains unlisted files missing from chapter_sha256sums.txt: {unlisted}"
            )
        verified_dirs.append(cdir)

    return verified_dirs
