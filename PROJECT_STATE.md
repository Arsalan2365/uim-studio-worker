# UniverseInMinute Studio — Production Integration State

Last updated: 2026-12-31
Status: canonical dispatch + output publication integration merged; end-to-end documentary run still pending.

## Accepted production goal
A topic-agnostic documentary system: topic + duration + aspect ratio -> grounded research -> script and evidence review -> visual direction and storyboard -> narration/TTS -> semantically faithful cinematic rendering -> continuity and anti-slideshow QA -> repair/re-render -> assembled MP4 and project assets.

## Non-negotiable constraints
- Reuse the canonical engine and existing modules. Do not create parallel/duplicate engines.
- Topic-agnostic: no topic-specific templates or hardcoded scene sequences.
- Visuals must explain and advance the narration, not decorate it.
- No slideshow/PPT-like output, generic asset swapping, or repetitive motion templates.
- CPU-first; no paid API/service or billing dependency. Use Gemini free-tier models only where currently eligible; quota exhaustion must have a graceful path.
- Telegram is intentionally disabled. ntfy is the notification preference.
- Cloudflare is optional and must never trigger paid usage. Its credentials must only be passed to code paths that actually use free-tier Cloudflare services.
- Preserve script/storyboard human approval gates.
- 30 seconds to 60 minutes is the requested duration range, but duration-specific performance and quality must be proven. Do not claim 60-minute cinematic readiness without a real render.

## Verified repository/deployment facts
- Worker repository: Arsalan2365/uim-studio-worker.
- Baseline main commit: 7283403efa02a1d91d2ca2c5b541ee56f7f24ac5 (Phase 4.7 R2).
- Canonical engine source is downloaded from Google Drive at workflow runtime using pinned manifest ID 1ZBjPIRDWwTP68ImLxmmfs_Bwn874yVuL and expected SHA-256 f678a5b438242f0f1e03c01aef14fc934a8cc914725ffc597ff62c097d58aa1b.
- Phase 4.7 healthcheck passed and verified 98/98 explicit Drive IDs. This is a healthcheck, not a documentary production proof.
- Vercel project: universeinminute-studio, domain universeinminute-studio.vercel.app.
- The current Vercel API start_60min path dispatches uim_vintage_matrix.yml, not uim_canonical_drive_runner.yml. Its status path polls the vintage workflow and legacy Drive job folders. Therefore the canonical worker workflow is not yet the complete UI-backed production path.

## Merged integration commits
- Worker main: b002e200e4db311559390c4cc6d18934705ef291 (canonical workflow job correlation and Drive output publication).
- Web main: 356884752c7bdc44b9da7157aeb6e63a3a942088 (Studio dispatch/status now target canonical workflow).
- Vercel production deployment for web commit: dpl_C3wNNgV2yKo139x9feFkY83qBT1o, READY.

## Remaining verification
- No end-to-end canonical produce run has yet been executed through the live Studio UI.
- Verify that the configured GOOGLE_DRIVE_CREDENTIALS can create/upload into the canonical Drive folder; the workflow now publishes the MP4 and status.json there, but this write path is not yet runtime-proven.
- Confirm exact workflow-run correlation and UI retrieval using a short smoke documentary before claiming production integration complete.

## Completion definition
Do not mark complete until the Vercel UI submits a canonical production job, the worker runs the canonical engine, progress and errors are surfaced against that exact job, and the final MP4 plus associated assets are retrievable in the UI. Validate with at least two meaningfully different domains and report actual duration, resolution, FPS, audio, semantic QA, continuity QA, slideshow-risk, and render timing. Unit tests and healthcheck alone are insufficient.

## Known architectural gap to close
The canonical workflow currently supports healthcheck/plan/produce via workflow_dispatch, while the Vercel API's existing start_60min/status behavior is wired to the legacy VintageDossier workflow. Integrate these paths rather than adding another pipeline. Keep Telegram absent. Do not assume Cloudflare secrets are absent; earlier evidence showed they were configured, but Phase 4.7 workflow did not inject them.
