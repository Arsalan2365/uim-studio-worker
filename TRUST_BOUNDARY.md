# Bootstrap Trust Boundary & Dependency Diagram

## Problem Fixed (Blocker 1 — Bootstrap Import Cycle)
`Arsalan2365/uim-studio-worker` `main` contains zero `uim_engine_v2/` files.
Previously, `.github/workflows/uim_canonical_drive_runner.yml` attempted to import
`uim_engine_v2.orchestration.canonical_drive_sync` immediately after `actions/checkout@v4`
and *before* downloading `uim_engine_v2/` from Google Drive.

## Trust Boundary
1. **Trusted Pre-Sync Root (`bootstrap/` in GitHub worker repo):**
   - `bootstrap/canonical_drive_sync.py` (stdlib-only; zero imports from `uim_engine_v2`).
   - `bootstrap/canonical_drive_sync.sha256` (pinned SHA-256 digest checked via `sha256sum -c` *before* Python imports the module).
2. **Untrusted External Input (Google Drive):**
   - Nothing downloaded from Drive is imported or executed until:
     - `SOURCE_MANIFEST.json` passes `strict_version_match=True` (`version == source_version`), unique path checks, exact `file_count`, and safe-path validation.
     - Every downloaded file matches its exact SHA-256 in both `SOURCE_MANIFEST.json` and `SHA256SUMS.txt`.
3. **Post-Sync Cross-Check:**
   - If the downloaded canonical engine also includes `uim_engine_v2/orchestration/canonical_drive_sync.py`, the workflow asserts its SHA-256 equals `bootstrap/canonical_drive_sync.py` (hard failure on drift).
   - If absent (as in Phase 4.6.1 canonical Drive), the workflow logs that absence and continues using the verified `bootstrap/canonical_drive_sync.py`.
4. **Downstream Matrix Jobs (`render_chapter`, `assemble_final`):**
   - `sync_and_plan` copies `bootstrap/` into `/tmp/uim_bundle/bootstrap/`.
   - Both downstream jobs verify `bootstrap/canonical_drive_sync.sha256` AND `plan/SOURCE_MANIFEST.json` SHA-256 against `needs.sync_and_plan.outputs.manifest_sha256` before importing.

## Dependency Diagram
```
[GitHub worker repo: actions/checkout@v4]
  (contains bootstrap/, zero uim_engine_v2/ files)
           |
           v
[sha256sum -c bootstrap/canonical_drive_sync.sha256]  <-- self-integrity gate
           |
           v
[import bootstrap.canonical_drive_sync]  (stdlib-only, no uim_engine_v2 import)
           |
           v
[sync_canonical_source(..., strict_version_match=True)]
  - downloads SOURCE_MANIFEST.json + SHA256SUMS.txt
  - validates version == source_version & exact drive_file_id resolution
  - downloads & SHA-256 verifies all 98 canonical files into /tmp/uim_bundle/runtime/
  - rejects path traversal, symlink escapes, and unpinned duplicates
           |
           v
[Optional cross-check: canonical_drive_sync.py in runtime/ == bootstrap/ SHA-256]
           |
           v
[Copy bootstrap/ -> /tmp/uim_bundle/bootstrap/ + plan/SOURCE_MANIFEST.json]
           |
           v
[Upload single artifact: uim-bundle-<run_id>]
           |
     +-----+-----+
     |           |
     v           v
[render_chapter] [assemble_final]
  - verify bootstrap sha256sum -c
  - verify plan/SOURCE_MANIFEST.json sha256 == job output
  - import bootstrap.canonical_drive_sync
  - atomic chapter promotion / recursive FINAL_SHA256SUMS.txt
```

## Update Process
To update `canonical_drive_sync.py`, update `bootstrap/canonical_drive_sync.py`,
`bootstrap/canonical_drive_sync.sha256`, and `uim_engine_v2/orchestration/canonical_drive_sync.py`
together in a single reviewed commit and re-run the test suite.
