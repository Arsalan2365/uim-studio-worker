# Phase 4.8 R6 — Live Acceptance Test Corrections & Provider-Boost Safety

- **Repository:** `Arsalan2365/uim-studio-worker`
- **Branch:** `feat/phase48-adaptive-cinematic-upgrade` (PR #5 — OPEN, UNMERGED)
- **Starting R5 Commit:** `f4b00a4e3d95db6ee8a2da9241465bdea521b7c1`
- **Canonical Production Drive:** Untouched (`v4.6.2-shot-level-semantic-vision-qa-20261231`, 98/98 unique Drive file IDs preserved)
- **Final Status:** **`LIVE ACCEPTANCE PARTIALLY BLOCKED`**

## 1. Exact R6 Code & Test Changes

1. **Task 1 — `test_20_gated_live_gemini_tts_and_sound_director_acceptance` (`tests/test_phase48_adaptive_cinematic_engine.py`):**
   - Calls production `uim_engine_v2.editing.gemini_tts.synthesize_with_gemini_tts()` on a real narration string, validates the generated WAV via `probe_and_validate_audio()`, asserts non-empty `model_used` and `chunk_models_used`, and requires `fallback_used=False`.
   - Calls production `uim_engine_v2.editing.sound_designer.plan_sound_cues_for_timeline(..., enable_llm=True)`, asserts `llm_director_invoked=True`, `fallback_used=False`, `role == "sound_director"`, non-empty `model_id`, and `llm_overrides_applied >= 1`. Deterministic fallback can no longer satisfy live acceptance.
2. **Task 2 — `test_21_gated_live_gemini_vision_semantic_qa_acceptance` (`tests/test_phase48_adaptive_cinematic_engine.py`):**
   - Replaced the R5 `callable()` stub (which also referenced a non-existent function name) with an actual 2.0s 1280x720 rendered MP4 + matching chapter transcript passed to `uim_engine_v2.qa.multimodal_review.run_multimodal_alignment_review(enabled=True, api_key=api_key)`.
   - Verifies live provider invocation (non-empty `model_used`, `reason != "missing_api_key"`, `>= 1` structured alignment evaluation) while keeping provider/schema errors distinct from honest semantic verdicts (`PASS`/`HOLD`/`FAIL`).
3. **Task 3 — Provider Boost Deduplication & Cap (`uim_engine_v2/autonomous/research_intelligence.py`):**
   - In `select_specialist_domain_knowledge()`, deduplicated `seen_providers` per domain and capped total provider boost at `_MAX_PROVIDER_BOOST_PER_DOMAIN = 0.75` (`+0.5` per unique matching provider, capped at `0.75`) so source volume from a single provider can never override topic semantics.
   - Added `test_22_provider_boost_deduplicated_and_capped_regression` flooding `history` and `space` topics with 0, 1, 5, and 20 `pubmed`/`worldbank` sources and asserting domain stability and `provider_boost <= 0.75`.

## 2. Full Regression Suite Results

Command:
```bash
PYTHONPATH=. python3 -m unittest -v \
  tests/test_phase48_adaptive_cinematic_engine.py \
  tests/test_multimodal_review.py \
  uim_engine_v2/qa/test_job_store_and_pipeline_integration.py \
  uim_engine_v2/qa/test_visual_storytelling_and_critic.py
```

- **Total collected:** 52
- **Passed (mocked / offline local):** 49
- **Failed:** 0
- **Errors:** 0
- **Skipped (live-gated, blocked on missing credentials):** 3 (`test_18`, `test_20`, `test_21`)

## 3. Live vs. Mocked Provider Status

| Provider / Stage | Local / Mocked Verification | Live Acceptance Status |
|---|---|---|
| Cloudflare Workers AI FLUX | Mocked / offline kill-switch (`test_16`, `test_17`) PASS | **BLOCKED** (`CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN` absent) |
| Gemini TTS (`synthesize_with_gemini_tts`) | Production call & WAV validation wired in `test_20` | **BLOCKED** (`GEMINI_API_KEY` absent) |
| Sound Director (`plan_sound_cues_for_timeline`) | Mocked 5-field contract & PCM impact (`test_14`, `test_15`) PASS | **BLOCKED** (`GEMINI_API_KEY` absent) |
| Gemini Vision Semantic QA (`run_multimodal_alignment_review`) | Offline / mocked review (`tests/test_multimodal_review.py`, 5/5) PASS | **BLOCKED** (`GEMINI_API_KEY` absent) |

## 4. Candidate Manifest & Modified Canonical Files (14 of 98)

- **Candidate Manifest:** `SOURCE_MANIFEST_4.8.0_candidate.json` (`4.8.0-r6-adaptive-cinematic-candidate-20270101`, 98/98 unique Drive file IDs)
- **Candidate Manifest SHA-256:** `8d462a5df5a51e775e936df90de1ba3189ea757884e8b6b29a9930622bbb1e96`
- **Test File SHA-256 (`tests/test_phase48_adaptive_cinematic_engine.py`):** `14f87ef38bf733389cc924ccf4a9a7913979709dd4c2c44c3b825e13230f5f8b`

| Canonical Path | Drive File ID | R6 SHA-256 | Bytes |
|---|---|---|---|
| `uim_engine_v2/orchestration/parallel_chapter_producer.py` | `1GqS8y3u5Q06gcOhGwOgVY5IsXm1-DQ6v` | `9722bce1f3c495be3d4d278997706decbe3270f3ee02cd00dec85d88cf8035ae` | 59623 |
| `uim_engine_v2/orchestration/render_chapter_worker.py` | `1Oh7qTmXIgly3tGgXegrt9nR_C-YWp0uu` | `1a3f4408ac140971450e6833c1d33329f0d251ee8f89af78cff2b5870554a9da` | 34252 |
| `uim_engine_v2/orchestration/unified_pipeline.py` | `1xIlm7lb3F9VhMJOXR2ww87BqLooPGUBa` | `8e8c94a17421bf1c0371577145e0bd07c27dc4a8a188fb55dd73d8d7b8cd27bc` | 30688 |
| `uim_engine_v2/routing/specialist_router.py` | `1LmQwa5WjiiRiIZYnCVQD7kN4PA3AZvck` | `fdb5cab72282da2323a9a96fbcf3785552c17b418fd0a42eb1b50ad557759e3e` | 30022 |
| `uim_engine_v2/acquisition/asset_fulfillment.py` | `195XYFapJMUGdLvLcbfydGzaeDnN48UE7` | `d39efef6a5804c1ed51f5afa8bb2db6484a320f176cc87cc7a6a2422f0554b4a` | 39810 |
| `uim_engine_v2/autonomous/research_intelligence.py` | `1uAO2XHIAM1s2QtbiBtTd-y1vXPB1toUu` | `24a3c3fd25d5759ae332b4bc237341594b7a8b6e28e7bb56c71f26dfabfc2b39` | 181167 |
| `uim_engine_v2/editing/gemini_tts.py` | `1JpegYimtL-J-XI2Ms_W-Fr0fEtP5dBej` | `380509a65f0e03485af30b5c4124d17177f3be5752f1370e138bce6abaca61c4` | 29078 |
| `uim_engine_v2/planning/scene_planner.py` | `1IyM2_Zh0t7h_NVAWQ1N3oVAVjKEMm7yd` | `461e6cc30e46f0d20bd0f0b9637d7c43a844a8b7dbc9236fe8d2c2fd287f8b7c` | 36082 |
| `uim_engine_v2/cinematic/camera.py` | `1SGmBM1prsYI1ZbikQscgUDgZlROFtJ7r` | `2c432553a4f7e2f46d5a40a5b7c493bca23541eb1ca626995a98bccda8c77f1e` | 13686 |
| `uim_engine_v2/cinematic/renderer_3d.py` | `1zHvrP2-MiIbkHX-GfDREW_HrckUKfJAh` | `6c5a4832decf4910a03b29a8b2a66e9d429135877f3a769dc560500ac9603a6a` | 19184 |
| `uim_engine_v2/visual_intelligence/continuity_planner.py` | `1u94SJIjO8NActUL3mShZZkkN965JfGL5` | `6ebaa9dd7dbd89d8644d20f0f18ddb9590d92214262e7e7c7cc09b2768710781` | 8193 |
| `uim_engine_v2/visual_intelligence/visual_brief_director.py` | `1ynUlyK2yGJRNfArmEtLaJurSfHpH5UCf` | `21254ad7d0d29a4efe2877d263c3f93df66e822b88badad7318cefd0cea163c7` | 91078 |
| `uim_engine_v2/editing/kinetic_typography.py` | `1dIRWp4YO1KwOSJTf-_vOKT79kgcj52-A` | `335c3ca2dd9d56227cfe4d9eb57b4d3bbce29176cbb2084eeffa1c70324066f8` | 21074 |
| `uim_engine_v2/audio/audio_pipeline.py` | `1Bbq4_n0Hi21fdgrm2XfGlE0t_asFG_QR` | `10f86af69a16cfc24adbc045b1661b1b770b0684523285f16f5c2ffa51d1bf73` | 42821 |
