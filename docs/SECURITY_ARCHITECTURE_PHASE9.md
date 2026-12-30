# UniverseInMinute Studio — Zero-Cost Private Engine Architecture (Design Only)

**Status:** Design specification only (no private engine repo created and no files migrated — requires explicit owner approval).

## Target Topology (₹0 / Zero Credit Card)

1. **Private `Arsalan2365/uim-studio-engine`** — proprietary intelligence, planning, creative memory, visual critic/repair, cartography, and rendering modules.
2. **Public `Arsalan2365/uim-studio-worker`** — thin free-minutes GitHub Actions harness (`permissions: contents: read`, SHA-pinned actions, workflow dispatch + FFmpeg/Playwright setup + private engine bootstrap + direct Drive upload).
3. **Private `Arsalan2365/uim-studio-web`** — thin frontend UI & serverless `/api/studio` dispatcher.
4. **Vercel Hobby (`universeinminute-studio`)** — PIN-gated UI hosting, 2FA enabled, Preview Deployment Protection enabled, secret env vars marked **Sensitive**.
5. **Private Google Drive (`UniverseInMinute Studio — MASTER SOURCE BACKUP` + `projects/`)** — encrypted-at-rest private backups and final MP4 delivery (replaces public GitHub Actions artifacts for final media and plans).

## Answers to the 8 Required Architecture Questions

### 1. How a public GitHub Actions workflow securely obtains private engine code
- Create a **Fine-Grained Personal Access Token** (or GitHub App installation token) scoped strictly to `Arsalan2365/uim-studio-engine` with **Contents: Read-only** permission and a short expiration (e.g. 90 days).
- Store it in `uim-studio-worker` as a repository secret (`ENGINE_READ_TOKEN`).
- Fetch via shallow clone/tarball in an isolated runtime directory (`./_engine`, deleted in an `if: always()` cleanup step) using `Authorization: Bearer` header or `actions/checkout` with `persist-credentials: false`.

### 2. How credentials are protected from forked PRs and untrusted workflow changes
- Never use `pull_request_target`.
- GitHub Actions automatically withholds repository secrets from forked `pull_request` runs.
- Keep `pull_request` unit-test workflows (`uim_v2_stage1_tests.yml`) completely secret-free.
- Enable **Branch Protection** on `main` (require PR review + prevent direct pushes / workflow edits) and pin every third-party Action to a verified 40-hex commit SHA.
- Restrict `workflow_dispatch` inputs so they are passed through `env:` (never interpolated directly into shell commands) and allow-listed.

### 3. Preventing accidental leakage in logs, artifacts, caches, Docker layers, or outputs
- **Logs:** Disable `set -x` / verbose tracing during engine bootstrap; never print file contents or env vars; register dynamic secrets with `::add-mask::`.
- **Artifacts:** Never upload `.py` source, `plan/*.json`, `.env`, or bundles to GitHub Actions artifacts. Upload final MP4s **directly to private Google Drive** (owner-only or unlisted only when explicitly requested).
- **Caches:** Never cache `./_engine` or credentials in `actions/cache`.
- **Docker layers:** Never `COPY` proprietary engine source into public GHCR images (`uim-runner`, `uim-vintage`). Keep images strictly runtime dependencies (Python, FFmpeg, Playwright, Chromium, ONNX Runtime).

### 4. How the public runner executes rendering without publishing proprietary source
- Runtime-only flow: install/pull public container -> fetch private engine tarball into ephemeral RAM/workspace dir -> run documentary render -> upload final MP4/contact sheet directly to private Google Drive -> `rm -rf ./_engine` in `if: always()` cleanup step.
- Only the runner's generic exit status and sanitized summary metrics appear in workflow logs.

### 5. Failure behavior when private repo access or token fails
- **Fail-closed:** Missing `ENGINE_READ_TOKEN`, expired token, or non-200 HTTP response immediately aborts the job with a non-zero exit code. It never falls back to stale public code or prints HTTP headers/tokens.

### 6. Preserving free standard GitHub-hosted runner usage
- Public repositories on GitHub Free receive **unlimited standard GitHub-hosted runner minutes** (Linux `ubuntu-latest`, 4 vCPU / 16 GB RAM on public repos) at ₹0.
- The thin `uim-studio-worker` remains **Public**, so rendering stays completely free while proprietary modules reside in private `uim-studio-engine`.
- Caveat: Note GitHub's Acceptable Use Policy — standard public runners are intended for legitimate CI/CD and open workflows; keep execution respectful of fair-use limits.

### 7. Real concurrency, runtime, storage, and quota limits
- **Public repo Actions:** 20 concurrent jobs, 6-hour max per job, 500 MB free artifact storage (avoided by uploading directly to Drive).
- **Private repo (`uim-studio-engine`):** 2,000 free min/month if workflows run inside it (avoided by only *fetching* from it inside public `uim-studio-worker`).
- **Vercel Hobby:** 100 GB bandwidth/month, 10s–60s serverless function limits, single non-commercial owner.
- **Google Drive free tier:** 15 GB total storage across Drive/Gmail/Photos (monitor large MP4 renders and rotate old intermediates).

### 8. Safe migration without losing history, assets, or functionality
- Never delete `uim-studio-worker` or rewrite its Git history immediately.
- Use `git filter-repo` on a **fresh clone** to export `uim_engine_v2/` + `uim_v2/` + commit history into new **private** `uim-studio-engine`.
- Verify all `205+` tests pass when `uim-studio-worker` fetches `uim-studio-engine` at runtime in a staging branch first.
- Keep verified Git bundles in private Google Drive (`UniverseInMinute Studio — MASTER SOURCE BACKUP`) throughout migration.
- Owner approval is required before creating `uim-studio-engine`, rotating tokens, or trimming `uim-studio-worker`.
