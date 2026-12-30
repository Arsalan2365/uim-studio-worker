# UNIVERSEINMINUTE STUDIO — AUTHORITATIVE MASTER SYSTEM BLUEPRINT

- **Document Version:** `1.0.0`
- **Date:** `2026-12-31` (UTC `2026-12-30T22:20Z`)
- **Authoritative Locations (Byte-for-Byte Identical):**
  - Google Drive: `UniverseInMinute_Studio/architecture/UNIVERSEINMINUTE_MASTER_SYSTEM_BLUEPRINT.md`
  - GitHub: `Arsalan2365/uim-studio-worker` (`main`) → `architecture/UNIVERSEINMINUTE_MASTER_SYSTEM_BLUEPRINT.md`
- **Status Classification Key Used Throughout This Blueprint:**
  - **`[VERIFIED FACT]`** — Directly observed in primary source files, Git commits, Google Drive records, Vercel repo code, or live API responses.
  - **`[EXISTING IMPLEMENTATION]`** — Code, workflow, or storage artifact that exists today (with exact branch/path and whether it is wired into production or isolated).
  - **`[PROPOSED ARCHITECTURE]`** — Target unified design to be built and wired.
  - **`[UNVERIFIED ASSUMPTION]`** — Capacity, quota, or runtime estimate not yet empirically proven at target scale.
  - **`[UNRESOLVED DECISION]`** — Explicit design choice requiring owner or engineering sign-off before execution.

---

## 1. Executive Product Definition

### 1.1 Product Mission `[PROPOSED ARCHITECTURE]`
UniverseInMinute Studio is a unified, topic-independent, autonomous documentary production system designed to produce publishable, monetizable, faceless documentaries from **30 seconds to 60 minutes** at **1920×1080 (16:9) or 1080×1920 (9:16), 24 FPS**, with **60-minute long-form documentaries as a first-class engineering target**.

The owner's intended interaction surface is minimal:
1. **Input:** Documentary topic + target duration (+ optional aspect ratio / custom script override).
2. **Optional Human-in-the-Loop Gates:**
   - **Gate A (Script Approval):** Approve or request revision on the researched, evidence-linked script before visual layout and TTS spending.
   - **Gate B (Visual Storyboard / Layout Approval):** Inspect chapter-wise visual direction, camera journeys, and probe sheets before full chapter rendering.
3. **Autonomous Execution:** Research, evidence validation, scriptwriting, creative direction, asset acquisition & provenance, geospatial cartography, narration synthesis, parallel chapter rendering, timeline assembly, typography, sound design/mixing, independent visual QA, targeted self-healing repair, thumbnail generation, SEO/chapter/Shorts packaging, and Drive delivery (with **YouTube upload hard-locked to `Private` by default**, plus manual Public/Schedule toggle inside the Studio UI).

### 1.2 Hard Product Constraints `[VERIFIED FACT]`
- **Universal Subject Scope:** Must work without topic-specific hardcoding across history, science, astronomy, biology, geography, economics, engineering, technology, biographies, mysteries, disasters, and arbitrary unseen subjects.
- **Visual Craft Bar:** Editorial documentary storytelling inspired by the pacing, visual authority, and narrative clarity of *MagnatesMedia*, *Vox*, and *Saqlain Khan*, with a distinct UniverseInMinute identity — strictly prohibiting AI-slideshow slop, PowerPoint templates, decorative shapes, and meaningless pan-and-zoom.
- **Economic & Compute Boundary:** ₹0 / zero-credit-card / zero-GPU infrastructure using free-tier CPU-only GitHub Actions runners (`ubuntu-latest`), Google Drive canonical storage, Vercel Hobby frontend/API, and free-tier Gemini / Cloudflare APIs where available.
- **Capacity Objective `[UNVERIFIED ASSUMPTION]`:** Long-term target of **30–40 sixty-minute documentaries per month**. This is a **capacity objective to validate empirically**, not an assumed guarantee, because it is bounded by free-tier Gemini TTS daily quotas, GitHub Actions runner availability/concurrency, and public-archive rate limits.

---

## 2. Verified Existing-System Inventory

Primary-source audit of Google Drive, `Arsalan2365/uim-studio-worker`, `Arsalan2365/uim-studio-web`, and accessible Gemini conversations reveals **four distinct, disconnected generations** of code and workflows currently coexisting.

### 2.1 Repository & Branch Inventory `[VERIFIED FACT]`

| Repository | Visibility | Branch / Ref | Verified HEAD SHA | Role Today |
|---|---|---|---|---|
| `Arsalan2365/uim-studio-worker` | Public | `main` | `737bb6e9aa1aca7a54cb588553a84bce622c98dc` | Active GitHub Actions target dispatched by Vercel (`uim_vintage_matrix.yml`); contains `vintage_dossier/`, `uim_v2/`, `vintage_bridge.py`, `vintage_critic.py`, `Dockerfile.vintage`, and 38 workflows. |
| `Arsalan2365/uim-studio-worker` | Public | `feat/phase40-security-hardening` | `0c04dba2fed4252a63713fb09294b4e74e3ef545` (parent `0af5df95386937ab6c051dcc03eff0760949728a`) | Contains complete `uim_engine_v2/` (Phases 3.4–4.0 Prompts 1–8 + Phase 9 security hardening + `unified_pipeline.py` CLI). **NOT on `main`, NOT dispatched by Vercel.** |
| `Arsalan2365/uim-studio-worker` | Public | `feat/phase39-autonomous-documentary` | `657a9095f1bb2f8955dd7477595df7ad4f99fba2` | Legacy Phase 3.9 parallel branch (`plan_cli.py`, `render_chapter_worker.py`, `stitch_and_mix.py`). |
| `Arsalan2365/uim-studio-worker` | Public | `v2/dev` + 14 `feat/phase3*` branches | `734b172ad99cca5c5373f6a85a0b0e579848799b` et al. | Historical incremental branches from Phases 3.4 through 3.16. |
| `Arsalan2365/uim-studio-web` | Private | `main` | Live auto-deploy to `https://universeinminute-studio.vercel.app` | 5 files: `api/studio.js` (1,891 lines), `public/index.html`, `package.json`, `vercel.json` (`maxDuration: 60`), `README.md`. |

### 2.2 The Four Disconnected Generations `[EXISTING IMPLEMENTATION]`

| Generation | Location | Entry Workflow / Caller | Rendering Engine | Current Wiring Status |
|---|---|---|---|---|
| **Gen A (Drive `code/` Legacy)** | Drive `UniverseInMinute_Studio/code/` (`world_board_v14.py`, `motion_director.py`, `brain_agent.py`, `github_runner.py`, `elevated_cutout_block.py`, `niche_playbooks.json`) | `stage1_prepare.yml`, `stage1b_build_layout.yml` (10x), `stage2_render.yml` (20x) on `main` | HTML/CSS/Playwright/Chromium (`ghcr.io/arsalan2365/uim-runner:latest`) + `rembg` ONNX cutouts | Live on `main`, **no longer dispatched by Vercel `api/studio.js`**. Reads mutable Drive `code/` files directly on each worker. |
| **Gen B (`uim_v2/` 60-Min Matrix)** | `main:uim_v2/00_model_router.py` .. `18_thumbnails_and_seo_pack.py`, `duration_integrity.py` | `uim_v3_60min_matrix.yml` (20x) on `main` | Python Pillow/FFmpeg + `google-genai` | Exists on `main`, **not dispatched by Vercel**. |
| **Gen C (`vintage_dossier/` PRO)** | `main:vintage_dossier/` (React 18 + Remotion 4.0.250 + TypeScript + `d3-geo` + `@fontsource`) + `vintage_bridge.py` + `vintage_critic.py` | `uim_vintage_matrix.yml` (20x, `ghcr.io/arsalan2365/uim-vintage:latest`) on `main` | Headless Chromium via Remotion (`VintageDossierFull`), CPU-only, `-14 LUFS` SFX, Cloudflare Flux thumbs | **ACTIVE VERCEL PRODUCTION TARGET.** `api/studio.js` actions `dispatch`, `start_60min`, `resume_job`, and `status` all hardcode `uim_vintage_matrix.yml` on `ref: "main"`. |
| **Gen D (`uim_engine_v2/` Phase 4.0)** | `feat/phase40-security-hardening:uim_engine_v2/` (research intelligence, contamination filter, `documentary_brain.py`, `visual_brief_director.py`, `visual_brief_renderer.py`, `creative_memory.py`, `scene_planner.py`, `geo_map_engine.py`, `renderer_3d.py`, `transition_director.py`, `gemini_tts.py`, `parallel_chapter_producer.py`, `unified_pipeline.py`) | `phase39_autonomous_parallel.yml` (5x) on `feat/phase40-security-hardening` | Python Pillow/NumPy/FFmpeg CPU renderers + 8 universal editorial compositions + `validate_final_documentary` | **59/59 Phase 4.0 unit tests pass locally** (260/260 full suite at `0af5df9`). Two live GitHub Actions runs (`52839478468` Silk Road, `52839489733` Bioluminescence) dispatched at `2026-12-30T21:03Z`, still `queued` during active GitHub Actions runner delay incident. **Not wired to Vercel or `main`.** |

### 2.3 Google Drive Inventory `[VERIFIED FACT]`
Root folders owned by `shaikharsalan23658@gmail.com`:
- **`UniverseInMinute_Studio/`** (`1c6dnFFxGny5dPGUAAGo5m-kWgLLm4Eqe`):
  - `code/` (`1Ueb1lQkQ-8cavPhEToXUZZXPbLYvMmF9`) — Gen A Python scripts + `niche_playbooks.json` (120.2 KiB) + `_backups/`.
  - `code_v2/` (`1glq-GnHLIXGJPHIVvFDcU06-kKoKzHFu`) — Secondary v2 code staging.
  - `projects/` (`1xJXf5_3_E2oGUsRX44ySHoF0JCL3JiV7`) — Per-job project folders (`<job_id>/status.json`, assets, outputs).
  - `plan/` (`1tKUfE8OvYbJwmcTTz78dsrhIO0QI_4cx`) — `OWNER_MANDATE_LOCKED_v2.md`, `MASTER_PLAN_LIVE_STATUS_1125IST.md`, `CHAT_REFERENCE_AND_PLAN_INDEX.md`.
  - `vendor/` (`10EHNWf8jkROl_XLV_CtF0p5wFN6ETxXg`) — Static vendor pack (`countries-50m.json`, `d3.min.js`, `topojson-client.min.js`, `gsap.min.js`).
  - `assets/` (`1C07gFg1FZ4cTgCxKmd35xoGOb4PxKLfV`) — Shared CC0 BGM, SFX (`cc0_sfx_mg_109ogg.zip`), MIT `.cube` LUTs.
  - `e2e_tests/` (`1nWKs4B2l4R03m2xPfBGOanmlHAZK6S_8`) & `_backups/` (`1Q_PaO_m6MiYaBuKx5YWvN6_LXImJgT0U`).
  - Root ledger & memory files: `UniverseInMinute — Master Studio Ledger` (Sheets), `channel_taste_diary.json` (`uim_taste_diary_v1`, 6 entries), `channel_dna_ledger.json` (40 historical entries), `last_3_videos_dna.json`, `usage_ledger.json`, `pending_sheet_rows.json`, `PROGRESS2.md`, `ZERO_TEMPLATE_UPGRADE_PLAN.md`.
- **`UniverseInMinute Studio — MASTER SOURCE BACKUP/`** (`1KLCI66VRJsa15WVzMSRiY23k6BoXDKOh`) — Verified SHA-256 Git bundles for Phase 4.0 (`3424a7b`) and Phase 9 (`84c1876`). (`uim-studio-web` Git bundle still missing from this backup.)
- **`UniverseInMinute_Studio_Archive/`** (`1fn0mOttEIQKT7gPNMV5vVk6xjANoHIMm`) & **`Universeinminute secrets/`** (`18z9XmYQPDlGRtZGXP4c6HTeM2A9gMRGz`, restricted — not read or copied).
- **Source Chat Archive:** `Universe in minute gemini chat` (`1iJyiPGBkbF1ztsyGcPTX8SSLwYb43ADP`, 1.54 MB `text/plain`).

### 2.4 Vercel Frontend/API Inventory (`Arsalan2365/uim-studio-web`) `[VERIFIED FACT]`
- **Frontend (`public/index.html`):** Cinema Studio Obsidian theme (`#0B0D10` BG, `#14171C` cards, `#242933` borders, `#F5F7FA` text, `#5EB1FF` accent, `#2BD576` emerald), 5 bottom tabs (`Create`, `Trending`, `Live`, `Review`, `Library`), 2 top bar icons (`Planner` + `Profile / Settings`), hard-locked `Private` upload default + manual Public/Schedule toggle.
- **Backend (`api/studio.js`, 1,891 lines, Vercel serverless `maxDuration: 60s`):**
  - Supported `body.action` routes: `auth`, `test_ntfy`, `quota`, `history`, `trash_job`, `check_duplicate`, `generate_planner`, `trending`, `start_60min`, `resume_job`, `stop_job`, `taste_diary`, `dispatch`, `status`, `feedback`.
  - **Critical Wiring Fact:** `dispatch`, `start_60min`, `resume_job`, and `status` hardcode `uim_vintage_matrix.yml` on `ref: "main"`. None of them support script-approval / layout-approval pause-and-resume gates or `uim_engine_v2` yet.
  - **Configured Vercel Env Vars (names only, never values):** `GOOGLE_DRIVE_CREDENTIALS`, `GITHUB_TOKEN`, `GEMINI_API_KEY`, `YOUTUBE_API_KEY`, `GITHUB_REPO`, `GITHUB_WORKFLOW`, `APP_PIN`, `ALLOWED_ORIGIN` (plus legacy `KAGGLE_*` vars).

### 2.5 GitHub Actions Secrets Inventory (Names Only) `[VERIFIED FACT]`
Verified present in workflows on `Arsalan2365/uim-studio-worker` (values never accessed or logged):
`GEMINI_API_KEY`, `GEMINI_API_KEYS`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `YOUTUBE_API_KEY`, `YOUTUBE_COOKIES_B64`, `GOOGLE_DRIVE_CREDENTIALS`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `NTFY_TOPIC`, `GITHUB_TOKEN`.

---

## 3. Historical Decisions and Lessons

### 3.1 Owner Architectural & Creative Decisions `[VERIFIED FACT]`
1. **No Corkboard Template Trap (Dec 2026, `c_04a5d75fda76b57e`):** Corkboard-only 2D walls trigger viewer fatigue and YouTube "repetitious content" monetization risk after 10–15 videos. The channel's visual grammar must evolve into multi-plane 2.5D/3D spatial journeys + editorial compositions where every episode's spatial world, palette, typography, and transitions match the story.
2. **Real Archival Proofs Over AI Cutout Slop (`c_04a5d75fda76b57e`):** Owner explicitly rejected plastic AI cutouts as the default hero visual. Real archival photographs, primary documents, Natural Earth maps, and real numbers belong front and center; bespoke AI reconstructions are selective and must carry explicit reconstruction labeling.
3. **Strict Free Model Split (`workflows/video_editing`):** Do not waste rare high-reasoning visual-direction quota on routine scripting or SEO; keep task-specific model tiers configurable and quota-aware.
4. **Zero-Cost, Zero-Card, Zero-Deletion Discipline (`OWNER_MANDATE_LOCKED_v2.md`):** CPU-only GitHub Actions runners; replaced files move to `_backups/` instead of hard deletion; never claim completion without live rendered verification.
5. **Hard-Locked Private Upload Default (`topics/uim_ui_redesign`):** YouTube uploads default strictly to `Private` with an explicit manual UI toggle for `Public` or `Scheduled` release.

### 3.2 Historical Failures & Mandatory Architectural Preventions `[VERIFIED FACT]`

| Historical Incident | Exact Verified Failure Mode | Mandatory Architectural Prevention |
|---|---|---|
| **A. Duration Integrity** | 10-min request produced ~8.44-min narration marked `FAIL` yet workflow still exited `0` (success); 60-min run failed on model errors with empty script; misleading filename implied 60-min output on a short clip. | Hard `DurationGate` comparing `requested_sec`, `measured_tts_sec`, and `ffprobe_mp4_sec`. Any `FAIL` exits non-zero and writes `status: "FAILED_GATE"` to Drive `status.json`. Filenames never assert duration; duration is read exclusively from `ffprobe`. |
| **B. Visual QA Bypass (Phase 3.8.3)** | 372.534s render for 300s target, 77 freeze warnings, 0.1163s A/V drift, cross-chapter NASA asset leakage; CI still reported green. | Chapter-scoped asset fulfillment (`fulfill_plan_assets` + cross-chapter `seen_md5`/`used_urls` ledger), calibrated `freeze_analyzer.py`, single A/V drift ceiling (`< 0.25s`), hard `QAGate` blocking `COMPLETED` status, mandatory contact-sheet + sampled-frame visual inspection. |
| **C. Model & Quota Failures** | Gemini HTTP 429 (daily quota exhausted — confirmed live in Run `52551087786` on `2026-12-29T15:22Z` on `gemini-3.8-flash-tts`), 503, 404, timeouts; live GitHub Actions runner start delays (`2026-12-30T21:03Z` runs `52839478468`/`52839489733`). | `classify_429_error` distinguishing short RPM `rate_limit` (bounded retry with `Retry-After`) from `quota_exhausted` (immediate checkpoint pause `PAUSED_QUOTA`, zero wasted retries); key/model rotation via `GEMINI_API_KEYS` when configured; never accept empty script or substitute fixture audio. |
| **D. Disconnected Implementations** | `uim_engine_v2` (Phase 4.0) built and unit-tested on a feature branch while Vercel dispatched `uim_vintage_matrix.yml` on `main`. | Single authoritative pipeline entrypoint (`uim_studio` unified package), explicit caller graph (Section 18), and CI contract test asserting Vercel `api/studio.js` dispatches the exact active workflow and input schema. |
| **E. Visual Quality & Source Contamination** | Generic blue circles/yellow boxes, blobby SVG maps, `stratified_layers` catch-all fallback, homonym contamination ("Silk Road" darknet marketplace leaking into ancient trade route; "Chapter 16 provides..." meta-narration). | Document/section/claim topic-relevance filter (`detect_snippet_contamination` + homonym disambiguation), meta-narration regex + LLM critic rejection, `VisualBriefDirector` forbidding decorative fallback, `UNRESOLVED` hard error instead of silent substitution. |

---

## 4. Complete Desired System Architecture `[PROPOSED ARCHITECTURE]`

UniverseInMinute Studio consolidates the strongest proven components of **Gen C** (Remotion/Chromium React/SVG/Three.js/Canvas rendering + 20-runner matrix + Cloudflare Flux thumbnails + Vercel Obsidian UI) and **Gen D** (`uim_engine_v2` deep public research, contamination filtering, evidence graph, `VisualBriefDirector`, `CreativeMemoryStore`, `gemini_tts.py`, `validate_final_documentary`) into **one unified, single-source-of-truth production architecture**.

```
+-------------------------------------------------------------------------+
|                  VERCEL: universeinminute-studio (UI + API)             |
|  Obsidian Mobile/Desktop UI (Create / Trending / Live / Review / Lib)   |
|  api/studio.js: Auth, Duplicate Check, Drive State R/W, GH Dispatch     |
+--------------------------+--------------------------+-------------------+
                           |                          |
             Read/Write    |                          | workflow_dispatch
             Job State     v                          | (with immutable
             & Approvals   |                          |  snapshot_sha256)
+--------------------------+-------------------+      |
|        GOOGLE DRIVE (CANONICAL HOME)         |      |
|  UniverseInMinute_Studio/                    |      |
|   ├── source/          (canonical code)      |      |
|   ├── snapshots/       (immutable tar+sha)   |      |
|   ├── architecture/    (master blueprint)    |      |
|   ├── memory/          (creative memory,     |      |
|   │                     taste diary, ledger) |      |
|   ├── assets/          (CC0 BGM, SFX, maps)  |      |
|   └── projects/<job_id>/                     |      |
|        ├── job_manifest.json                 |      |
|        ├── status.json                       |      |
|        ├── research/   (evidence_graph.json) |      |
|        ├── script/     (script.json + gate)  |      |
|        ├── storyboard/ (visual_plan + gate)  |      |
|        ├── audio/      (chXX.wav + align)    |      |
|        ├── chapters/   (chXX.mp4 + ckpt)     |      |
|        ├── qa/         (reports + frames)    |      |
|        └── final/      (MP4, SRT, SEO, PNG)  |      |
+--------------------------^-------------------+      |
                           |                          v
                           |    +-----------------------------------------+
                           +--->|   GITHUB ACTIONS (EXECUTION ENGINE)     |
               Verified         |   Arsalan2365/uim-studio-worker         |
               Snapshot         |   Single Unified Workflow:              |
               Pull &           |    uim_production_pipeline.yml          |
               Checkpoint       |                                         |
               Sync             |   Stage 1: Snapshot Verify + Research + |
                                |            Script + Critic -> [Gate A]  |
                                |   Stage 2: Visual Plan + Geo + Assets + |
                                |            Storyboard -> [Gate B]       |
                                |   Stage 3: TTS + Forced Alignment +     |
                                |            Parallel Chapter Matrix      |
                                |            (adaptive 1..20 CPU runners) |
                                |   Stage 4: Assemble + Bookends + Audio  |
                                |            Mix + Subtitles + QA Gate +  |
                                |            Targeted Repair Wave         |
                                |   Stage 5: Thumbs + SEO + Shorts +      |
                                |            Drive Delivery + Memory Log  |
                                +-----------------------------------------+
```

### Key Consolidation Principle
Instead of maintaining 4 separate codebases (`Drive/code`, `uim_v2`, `vintage_dossier`, `uim_engine_v2`), the unified system establishes **one canonical Python + TypeScript/Remotion monorepo package**:
- **Python (`uim_studio/`):** Research, evidence graph, scriptwriting, creative direction, visual brief planning, asset acquisition & provenance, geospatial data preparation (`geo.json`), Gemini TTS & Whisper alignment, FFmpeg audio mixing & assembly, `validate_final_documentary` QA, self-healing orchestrator, packaging/SEO, and Drive snapshot/state sync.
- **TypeScript / React / Remotion (`uim_renderer/` — evolved from `vintage_dossier/00-setup/engine`):** Hybrid deterministic 24 FPS frame rendering engine inside headless Chromium supporting HTML/CSS/SVG, D3-Geo cartography, Canvas 2D, and selective Three.js (`@react-three/fiber` / `three`) scenes, plus Python Pillow/FFmpeg fast-path composition where native raster/procedural rendering is faster and cleaner.

---

## 5. Technology Selection and Responsibility Matrix `[PROPOSED ARCHITECTURE]`

Every technology is chosen strictly for CPU-only reliability, visual craft, and zero-cost compatibility — never for hype.

| Technology | Primary Responsibility | Why Chosen (CPU / Free-Tier Rationale) | Explicitly NOT Used For |
|---|---|---|---|
| **Python 3.11** | Orchestration, research connectors (Wikipedia, Wikimedia, Europe PMC, Wikisource, OpenAlex, NASA, LOC), evidence graph, LLM routing, TTS, Whisper alignment, asset/provenance validation, FFmpeg assembly, `validate_final_documentary`, Drive API sync, Creative Memory. | Mature ecosystem, deterministic CLI, already proven across `uim_engine_v2` and `vintage_bridge.py` on `ubuntu-latest`. | Complex kinetic typography layout, rich CSS/SVG editorial compositing, interactive web UI. |
| **Node.js 20 + TypeScript** | Strict-typed scene schema validation (`tsc --noEmit`), Remotion bundler/renderer orchestration, Vercel serverless API (`api/studio.js`). | Catches malformed scene specs before burning Chromium render minutes; native to Vercel and Remotion. | Heavy audio DSP, web scraping, or long-running (>60s) orchestration on Vercel. |
| **React 18 + Remotion 4.x + Chromium** | Hybrid primary renderer for editorial documentary scenes: kinetic typography, document/evidence cards, D3-Geo animated maps, SVG diagrams, multi-plane 2.5D parallax camera journeys, and data visualizations. | Frame-exact deterministic rendering (`useCurrentFrame()`), pre-baked in `ghcr.io/arsalan2365/uim-vintage:latest`, proven on 20 parallel CPU runners. | Heavy full-screen Gaussian blurs (`<feGaussianBlur>` banned — causes ~1.8 FPS CPU stall) or unoptimized WebGL particle storms. |
| **Three.js (Selective)** | Selective 3D camera travel, orthographic/globe projections, architectural/mechanical/astronomical spatial models, and 3D terrain relief where real depth genuinely improves comprehension. | Adds unmistakable documentary craft when bounded to clean low-poly/stylized geometry via SwiftShader/headless Chromium CPU fallback or pre-baked 3D passes. | Compulsory renderer for every shot; fake 3D border extrusions on flat cards. |
| **HTML / CSS / SVG / Canvas 2D** | Typography hierarchy, editorial grids, animated vector routes, timelines, institutional/causal diagrams, archival paper/halftone compositing, procedural textures. | Razor-sharp at 1080p, fast on CPU (~12–20 FPS in Chromium without heavy blur filters), zero AI artifacts. | Unstyled PowerPoint bullet slides or decorative filler shapes. |
| **FFmpeg + Rubberband + pyloudnorm** | Video encoding (`libx264`, `yuv420p`, 24 FPS, `crf=21–23`, `+faststart`), lossless chapter concatenation (`-c:v copy`), sidechain audio ducking, EBU R128 loudness normalization (`-14 LUFS`, true peak `<= -1.0 dBTP`), soft `mov_text` subtitle muxing, `blackdetect`, `silencedetect`, `ffprobe`. | Industry-standard, deterministic, zero-cost, fast on 4-vCPU GitHub runners. | Slow single-CPU 3D LUT full-reencode passes during final stitch (`APPLY_SLOW_LUT=0`). |
| **Gemini API (Free Tier, Quota-Aware)** | Task-specific LLM routing: Research synthesis & scripting, Visual Direction, Vision-based Photo/Frame QA (`gemma-4-*`), SEO/chapters, and Charon TTS (`gemini-3.8-flash-tts` / configurable). | High-quality structured JSON output and natural documentary TTS at ₹0 within free quotas. | Unbounded retries on HTTP 429; running inside parallel chapter render workers (render workers must make **zero** Gemini calls). |
| **Cloudflare Workers AI (`flux-1-schnell`)** | Optional thumbnail base imagery & selective labeled AI historical reconstructions (10,000 Neurons/day free tier). | High-speed free-tier image synthesis when archival photography cannot exist (e.g., prehistoric/deep-space reconstructions). | Replacing real archival photographs when legitimate Wikimedia/NASA/LOC evidence exists. |

---

## 6. Drive / GitHub / Vercel Integration Architecture `[PROPOSED ARCHITECTURE]`

### 6.1 Google Drive as Canonical Source of Truth
Google Drive (`UniverseInMinute_Studio/`) is the canonical home of active source code, configuration, creative memory, and all job data:
- `UniverseInMinute_Studio/source/` — Active editable source tree (synced with GitHub `main` via explicit release/snapshot step).
- `UniverseInMinute_Studio/snapshots/<release_id>/` — **Immutable** `uim_studio_snapshot_<release_id>.tar.gz` + `snapshot_manifest.json` (containing `release_id`, `git_commit_sha`, `tar_sha256`, `file_hashes`, `created_utc`).
- `UniverseInMinute_Studio/architecture/` — Contains this authoritative blueprint (`UNIVERSEINMINUTE_MASTER_SYSTEM_BLUEPRINT.md`).
- `UniverseInMinute_Studio/memory/` — `creative_memory.json`, `channel_taste_diary.json`, `channel_dna_ledger.json`, `usage_ledger.json`, `topic_index.json` (Short vs Long duplicate index).
- `UniverseInMinute_Studio/projects/<job_id>/` — Isolated per-job state directory (`job_manifest.json`, `status.json`, `research/`, `script/`, `storyboard/`, `audio/`, `chapters/`, `qa/`, `final/`).

### 6.2 Immutable Snapshot Protocol (Solving Mutable Drive Reads)
**Rule:** Parallel GitHub Actions render workers MUST NEVER read mutable files directly from `UniverseInMinute_Studio/source/` or `code/` during execution.
1. **Stage 1 (`prepare_snapshot`):** Reads the canonical source version (either pinned `git_commit_sha` from `Arsalan2365/uim-studio-worker` or the latest verified Drive snapshot in `snapshots/<release_id>/`), computes `tar_sha256`, verifies it against `snapshot_manifest.json`, and writes `source_snapshot_id` + `source_tar_sha256` into `projects/<job_id>/job_manifest.json`.
2. **Artifact Distribution:** Stage 1 uploads the verified snapshot bundle + `job_manifest.json` as a GitHub Actions workflow artifact (`uim-job-<job_id>-bundle`).
3. **Worker Verification:** Every parallel chapter worker downloads that single immutable artifact, verifies `sha256sum` against `job_manifest.json`, and refuses to execute if the checksum mismatches.
4. **Drive Write Ownership:** Only **single-writer orchestrator jobs** (Stage 1 Plan, Stage 2 Storyboard, Stage 4 Assemble/QA, Stage 5 Deliver) mutate `status.json` or `memory/` in Drive. Parallel chapter workers write ONLY to their own isolated `chapters/<chapter_id>/` checkpoint path (and GitHub Actions artifacts), eliminating race conditions.

### 6.3 GitHub Actions Execution & Concurrency Policy
- **Repository:** `Arsalan2365/uim-studio-worker`
- **Container Image:** Pre-baked `ghcr.io/arsalan2365/uim-vintage:latest` (Node 20 + Python 3.11 + FFmpeg + Remotion 4.x + Chromium + `d3-geo` + `@fontsource` + Pillow/NumPy/SciPy; zero secrets baked in).
- **Adaptive Parallelism (Up to 20 Concurrent Runners):**
  - GitHub Actions public repositories allow up to **20 concurrent jobs** per workflow (`max-parallel: 20`). Do **NOT** arbitrarily cap concurrency at 5.
  - Concurrency scales dynamically with documentary duration:
    - `30s–3 min` (1–4 chapters) → `1–4` parallel runners.
    - `5–15 min` (4–10 chapters) → `4–10` parallel runners.
    - `20–60 min` (12–20 chapters, ~2–3 min per chapter) → **up to 20 parallel runners** (`max-parallel: 20`, `fail-fast: false`).
  - Within each 4-vCPU / 16 GB RAM `ubuntu-latest` runner, `detect_optimal_workers` and Remotion `--concurrency=$(nproc)` cap memory safely (`--shm-size=2g`) to prevent Chromium OOM kills.

### 6.4 Vercel Orchestration (`Arsalan2365/uim-studio-web`)
- **Constraint:** Vercel Hobby serverless functions (`api/studio.js`) have a hard **60-second** execution limit (`vercel.json: maxDuration: 60`). Vercel NEVER runs research, TTS, rendering, or FFmpeg.
- **Responsibilities:**
  1. PIN/auth gate & CORS (`ALLOWED_ORIGIN`).
  2. Short vs Long duplicate check against Drive `memory/topic_index.json`.
  3. Creating `projects/<job_id>/job_manifest.json` + initial `status.json` (`QUEUED_STAGE1`) in Drive.
  4. Dispatching `uim_production_pipeline.yml` via GitHub `workflow_dispatch` with `{ job_id, stage, topic, category, duration_sec, aspect, auto_approve_script, auto_approve_layout, snapshot_ref }`.
  5. Polling real progress from Drive `projects/<job_id>/status.json` + GitHub Actions Run API (no fake progress bars).
  6. Handling user approvals (`approve_script`, `revise_script`, `approve_layout`, `revise_layout`) by writing signed approval receipts to Drive and dispatching the next stage (`stage=storyboard` or `stage=render`).
  7. Presenting final MP4, Shorts, A/B thumbnails, SEO pack, chapter-wise Camera Plan & Probe Sheets, QA scorecards, and manual Private/Public/Schedule YouTube upload trigger.

---

## 7. Detailed Component and Director Responsibilities `[PROPOSED ARCHITECTURE]`

The 13 director responsibilities are consolidated into **6 clean, cohesive code packages** (no microservice sprawl) while preserving strict separation of concerns and typed handoffs.

| Consolidated Package | Director Responsibilities Covered | Existing Reusable Base | Key Inputs → Outputs |
|---|---|---|---|
| **`uim_studio/research/`** | **1. Research & Evidence Director** | `uim_engine_v2/autonomous/research_intelligence.py` + `acquisition/evidence_guard.py` | `topic, category, duration_sec` → `evidence_graph.json` (verified claims, multi-host corroboration, source URLs, contamination audit, homonym disambiguation, archival media candidates with licenses). |
| **`uim_studio/narrative/`** | **2. Script & Narrative Director** | `uim_engine_v2/autonomous/documentary_brain.py` | `evidence_graph.json, duration_sec` → `script_package.json` (adaptive chapter outline, hook, non-encyclopedic narration, claim-to-sentence citations, fact/narrative critique report, zero meta-narration). |
| **`uim_studio/direction/`** | **3. Creative Director**<br>**4. Visual Intelligence & Scene Planning Director**<br>**8. Typography & Text Design Director** | `uim_engine_v2/visual_intelligence/visual_brief_director.py` + `planning/scene_planner.py` + `cinematic/style_director.py` + `editing/kinetic_typography.py` | `script_package.json, evidence_graph.json, creative_memory.json` → `visual_plan.json` (episode visual DNA, per-beat visual briefs, renderer selection, typography hierarchy & font pairing separate from subtitles, anti-repetition constraints). |
| **`uim_studio/assets/`** | **5. Asset & Archive Director**<br>**6. Geographic & Map Director** | `uim_engine_v2/acquisition/asset_fulfillment.py` + `cinematic/geo_map_engine.py` + `vintage_dossier/00-setup/tools/make_geo.py` | `visual_plan.json` → `asset_manifest.json` (chapter-scoped verified archival plates with SHA-256 + license + Gemma Vision relevance pass; selective labeled AI reconstructions) + `geo/<chapter_id>.geo.json` (real Natural Earth 1:50m TopoJSON, verified coordinates, routes, borders, camera waypoints). |
| **`uim_studio/production/`** | **7. Cinematography & Animation Director**<br>**9. Audio & Sound Design Director**<br>**10. Editor & Timeline Orchestrator** | `uim_renderer/` (Remotion + React + SVG + Canvas + selective Three.js) + `uim_engine_v2/editing/gemini_tts.py` + `audio/audio_pipeline.py` + `orchestration/parallel_chapter_producer.py` + `cinematic/transition_director.py` | `visual_plan.json, asset_manifest.json, geo.json` → per-chapter Charon WAV + Whisper word timestamps → parallel 1080p24 chapter MP4s → assembled final MP4 with opening/closing bookends, procedural/CC0 ambient score + ducking (`-14 LUFS`), and synced SRT + `mov_text` subtitles. |
| **`uim_studio/qa_and_delivery/`** | **11. Independent Visual QA Director**<br>**12. Production & Packaging Director**<br>**13. Autonomous Learning & Creative Memory** | `uim_engine_v2/qa/freeze_analyzer.py`, `visual_critic_repair.py`, `multimodal_review.py`, `parallel_chapter_producer.py:validate_final_documentary`, `visual_intelligence/creative_memory.py`, `uim_v2/18_thumbnails_and_seo_pack.py` | `final.mp4, executable_plan.json, tts_receipts.json` → `qa_report.json` (hard pass/fail + targeted repair instructions), `publish_pack.json` (A/B thumbnails, titles, description, chapters, SEO, Shorts timestamps), updated `creative_memory.json` + `channel_taste_diary.json`. |

### Mandatory Responsibility Guardrails
- **Typography Director vs. Subtitles:** The Typography Director governs on-screen editorial type (opening titles, chapter headings, kinetic callouts, archival document stamps, data labels, font pairing, kerning, safe-zone hierarchy inside `<Cam3D>` / `<ThemeGrade>` / `<FilmLayer>`). Subtitle generation is strictly handled by the Editor/Timeline Orchestrator from Whisper word-level alignment of the actual TTS WAV (`final.srt` + `mov_text` track) and must never collide with the bottom 18% typography safe zone.
- **Creative Director Pixel Accountability:** Every Creative Director decision (`palette_tokens`, `typography_pair`, `world_topology`, `camera_grammar`, `composition_motif`, `transition_style`) is serialized as typed fields in `visual_plan.json`, consumed directly by `uim_renderer/` / Python renderers, and audited by QA against rendered keyframes. Unused creative fields are treated as integration defects.

---

## 8. Data Contracts and Interface Definitions `[PROPOSED ARCHITECTURE]`

All inter-stage artifacts are versioned JSON files validated with strict schema checks before stage handoff. Zero secrets may appear in any schema.

### 8.1 `job_manifest.json` (`schema: "uim.job_manifest.v1"`)
```json
{
  "schema": "uim.job_manifest.v1",
  "job_id": "uim_20261231_silk_road_a1b2",
  "created_utc": "2026-12-31T00:00:00Z",
  "source_snapshot": {
    "release_id": "rel_20261231_01",
    "git_commit_sha": "<40-hex-sha>",
    "tar_sha256": "<64-hex-sha>"
  },
  "request": {
    "topic": "The Silk Road: How Ancient Trade Connected Continents",
    "category": "history",
    "target_duration_sec": 3600,
    "aspect": "16:9",
    "fps": 24,
    "resolution": "1920x1080",
    "custom_script_override": null
  },
  "approvals": {
    "require_script_approval": true,
    "require_layout_approval": true,
    "script_approved_at": null,
    "script_sha256": null,
    "layout_approved_at": null,
    "layout_sha256": null
  },
  "state": "QUEUED_STAGE1"
}
```
Allowed `state` enum: `QUEUED_STAGE1`, `RUNNING_RESEARCH_SCRIPT`, `AWAITING_SCRIPT_APPROVAL`, `RUNNING_VISUAL_LAYOUT`, `AWAITING_LAYOUT_APPROVAL`, `RUNNING_TTS_AND_RENDER`, `RUNNING_ASSEMBLE_QA`, `RUNNING_REPAIR_WAVE`, `PAUSED_QUOTA`, `FAILED_GATE`, `FAILED_UNRESOLVED`, `CANCELLED`, `COMPLETED`.

### 8.2 `evidence_graph.json` (`schema: "uim.evidence_graph.v1"`)
```json
{
  "schema": "uim.evidence_graph.v1",
  "topic": "...",
  "disambiguated_entity": { "canonical_name": "...", "excluded_homonyms": ["darknet marketplace"] },
  "sources": [
    { "source_id": "src_01", "host": "en.wikipedia.org", "url": "...", "license": "CC BY-SA 4.0", "retrieved_utc": "...", "sha256": "..." }
  ],
  "claims": [
    { "claim_id": "clm_001", "text": "...", "source_ids": ["src_01", "src_04"], "corroboration_hosts": 2, "relevance_score": 0.94, "date_range": "130 BCE–1453 CE" }
  ],
  "archival_media_candidates": [
    { "media_id": "med_001", "url": "...", "source": "wikimedia", "license": "Public Domain", "attribution": "...", "width": 1600, "height": 1066, "sha256": "..." }
  ],
  "contamination_audit": { "rejected_documents": 2, "rejected_claims": 32, "reasons": {} }
}
```

### 8.3 `script_package.json` (`schema: "uim.script_package.v1"`)
```json
{
  "schema": "uim.script_package.v1",
  "job_id": "...",
  "target_duration_sec": 3600,
  "estimated_wpm": 148.0,
  "estimated_duration_sec": 3580.0,
  "narrative_arc": "chronological_causal_investigation",
  "chapters": [
    {
      "chapter_id": "c01",
      "chapter_index": 0,
      "title": "...",
      "target_duration_sec": 180.0,
      "mood": "discovery",
      "narration": "...",
      "beats": [
        { "beat_id": "c01_b01", "text": "...", "claim_ids": ["clm_001"], "entities": ["Chang'an", "Zhang Qian"], "locations": ["Xi'an, China"], "dates": ["138 BCE"], "visual_intent": "geographic_journey" }
      ]
    }
  ],
  "critic_report": { "passed": true, "meta_narration_hits": 0, "unsupported_claims": 0, "opening_hook_score": 8.6 }
}
```

### 8.4 `visual_plan.json` (`schema: "uim.visual_plan.v1"`)
```json
{
  "schema": "uim.visual_plan.v1",
  "job_id": "...",
  "creative_dna": {
    "dna_id": "...",
    "world_topology": "horizontal_expedition_parallax",
    "palette": { "bg": "#111418", "surface": "#1B2129", "ink": "#F4F0E6", "accent": "#D49B4B" },
    "typography": { "display_font": "Libre Baskerville", "mono_font": "Courier Prime", "body_font": "Inter" },
    "camera_grammar": "adaptive_station_and_macro_reveal",
    "banned_from_memory": ["velvetNoir", "brassGauge"]
  },
  "chapters": [
    {
      "chapter_id": "c01",
      "shots": [
        {
          "shot_id": "c01_s01",
          "beat_id": "c01_b01",
          "narration_excerpt": "...",
          "renderer": "remotion_geo_map",
          "composition_motif": "geographic_movement_vector",
          "evidence_class": "verified_cartography",
          "asset_refs": ["med_001"],
          "geo_spec": { "projection": "geoNaturalEarth1", "waypoints": [[108.94, 34.34], [66.96, 39.65]] },
          "typography_overlays": [{ "kind": "chapter_heading", "text": "138 BCE — CHANG'AN", "zone": "upper_third" }],
          "camera_motion": { "style": "track_route", "zoom_start": 1.0, "zoom_end": 1.18 },
          "transition_in": "ink_wipe",
          "resolution_status": "RESOLVED"
        }
      ]
    }
  ]
}
```
Allowed `renderer` enum: `remotion_editorial`, `remotion_geo_map`, `remotion_data_viz`, `remotion_threejs_3d`, `python_editorial_brief`, `python_bookend`. If any shot cannot fulfill required evidence/geography/assets, `resolution_status` MUST be set to `"UNRESOLVED"` with an explicit `unresolved_reason` — blocking silent fallback.

### 8.5 `chapter_checkpoint.json` & `qa_report.json`
- **`chapter_checkpoint.json` (`schema: "uim.chapter_checkpoint.v1"`):** `chapter_id`, `chapter_index`, `status` (`PASS`/`FAIL`), `source_tar_sha256`, `audio_wav_sha256`, `audio_duration_sec`, `mp4_path`, `mp4_sha256`, `srt_path`, `contact_sheet_path`, `frames_written`, `black_frames`, `av_drift_sec`, `render_time_sec`, `peak_rss_mb`, `repair_attempt`.
- **`qa_report.json` (`schema: "uim.qa_report.v1"`):** `status` (`PASS`/`FAIL`), `duration_check` (`requested_sec`, `narration_sec`, `mp4_sec`, `drift_pct`, `passed`), `technical_checks` (resolution, 24fps, h264, aac 48kHz, `av_drift_sec < 0.25`, `black_frame_segments == 0`, `frozen_segments == 0`, `unintended_silence_segments == 0`, `lufs_target`, `true_peak_dbtp <= -1.0`), `subtitle_coverage_pct`, `visual_critic_checks` (sampled frame inspection via Gemma Vision + heuristic anti-repetition + asset leakage check), `failed_chapters` (list of chapter IDs + shot IDs to target in repair wave).

---

## 9. Complete Production Lifecycle `[PROPOSED ARCHITECTURE]`

| Stage | Execution Environment | Trigger & Dependencies | Gate / Approval | Outputs Persisted to Drive |
|---|---|---|---|---|
| **0. Intake & Dedupe** | Vercel `api/studio.js` | User submits topic + duration (+ aspect/custom script) | Short vs Long duplicate check (`topic_index.json`) | `projects/<job_id>/job_manifest.json`, `status.json = QUEUED_STAGE1` |
| **1. Research & Script** | GitHub Actions (`stage=research_script`) | Snapshot verified; `GEMINI_API_KEY` injected | Automated Fact & Narrative Critic (0 meta-narration, corroborated claims, duration WPM calibration) → **Optional User Gate A (`AWAITING_SCRIPT_APPROVAL`)** | `research/evidence_graph.json`, `script/script_package.json`, `script/critic_report.json` |
| **2. Visual Direction, Assets & Storyboard** | GitHub Actions (`stage=visual_layout`) | `script_approved_at` set (or `auto_approve_script=true`) | Zero `UNRESOLVED` shots; Gemma Vision photo relevance gate; chapter-scoped asset isolation; Creative Memory anti-repetition check → **Optional User Gate B (`AWAITING_LAYOUT_APPROVAL`)** | `storyboard/visual_plan.json`, `storyboard/asset_manifest.json`, `storyboard/geo/*.geo.json`, `storyboard/probe_sheets/` |
| **3. TTS, Alignment & Parallel Chapter Render** | GitHub Actions (`stage=render`): 1 Centralized TTS/Align job → **1..20 parallel CPU chapter workers** (zero Gemini calls in workers) | `layout_approved_at` set (or `auto_approve_layout=true`) | TTS strict validation (no fixture audio, quota pause -> `PAUSED_QUOTA`); Whisper word-level alignment; per-chapter `chapter_checkpoint.json` SHA-256 verification; auto-rescue split if a chapter times out | `audio/chXX.wav`, `audio/tts_receipts.json`, `chapters/chXX/chXX.mp4`, `chXX.srt`, `chXX_contact_sheet.png`, `chXX_checkpoint.json` |
| **4. Assembly, Mix & Hard QA Gate** | GitHub Actions (`stage=assemble_qa`) | All `N/N` chapter checkpoints `PASS` | Opening + closing bookends, lossless video concat, ambient score + ducking (`-14 LUFS`, `<= -1.0 dBTP`), merged SRT + `mov_text`, `validate_final_documentary` + Gemma Vision frame inspection. **If `FAIL` → Stage 4B Targeted Repair Wave (max 2 waves, only failed chapters/shots). If still `FAIL` → `FAILED_GATE` (exit non-zero).** | `final/<job_id>_final.mp4`, `final/<job_id>_final.srt`, `qa/qa_report.json`, `qa/qa_frames/*.png`, `qa/contact_sheets/` |
| **5. Packaging, Memory & Delivery** | GitHub Actions (`stage=package_deliver`) | `qa_report.json: status == "PASS"` | Verified MP4 SHA-256; A/B thumbnails (Cloudflare Flux); titles/description/chapters/SEO/Shorts timestamps; update `creative_memory.json`, `channel_taste_diary.json`, `topic_index.json`; ntfy alert; **YouTube upload remains manual/Private-locked in Vercel UI** | `final/publish_pack.json`, `final/thumb_a.png`, `final/thumb_b.png`, `final/shorts_clips.json`, `status.json = COMPLETED` |

---

## 10. Visual Storytelling and Rendering Architecture `[PROPOSED ARCHITECTURE]`

### 10.1 Beat-Driven Renderer Selection (Hybrid, Never Compulsory 3D)
Each narration beat is classified by semantic intent (`visual_brief_director.py`), and the Visual Intelligence Director selects the exact renderer and visual treatment:
- **Primary Evidence & Historical Records (`remotion_editorial` / `python_editorial_brief`):** Real archival photos, manuscripts, treaties, and newspapers presented with smart focal cropping, subtle halftone/paper texture, theme-matched color grade, and animated highlight/redline annotations. Never raw ungraded photos.
- **Geospatial & Territorial Storytelling (`remotion_geo_map`):** Real Natural Earth 1:50m TopoJSON (`d3-geo` projections: `geoNaturalEarth1`, `geoOrthographic`, `geoConicConformal`), real coastlines, verified lat/lon coordinates, animated trade/troop/maritime routes, shifting territorial polygons, and continuous camera travel. Artificial pixel maps and guessed pins are strictly forbidden.
- **Quantitative, Economic & Causal Mechanisms (`remotion_data_viz` / `python_editorial_brief`):** Animated ledgers, comparative scale diagrams, institutional power graphs, chronological timelines, and causal flow networks driven by real numbers from `evidence_graph.json` (zero placeholder chart labels like "Series A / 100").
- **Selective Cinematic 3D & Spatial Worlds (`remotion_threejs_3d`):** Used **only** where genuine 3D spatial understanding elevates the beat (orbital mechanics, architectural cutaways, terrain elevation flyovers, mechanical assemblies). Bounded poly-count and deterministic frame stepping for CPU-only Chromium.
- **Bespoke Reconstructions (Selective):** When historical/scientific subjects have no surviving photographs (e.g., ancient cities, deep-sea bioluminescent ecology), Cloudflare Flux reconstructions may be generated and MUST carry a subtle, legible `VISUAL RECONSTRUCTION` archival tag.

### 10.2 Anti-Template & Non-Repetition Enforcement
- **Station-to-Station Camera Grammar:** Available as a signature channel capability (2.5D multi-plane parallax at `0.25x / 0.6x / 1.0x / 1.4x`), but dynamically varied across camera grammars (horizontal expedition, vertical descent/ascent, scale zoom, editorial cut-in, cartographic flyover) so no two consecutive episodes share a fixed template.
- **Hard Bans Enforced by Lint + QA Gate:**
  - Zero `<feGaussianBlur>` SVG filters (CPU stall protection).
  - Zero consecutive identical composition motifs or 3× repeated transitions without explicit narrative continuity tagging.
  - Zero blue-circle/yellow-box placeholder graphics, zero stock-photo slideshows, zero floating neon UI outside `<ThemeGrade>`/`<FilmLayer>`.
  - Any unfulfilled asset/map requirement emits `UNRESOLVED` and halts before rendering fake visuals.

---

## 11. Autonomous Learning and Creative Memory Architecture `[PROPOSED ARCHITECTURE]`

Consolidates existing `CreativeMemoryStore` (`uim_engine_v2`), `channel_taste_diary.json`, `channel_dna_ledger.json`, and `last_3_videos_dna.json` into **one unified Drive-backed memory layer** (`UniverseInMinute_Studio/memory/`):
1. **Cross-Episode Diversity Memory (`creative_memory.json`):** Tracks 9 dimensions per completed episode (`palette_family`, `world_topology`, `camera_grammar`, `typography_pair`, `opener_style`, `map_projection`, `transition_pack`, `primary_motifs`, `music_mood`). Automatically injects negative constraints banning the last 3 episodes' palettes/openers/topologies and enforcing a 20-episode World Uniqueness Gate.
2. **Quality & Taste Diary (`channel_taste_diary.json`):** Records real QA scores, Gemma Vision frame critiques, `what_worked`, `weak_points`, and `avoid_next` after every completed render — plus optional owner feedback from Vercel `action: "feedback"`.
3. **Competitor & Retention Learning (`daily_learn.yml`, currently paused per owner request):** When resumed by owner, analyzes English documentary outliers and updates compact `niche_playbooks.json` (<195 KiB cap, faceless-only policy) and the Vercel simple-language Daily Learning Digest card.
4. **Strict Grounding Rule:** Creative Memory influences *style diversity and pacing only* — it NEVER invents factual claims or overrides `evidence_graph.json`.

---

## 12. Free-Tier and Resource Strategy `[PROPOSED ARCHITECTURE]`

### 12.1 Zero-Cost Resource Envelope `[UNVERIFIED ASSUMPTION — SUBJECT TO PROVIDER QUOTA CHANGES]`
- **Compute:** GitHub Actions public repo `ubuntu-latest` (4 vCPU, 16 GB RAM, 14 GB SSD, up to 20 concurrent jobs, 6h job limit). Container `ghcr.io/arsalan2365/uim-vintage:latest` pre-bakes Chromium + Remotion + Python deps so worker startup stays under ~45s.
- **Storage:** Google Drive (15 GB free account — requires automatic temp cleanup and 30-day Trash retention for old video folders only, never touching `source/`, `snapshots/`, or `_backups/`).
- **Web Hosting:** Vercel Hobby (`maxDuration: 60s`).
- **AI / Media APIs (Configurable in `config/model_routing.json`, Never Hardcoded Permanently):**
  - **Visual Direction:** Primary high-reasoning Gemini tier (`gemini-helium` / `gemini-4-hydrogen` where available on free quota; configurable).
  - **Research Synthesis & Scripting:** Gemini Flash tier (`gemini-3.8-flash` → `gemini-3.6-flash` → `gemini-3-flash`).
  - **Vision QA & Photo Relevance:** Gemma 4 Vision tier (`gemma-4-31b-it` / `gemma-4-26b-a4b-it`).
  - **Narration TTS:** `gemini-3.8-flash-tts` (Charon voice), with optional configurable fallback (`gemini-3.8-flash-lite-tts`) ONLY when explicitly opted in.
  - **Thumbnails / Selective Reconstructions:** Cloudflare Workers AI `flux-1-schnell` (10,000 Neurons/day free tier).
  - **Public Research & Archives:** Wikipedia, Wikimedia Commons, Europe PMC, Wikisource, OpenAlex, NASA, Library of Congress, Natural Earth (all free, polite per-host rate limiting + disk cache).

### 12.2 Quota & Error Discipline
- **HTTP 429 Classification (`classify_429_error`):** Distinguishes short RPM `rate_limit` (exponential backoff honoring `Retry-After`, max 3 retries) from daily `quota_exhausted` (immediate stop after 1 attempt, checkpoint saved, job enters `PAUSED_QUOTA` with exact resume chapter).
- **HTTP 503 / 504 / Timeouts:** Bounded retries (max 3) with jittered backoff, then structured failure.
- **HTTP 404 (Retired/Invalid Model):** Zero retries; fail fast with exact model ID and actionable error.
- **Zero-API Render Workers:** Parallel chapter render jobs never receive `GEMINI_API_KEY` and make zero LLM/TTS calls.
- **Quota Ledger Synchronization:** `usage_ledger.json` tracks Flash, Vision, TTS, and Cloudflare Neurons separately and is the single source read by Vercel's `Live` quota meter.

---

## 13. Reliability and Failure-Handling Architecture `[PROPOSED ARCHITECTURE]`

1. **Idempotent Checkpoints & Resumability:** Every stage and every chapter writes a SHA-256 verified checkpoint (`tts_checkpoint.json`, `chXX_checkpoint.json`). Re-running with `resume=true` skips verified completed chapters (0 wasted API or CPU minutes).
2. **Stage 2 Auto-Rescue Splitting:** Normal chapters target ~2–3 minutes (~2,880–4,320 frames). If a chapter worker times out or OOMs in Chromium, the orchestrator automatically splits that chapter into 2–3 sub-chunks (~45–60s each) in a bounded rescue wave (max 1 rescue wave per chapter).
3. **Explicit Failure States (Zero Silent Success):**
   - Missing/empty script → `FAILED_GATE` (exit code 2).
   - Missing/failed TTS or quota exhaustion → `PAUSED_QUOTA` or `FAILED_GATE` (never substitute fixture audio or silence).
   - Unresolved required visual/map → `FAILED_UNRESOLVED` (exit code 2).
   - QA failure after max repair waves → `FAILED_GATE` (exit code 2).
4. **External Outage Resilience:** Live GitHub Actions runner delays (as observed `2026-12-30T21:03Z–21:46Z`) are surfaced honestly in Vercel `Live` tab as `QUEUED (GitHub Runner Delay)` with direct link to the run URL — never faked as "rendering".
5. **Cancellation & Cleanup:** Vercel `stop_job` cancels the active GitHub Actions run AND writes a `CANCELLED` tombstone to Drive `status.json` so subsequent stages halt immediately.

---

## 14. QA and Self-Healing Design `[PROPOSED ARCHITECTURE]`

QA runs in **Stage 4** as an independent gate (`validate_final_documentary` + `VisualCriticRepairEngine` + `Gemma Vision` frame audit). **A `FAIL` on any hard check blocks `COMPLETED` status and exits non-zero.**

| QA Dimension | Measurement Method | Hard Pass Threshold | Action on Failure |
|---|---|---|---|
| **Video Stream Spec** | `ffprobe` | `1920×1080` (or `1080×1920`), `24.0 ± 0.1 fps`, `h264`, `yuv420p` | Targeted chapter re-encode / fail gate |
| **Audio Stream Spec** | `ffprobe` + EBU R128 (`loudnorm` / `volumedetect`) | `aac`, `48000 Hz`, stereo, integrated loudness `-14.0 ± 1.5 LUFS`, true peak `<= -1.0 dBTP` | Re-run audio mix normalization pass |
| **Duration Integrity** | Compare `requested_sec` vs `measured_tts_sec` vs `ffprobe_mp4_sec` | `|mp4 - narration| < 7.0s` (accounting for 6s bookends); `|narration - requested| <= 10%` (or explicit `supported_duration` disclosure for narrow topics) | Block completion; flag script/TTS duration drift |
| **A/V Synchronization** | `ffprobe` video vs audio stream duration | `|video_dur - audio_dur| < 0.25s` | Re-mux affected chapter / fail gate |
| **Black Frames** | FFmpeg `blackdetect=d=0.3:pix_th=0.10` | `0` black segments `> 0.3s` | Trigger targeted chapter repair wave |
| **Frozen Frames** | `freeze_analyzer.py` (calibrated perceptual frame delta) | `0` true freeze segments `>= 2.0s` (excluding intentional bookend holds) | Trigger targeted shot animation repair |
| **Unintended Silence** | FFmpeg `silencedetect=n=-45dB:d=2.5` | `0` silence segments `> 2.5s` | Inspect TTS chapter WAV; re-synthesize chapter |
| **Subtitle Coverage & Sync** | Parse merged `final.srt` + check embedded `mov_text` track | `subtitle_coverage_pct >= 90%`, `mov_text` track present, timestamps monotonic | Re-run Whisper alignment & SRT mux |
| **Visual & Semantic Craft** | Extract 12+ sampled 1080p PNG frames + per-chapter contact sheets → Gemma Vision audit + heuristic audit | Zero clipped/overlapping text, zero placeholder labels, zero off-topic/leaked assets, zero unjustified consecutive motif repetition, real geography on geo beats | Targeted repair of ONLY failed `shot_id`s (max 2 repair waves); if unresolved → `FAILED_GATE` |

---

## 15. Security and Versioning Design `[PROPOSED ARCHITECTURE]`

1. **Zero Secrets in Code, Logs, Manifests, or Drive Project Folders:** All credentials stay strictly in GitHub Actions Secrets (`GEMINI_API_KEY`, `GEMINI_API_KEYS`, `GOOGLE_DRIVE_CREDENTIALS`, `CLOUDFLARE_*`, `YOUTUBE_API_KEY`, `NTFY_TOPIC`) and Vercel Sensitive Env Vars. Never echo, print, or serialize secrets.
2. **Least-Privilege Secret Boundaries:**
   - GitHub Actions workflow `permissions: contents: read`.
   - `GEMINI_API_KEY` injected ONLY in Stage 1 (Research/Script), Stage 2 (Visual Direction/Vision QA), Stage 3a (Centralized TTS), Stage 4 (Vision QA), and Stage 5 (SEO). **Never** injected into parallel chapter render workers.
   - `CLOUDFLARE_*` injected ONLY in Stage 2 (selective reconstructions) and Stage 5 (thumbnails).
3. **Immutable Versioning:** Every production run pins `source_snapshot.release_id`, `git_commit_sha`, and `tar_sha256` inside `job_manifest.json`. Rollback is instant by selecting a prior `release_id` in `UniverseInMinute_Studio/snapshots/`.
4. **Vercel Hardening (Pending Owner Action):** Enable Vercel 2FA, enable Preview Deployment Protection, mark all 5 secret env vars as Sensitive, and revoke/rotate any PAT previously pasted in chat.
5. **No Automatic Destructive Migrations:** Replaced Drive files move to `_backups/`; merges to `main` and Vercel deployments require explicit authorization.

---

## 16. 60-Minute Production Strategy `[PROPOSED ARCHITECTURE]`

Producing a 60-minute (3,600s, 86,400 frames at 1080p24) documentary reliably on free CPU runners requires explicit engineering budgets:

- **Chapter Decomposition:** 20 chapters × ~3 minutes each (~4,320 frames per chapter, ~440–450 narration words per chapter at ~148 WPM).
- **Research Depth Scaling:** `research_intelligence.py` retrieves full-text sections across Wikipedia, Europe PMC XML, Wikisource, OpenAlex, and institutional archives with per-host rate limiting and disk caching so 20 chapters carry ~8,800–9,000 words of genuinely distinct, non-repetitive evidence without padding.
- **TTS Quota Strategy (`[UNVERIFIED ASSUMPTION]` — Must Validate Live):**
  - 20 chapters = ~20–40 Gemini TTS API calls (at 1,200 chars/chunk).
  - If a single free-tier `GEMINI_API_KEY` exhausts daily RPD mid-episode, `tts_checkpoint.json` + `audio_cache/` preserves all completed chapter WAVs (`PAUSED_QUOTA`), allowing instant zero-waste resumption on the next quota window or via configured `GEMINI_API_KEYS` rotation.
- **Parallel CPU Render Budget:**
  - 20 concurrent `ubuntu-latest` jobs (`max-parallel: 20`, `timeout-minutes: 120`, `fail-fast: false`).
  - At ~3–6 FPS effective Remotion/Chromium CPU render speed per 4-vCPU runner (`--concurrency=4`, zero `<feGaussianBlur>`), each 3-minute chapter (4,320 frames) renders in **~12–24 minutes wall-clock** (`[UNVERIFIED ASSUMPTION]` — must benchmark on live 20-way run).
  - Parallel wall-clock for all 20 chapters = **~20–30 minutes** (vs. 6+ hours serial).
- **Lossless Final Stitch:** Stage 4 downloads all 20 chapter MP4s (~15–30 MB each, ~400–600 MB total), prepends/appends 3s opening/closing bookends, concatenates video losslessly (`-c:v copy`), mixes procedural/CC0 ambient bed with sidechain ducking + EBU R128 loudnorm, muxes soft `mov_text` subtitles, and runs `validate_final_documentary` in **~4–8 minutes**.
- **Monthly Capacity Validation (`30–40 × 60-min/month`):** Treat as an empirical target. After the first verified 60-minute run, measure actual (a) Gemini TTS calls consumed per 60-min episode, (b) total GitHub Actions runner minutes per episode, and (c) Google Drive storage growth per episode to calculate the true sustainable monthly ceiling.

---

## 17. Test and Acceptance Matrix `[PROPOSED ARCHITECTURE]`

Unit tests alone are **never** accepted as production proof. Production readiness requires passing all 14 objective acceptance tests with verifiable media artifacts and frame inspection:

| # | Acceptance Test | Target Evidence Required | Pass Criterion |
|---|---|---|---|
| **1** | **Real 60-Minute Production Test** | Full 20-chapter MP4 + `qa_report.json` + 20-frame probe sheet | `ffprobe` runtime `3300s–3900s`, 1080p24, all 20 chapters stitched, `qa_report.status == PASS` |
| **2** | **Cross-Domain Generalization** | Two substantially different full runs (e.g., *Silk Road* history/econ + *Bioluminescence* science/biology) | Distinct palettes, topologies, and domain-accurate visuals; zero cross-topic hardcoding |
| **3** | **Real Geospatial Storytelling** | Historical/geographic run with multi-waypoint route | Real Natural Earth 1:50m coastlines, verified lat/lon pins, animated route camera travel |
| **4** | **Archival & Evidence-Led Storytelling** | Historical/investigative run | Verified Wikimedia/LOC/NASA plates with provenance + license + legible document highlights |
| **5** | **Procedural 2D/3D & Labeled Reconstruction** | Science/engineering run | Clean procedural diagram/3D pass + explicit `VISUAL RECONSTRUCTION` label on any AI plate |
| **6** | **Irrelevant Asset Leakage Test** | Automated + visual audit across chapters | `0` off-topic assets, `0` cross-chapter duplicate MD5s, `0` homonym-contaminated claims |
| **7** | **Narration-to-Visual Correspondence** | Sampled frames paired with verbatim narration timestamps | Every sampled frame visually illustrates the active spoken beat |
| **8** | **Subtitle & Narration Sync** | `final.srt` + embedded `mov_text` + Whisper timestamps | Coverage `>= 90%`, monotonic timestamps, zero overlap with typography overlays |
| **9** | **Actual Video Duration Integrity** | `ffprobe` duration vs `requested_sec` vs `measured_tts_sec` | Within tolerance; filename never trusted; out-of-range duration blocks `COMPLETED` |
| **10** | **Missing Narration & TTS Quota Failure** | Forced missing key + simulated HTTP 429 `quota_exhausted` | Halts cleanly (`PAUSED_QUOTA`/`FAILED_GATE`), 0 fixture WAV substitution, 0 wasted retries |
| **11** | **Failed Worker Recovery** | Kill/fail 1 chapter in a multi-chapter matrix + rerun `resume=true` | Completed chapters hit SHA-256 checkpoint cache; failed chapter recovers (or auto-splits) |
| **12** | **QA Failure Blocks Completion** | Inject black frame / freeze / A/V drift defect | `qa_report.status == FAIL`, workflow exits non-zero, Drive `status.json == FAILED_GATE` |
| **13** | **MP4 Playback & Integrity** | `ffprobe` + decode-to-null (`ffmpeg -v error -i final.mp4 -f null -`) | 0 decode errors, `+faststart` moov atom, valid H.264 + AAC 48kHz stereo |
| **14** | **Human / Vision Visual Quality Audit** | Direct inspection of 8–12 extracted 1080p PNG frames + contact sheets | Zero AI slop, zero clipped text, zero PowerPoint feel, publishable documentary craft |

---

## 18. Implementation Dependency Graph `[PROPOSED ARCHITECTURE]`

```
[Phase A: Repo Consolidation & Snapshot Spine]
  1. Merge/port proven uim_engine_v2 (research, brain, visual_brief, memory,
     gemini_tts, validator) + vintage_dossier (Remotion engine) into unified
     `uim_studio/` + `uim_renderer/` on a clean integration branch.
  2. Implement Drive Snapshot Builder (`snapshots/<release_id>/` + SHA-256).
          │
          ▼
[Phase B: Unified Schema & Stage Contracts]
  3. Enforce `job_manifest.v1`, `evidence_graph.v1`, `script_package.v1`,
     `visual_plan.v1`, `chapter_checkpoint.v1`, `qa_report.v1` validators.
  4. Wire `UNRESOLVED` hard error + homonym disambiguation + meta-narration gate.
          │
          ▼
[Phase C: Hybrid Renderer & Audio/Subtitle Spine]
  5. Bridge `visual_plan.v1` -> `uim_renderer/` (Remotion + D3-Geo + Canvas +
     selective Three.js) & Python editorial brief renderer.
  6. Wire Charon TTS + Whisper forced alignment + lossless concat + -14 LUFS mix.
          │
          ▼
[Phase D: Single Unified GitHub Actions Workflow (`uim_production_pipeline.yml`)]
  7. Implement stage-dispatched workflow (Stage 1 -> Gate A -> Stage 2 -> Gate B
     -> Stage 3 [1..20 parallel runners] -> Stage 4 QA + Repair Wave -> Stage 5).
          │
          ▼
[Phase E: Vercel Studio UI & API Wiring (`Arsalan2365/uim-studio-web`)]
  8. Update `api/studio.js` to dispatch `uim_production_pipeline.yml`, support
     `approve_script` / `approve_layout`, read real Drive `status.json` & `qa_report.json`.
          │
          ▼
[Phase F: Live Production Acceptance Suite]
  9. Execute 3-min cross-domain runs (Silk Road + Bioluminescence) with real TTS.
 10. Execute full 20-chapter 60-minute acceptance run + measure real monthly capacity.
```

---

## 19. Risks, Unresolved Questions and Unavailable Evidence

### 19.1 Explicitly Unavailable Evidence `[VERIFIED FACT]`
- **External LLM Transcripts (ChatGPT / Claude):** No external ChatGPT or Claude conversation transcripts were present in accessible Gemini conversation history or Drive `plan/` listings; their contents are **not fabricated** and are marked unavailable.
- **Full 1.54 MB `Universe in minute gemini chat` Drive text file:** Referenced via its Drive ID (`1iJyiPGBkbF1ztsyGcPTX8SSLwYb43ADP`) and summarized through verified `OWNER_MANDATE_LOCKED_v2.md` and `MASTER_PLAN_LIVE_STATUS_1125IST.md`, but not read line-by-line in full during this turn.
- **Live Phase 4.0 GitHub Actions Runs (`52839478468` Silk Road, `52839489733` Bioluminescence):** Both runs were dispatched at `2026-12-30T21:03Z` on `feat/phase40-security-hardening@0c04dba` and remained `queued` (`runner: None`) due to an active `githubstatus.com` incident (`Run start delays for Actions runners`). Live Gemini TTS execution on `unified_pipeline.py` is therefore **still unverified**.
- **`Universeinminute secrets` Drive folder & Vercel Dashboard Settings:** Intentionally untouched to uphold strict zero-secret-exposure rules.

### 19.2 Key Technical & Quota Risks
1. **Gemini Free-Tier TTS Daily Quota (`RPD`):** Yesterday's Run `52551087786` (`2026-12-29T15:22Z`) hit `HTTP 429 quota_exhausted` on `gemini-3.8-flash-tts`. A 60-minute episode requires ~20–40 TTS requests; free-tier RPD limits may constrain 30–40 sixty-minute episodes/month unless key rotation (`GEMINI_API_KEYS`), multi-day resumable TTS checkpointing, or an approved fallback TTS model is validated.
2. **GitHub Actions Runner Queue Delays:** Public-repo free runners experience periodic provisioning delays (confirmed `2026-12-30`). Workflows must remain resumable and idempotent across delays.
3. **Google Drive 15 GB Free Storage Cap:** At ~400–600 MB per 60-minute MP4, 30–40 episodes/month (~15–24 GB) will exceed a single 15 GB Drive account unless completed videos are archived/purged after YouTube upload (via the 30-day Library Trash workflow).
4. **Chromium CPU Render Speed for Three.js:** Software WebGL (SwiftShader) in headless Chromium is substantially slower than SVG/Canvas; Three.js must stay strictly selective and benchmarked per shot.

### 19.3 Unresolved Decisions `[UNRESOLVED DECISION]`
1. **Approval Gate Default:** Should `require_script_approval` and `require_layout_approval` default to `true` (interactive Review tab pause) or `false` (full fire-and-forget autonomous mode with opt-in checkboxes in `Create`)?
2. **TTS Fallback Policy on Quota Exhaustion:** When `gemini-3.8-flash-tts` hits daily HTTP 429, should the pipeline default to `PAUSED_QUOTA` (wait for next day / manual resume preserving Charon primary quality) or auto-switch to `gemini-3.8-flash-lite-tts`?
3. **Legacy Workflow Retirement:** Once `uim_production_pipeline.yml` passes all 14 acceptance tests, should the 35+ historical workflows in `.github/workflows/` be archived into `.github/workflows_archive/` to keep the Actions UI clean?
4. **Drive Storage Retention Policy:** Should `projects/<job_id>/chapters/` intermediate MP4s be automatically moved to Drive Trash after `final/<job_id>_final.mp4` passes `QA` and is verified, keeping only `final/` + lightweight JSONs?

---

## 20. Exact Handoff Instructions for ChatGPT (Wiring GitHub Actions & Vercel)

This section is written directly for the next engineering agent (ChatGPT) to implement and wire the GitHub Actions and Vercel integration against this blueprint without re-auditing the repositories.

### 20.1 Starting Repositories & Verified State
- **Worker Repo:** `Arsalan2365/uim-studio-worker` (Public)
  - `main` holds `vintage_dossier/` (Remotion 4.0.250 + React 18 + `d3-geo`), `uim_v2/`, `vintage_bridge.py`, `Dockerfile.vintage`, and `uim_vintage_matrix.yml`.
  - `feat/phase40-security-hardening` (`0c04dba2fed4252a63713fb09294b4e74e3ef545`) holds `uim_engine_v2/` (Phase 4.0 research intelligence, contamination filter, `VisualBriefDirector`, `CreativeMemoryStore`, `gemini_tts.py`, `parallel_chapter_producer.py` with `validate_final_documentary`, and `unified_pipeline.py` CLI).
- **Frontend/API Repo:** `Arsalan2365/uim-studio-web` (Private, auto-deployed to `https://universeinminute-studio.vercel.app`)
  - Single serverless API file: `api/studio.js` (1,891 lines, `vercel.json` `maxDuration: 60`).
  - Currently hardcodes `uim_vintage_matrix.yml` on `ref: "main"` at lines `1414`, `1446`, `1555`, and `1737`.
- **Canonical Drive Root:** `UniverseInMinute_Studio/` (`1c6dnFFxGny5dPGUAAGo5m-kWgLLm4Eqe`), with `projects/`, `memory/`, `snapshots/`, `assets/`, `architecture/`.

### 20.2 Step-by-Step GitHub Actions Implementation Contract
1. **Create ONE unified workflow:** `.github/workflows/uim_production_pipeline.yml` (do NOT modify or delete `uim_vintage_matrix.yml` until the new workflow passes Acceptance Tests 1–14).
2. **Required `workflow_dispatch` inputs:**
   - `job_id` (string, required)
   - `stage` (choice: `full`, `research_script`, `visual_layout`, `render`, `assemble_qa`, `package_deliver`; default `full`)
   - `topic` (string, required)
   - `category` (string, default `history`)
   - `duration_sec` (string, default `180`)
   - `aspect` (choice: `16:9`, `9:16`; default `16:9`)
   - `auto_approve_script` (boolean, default `false`)
   - `auto_approve_layout` (boolean, default `false`)
   - `resume` (boolean, default `false`)
   - `snapshot_ref` (string, optional — pins Drive `snapshots/<release_id>` or Git SHA)
   - `ntfy_topic` (string, optional)
3. **Job Graph & Concurrency:**
   - `permissions: contents: read`
   - `Job 1 (stage1_research_script)`: Verify immutable snapshot SHA-256 → run `research_intelligence.py` + `documentary_brain.py` + Fact/Narrative Critic → upload `uim-job-<job_id>-plan` artifact & sync to Drive `projects/<job_id>/`. If `auto_approve_script == false`, set Drive `status.json = AWAITING_SCRIPT_APPROVAL` and stop cleanly.
   - `Job 2 (stage2_visual_layout)`: Run `VisualBriefDirector` + `scene_planner.py` + chapter-scoped `asset_fulfillment.py` (with Gemma Vision relevance gate) + real Natural Earth `geo.json` + probe sheets → fail fast if any shot is `UNRESOLVED`. If `auto_approve_layout == false`, set Drive `status.json = AWAITING_LAYOUT_APPROVAL` and stop cleanly.
   - `Job 3a (stage3_tts_align)`: Centralized `GEMINI_API_KEY` step → `gemini_tts.py` (Charon) + Whisper word alignment → on HTTP 429 `quota_exhausted`, write `PAUSED_QUOTA` checkpoint and exit non-zero cleanly (never substitute fixture audio). Export `chapter_matrix` JSON (1..20 chapters).
   - `Job 3b (stage3_render_chapter)`: `container: ghcr.io/arsalan2365/uim-vintage:latest`, `options: --shm-size=2g`, `strategy: { fail-fast: false, max-parallel: 20 }`, **NO `GEMINI_API_KEY` env var**. Verify snapshot SHA-256 → render via hybrid dispatcher (`uim_renderer/` Remotion or Python editorial renderer per `shot.renderer`) → write `chXX_checkpoint.json` + `chXX_contact_sheet.png`.
   - `Job 4 (stage4_assemble_qa)`: Lossless concat + bookends + `-14 LUFS` ambient mix + synced SRT/`mov_text` + `validate_final_documentary` + Gemma Vision frame audit. If `failed_chapters` non-empty, trigger bounded targeted repair wave (max 2). **Hard exit non-zero and set `status.json = FAILED_GATE` if any QA check still fails.**
   - `Job 5 (stage5_package_deliver)`: Runs ONLY if `Job 4` succeeded → Cloudflare Flux A/B thumbnails, SEO/chapters/Shorts pack, update Drive `memory/` ledgers, set `status.json = COMPLETED`, send ntfy alert.

### 20.3 Step-by-Step Vercel (`api/studio.js`) Wiring Contract
1. **Workflow Configurability:** Read `process.env.GITHUB_WORKFLOW || "uim_production_pipeline.yml"` and `process.env.GITHUB_REF || "main"` instead of hardcoding `uim_vintage_matrix.yml`.
2. **Add Approval & Stage-Resume Actions to `api/studio.js`:**
   - `action: "approve_script"` → Verify `job_id`, write `approvals.script_approved_at` + `script_sha256` to Drive `projects/<job_id>/job_manifest.json`, dispatch `uim_production_pipeline.yml` with `stage: "visual_layout"`.
   - `action: "revise_script"` → Save user revision notes to Drive `projects/<job_id>/script/revision_notes.json`, re-dispatch `stage: "research_script"`.
   - `action: "approve_layout"` → Write `approvals.layout_approved_at` + `layout_sha256` to Drive `job_manifest.json`, dispatch `stage: "render"`.
   - `action: "revise_layout"` → Save layout feedback, re-dispatch `stage: "visual_layout"`.
3. **Update `action: "status"`:**
   - Return real Drive `status.json` state (`AWAITING_SCRIPT_APPROVAL`, `AWAITING_LAYOUT_APPROVAL`, `PAUSED_QUOTA`, `FAILED_GATE`, `FAILED_UNRESOLVED`, `COMPLETED`) + GitHub Actions run status (surfacing `queued` delays honestly) + chapter-wise checkpoint completion counts + `qa_report.json` summary.
4. **Preserve Non-Negotiable UI/Security Rules:**
   - Keep `Library` YouTube upload **hard-locked `Private` by default** with manual `Public`/`Schedule` toggle.
   - Keep `Review` tab dynamic chapter-wise dropdown for Probe Sheets & Camera Plan.
   - Keep `Live` tab quota meter synced to Drive `usage_ledger.json` (separate Flash / Vision / TTS / Cloudflare counters).
   - Never expose secrets, never auto-deploy without authorization, and verify with a live 3-minute Silk Road + Bioluminescence run before declaring production-ready.