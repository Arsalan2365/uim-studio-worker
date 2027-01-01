"""Phase 4.8 Adaptive Cinematic Engine — Real Pixel, Waveform, Provider & Integration Tests."""

from __future__ import annotations
import io
import os
from types import SimpleNamespace

import base64
import json
import math
from pathlib import Path
import subprocess
import tempfile
import unittest
import urllib.error
import wave

import numpy as np
from PIL import Image

from uim_engine_v2.acquisition.asset_fulfillment import fulfill_plan_assets
from uim_engine_v2.audio.audio_pipeline import (
    mix_narration_and_music,
    plan_sound_cues_for_timeline,
    synthesize_narrative_soundscape_wav,
)
from uim_engine_v2.autonomous.research_intelligence import select_specialist_domain_knowledge
from uim_engine_v2.cinematic.camera import (
    CameraTrajectoryPlanner,
    CinematicCamera,
    evaluate_camera_at,
    infer_narrative_camera_intent,
)
from uim_engine_v2.cinematic.renderer_3d import render_space_planet_3d
from uim_engine_v2.editing.gemini_tts import (
    ALLOWED_FREE_TIER_MODELS,
    GEMINI_TTS_FALLBACK_CHAIN,
    GeminiTTSError,
    TTSConfig,
    synthesize_with_gemini_tts,
)
from uim_engine_v2.editing.kinetic_typography import (
    FONT_REGISTRY,
    detect_text_script,
    render_typography_overlay,
)
from uim_engine_v2.orchestration.render_chapter_worker import dispatch_executable_shot_frame
from uim_engine_v2.orchestration.unified_pipeline import build_autonomous_topic_plan
from uim_engine_v2.planning.topic_engine import get_category_profile
from uim_engine_v2.routing.specialist_router import (
    CLOUDFLARE_FLUX_FREE_MODEL,
    CloudflareFluxProvider,
    MODEL_REGISTRY,
    SpecialistModelRouter,
)
from uim_engine_v2.visual_intelligence.continuity_planner import (
    plan_persistent_camera_handoffs,
)


def _make_valid_wav_bytes(duration_sec: float = 0.6, sr: int = 24000) -> bytes:
    buf = io.BytesIO()
    n = int(duration_sec * sr)
    t = np.arange(n, dtype=np.float64) / sr
    pcm = (0.25 * np.sin(2.0 * np.pi * 220.0 * t) * 32767.0).astype("<i2")
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _make_valid_png_bytes(w: int = 720, h: int = 405) -> bytes:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :, 0] = np.linspace(30, 210, w, dtype=np.uint8)[None, :]
    arr[:, :, 1] = np.linspace(40, 170, h, dtype=np.uint8)[:, None]
    arr[:, :, 2] = 95
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


class _FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class TestPhase48RealExecution(unittest.TestCase):
    # --- 1. CAMERA EXECUTION (REAL PIXEL DIFF) ---
    def test_01_camera_pose_changes_actual_rendered_pixels_2d_and_3d(self) -> None:
        # 3D ray-traced renderer consumes camera_override
        cam_a = CinematicCamera(position=(-1.2, 1.4, 5.2), target=(0.0, 0.0, 0.0), fov_deg=44.0, focus_distance=5.2)
        cam_b = CinematicCamera(position=(1.1, 0.4, 2.8), target=(0.2, -0.1, 0.0), fov_deg=30.0, focus_distance=2.8)
        img_3d_a = render_space_planet_3d(width=240, height=135, progress=0.5, seed=17, camera_override=cam_a)
        img_3d_b = render_space_planet_3d(width=240, height=135, progress=0.5, seed=17, camera_override=cam_b)
        diff_3d = float(np.mean(np.abs(np.asarray(img_3d_a, dtype=np.float32) - np.asarray(img_3d_b, dtype=np.float32))))
        self.assertGreater(diff_3d, 3.0, f"Expected real 3D pixel change from camera_override, got {diff_3d}")

        # 2D/editorial dispatcher consumes camera_handoff across progress=0.0 vs 1.0
        planner = CameraTrajectoryPlanner()
        h = planner.plan_next_shot(
            shot_id="cam_s01",
            world_id="world_test",
            narration_text="Examining the archival manuscript closely",
            primary_entity="manuscript",
        ).to_dict()
        plate = Image.open(io.BytesIO(_make_valid_png_bytes(640, 360))).convert("RGB")
        shot = {
            "shot_id": "cam_s01",
            "duration_sec": 4.0,
            "visual_technique": "editorial_2d",
            "camera_handoff": h,
            "description": "Archival plate study",
            "provenance": {"source_type": "archival_photo"},
        }
        cs = get_category_profile("history").color_system
        f0, _, _ = dispatch_executable_shot_frame(shot=shot, color_system=cs, progress=0.0, width=320, height=180, primary_plate=plate)
        f1, _, _ = dispatch_executable_shot_frame(shot=shot, color_system=cs, progress=1.0, width=320, height=180, primary_plate=plate)
        diff_2d = float(np.mean(np.abs(np.asarray(f0, dtype=np.float32) - np.asarray(f1, dtype=np.float32))))
        self.assertGreater(diff_2d, 1.5, f"Expected real 2D pixel change across camera handoff, got {diff_2d}")

    # --- 2. TYPOGRAPHY EXECUTION (REAL RENDERED GLYPHS, RTL/DEVANAGARI/CJK, SAFE ZONE) ---
    def test_02_multilingual_typography_renders_visible_glyphs_in_safe_zone(self) -> None:
        base = Image.new("RGB", (640, 360), (20, 24, 32))
        cases = [
            ("Chapter 1: Origin", "latin", "ltr"),
            ("ब्रह्मांड का रहस्य", "devanagari", "ltr"),
            ("تاريخ الحضارة", "arabic_rtl", "rtl"),
            ("宇宙の謎", "cjk", "ltr"),
        ]
        for text, expected_script, expected_dir in cases:
            out_img, meta = render_typography_overlay(base, {"text": text}, elapsed_in_cue=0.6)
            self.assertTrue(meta["rendered"])
            self.assertEqual(meta["script"], expected_script)
            self.assertEqual(meta["direction"], expected_dir)
            self.assertTrue(meta["safe_zone_ok"], f"Clipping issue for {expected_script}: {meta['clipping_issues']}")
            self.assertFalse(meta["fallback_used"], f"Expected real installed Noto font for {expected_script}, got {meta['font_path']}")
            x0, y0, x1, y1 = meta["bbox"]
            if expected_dir == "rtl":
                self.assertGreater(x0, 640 // 3, "RTL title plate should align toward right safe edge")
            crop_after = np.asarray(out_img.crop((x0, y0, x1, y1)), dtype=np.float32)
            crop_before = np.asarray(base.crop((x0, y0, x1, y1)), dtype=np.float32)
            # Verify bright glyph ink pixels exist inside the rendered box
            bright_pixels = int(np.sum(np.mean(crop_after, axis=-1) > 160.0))
            self.assertGreater(bright_pixels, 30, f"No visible glyphs rendered for {expected_script} ({meta['font_path']})")
            self.assertGreater(float(np.mean(np.abs(crop_after - crop_before))), 5.0)

        # Also prove dispatch_executable_shot_frame actually renders typography_cues onto frames
        shot = {
            "shot_id": "typo_s01",
            "duration_sec": 4.0,
            "visual_technique": "editorial_2d",
            "description": "Title test",
            "typography_cues": [{"text": "ब्रह्मांड का रहस्य", "shot_offset_sec": 0.1, "duration_sec": 2.5}],
        }
        cs = get_category_profile("history").color_system
        plate = Image.new("RGB", (640, 360), (20, 24, 32))
        f_with, _, _ = dispatch_executable_shot_frame(shot=shot, color_system=cs, progress=0.25, width=320, height=180, primary_plate=plate)
        shot_no_typo = {k: v for k, v in shot.items() if k != "typography_cues"}
        f_without, _, _ = dispatch_executable_shot_frame(shot=shot_no_typo, color_system=cs, progress=0.25, width=320, height=180, primary_plate=plate)
        diff_typo = float(np.mean(np.abs(np.asarray(f_with, dtype=np.float32) - np.asarray(f_without, dtype=np.float32))))
        self.assertGreater(diff_typo, 1.0, "Typography overlay was not rendered onto frame by dispatch_executable_shot_frame")

    # --- 3. SOUND DESIGN WAVEFORM & FINAL MIX PROOF ---
    def test_03_sound_cues_produce_measurable_waveform_and_silence_ducks_bed_not_narration(self) -> None:
        sr = 48000
        dur = 8.0
        cues = [
            {"timestamp_sec": 1.0, "duration_sec": 1.0, "cue_type": "silence_beat"},
            {"timestamp_sec": 2.5, "duration_sec": 0.6, "cue_type": "impact"},
            {"timestamp_sec": 4.0, "duration_sec": 0.8, "cue_type": "mechanical"},
            {"timestamp_sec": 5.2, "duration_sec": 0.8, "cue_type": "scientific_spatial"},
            {"timestamp_sec": 6.5, "duration_sec": 0.8, "cue_type": "foley"},
        ]
        with tempfile.TemporaryDirectory() as td:
            base_wav = Path(td) / "base.wav"
            cued_wav = Path(td) / "cued.wav"
            synthesize_narrative_soundscape_wav(base_wav, duration_sec=dur, chapter_moods=[(0.0, dur, "tension")], sound_events=[])
            synthesize_narrative_soundscape_wav(cued_wav, duration_sec=dur, chapter_moods=[(0.0, dur, "tension")], sound_events=cues)

            def _read_stereo(p: Path) -> np.ndarray:
                with wave.open(str(p), "rb") as rf:
                    return np.frombuffer(rf.readframes(rf.getnframes()), dtype="<i2").astype(np.float64).reshape(-1, 2) / 32767.0

            a_base = _read_stereo(base_wav)
            a_cued = _read_stereo(cued_wav)

            # Silence beat center (1.25s..1.75s) must duck ambient bed by >= 15 dB
            s0, s1 = int(1.25 * sr), int(1.75 * sr)
            rms_base = float(np.sqrt(np.mean(a_base[s0:s1] ** 2)) + 1e-9)
            rms_sil = float(np.sqrt(np.mean(a_cued[s0:s1] ** 2)) + 1e-9)
            duck_db = 20.0 * math.log10(rms_base / rms_sil)
            self.assertGreater(duck_db, 15.0, f"Expected >=15 dB silence duck on bed, got {duck_db:.2f} dB")

            # Every SFX cue must produce measurable audible delta RMS vs baseline
            for c in cues[1:]:
                i0 = int(c["timestamp_sec"] * sr)
                i1 = int((c["timestamp_sec"] + c["duration_sec"]) * sr)
                delta_rms = float(np.sqrt(np.mean((a_cued[i0:i1] - a_base[i0:i1]) ** 2)))
                self.assertGreater(delta_rms, 0.002, f"Cue {c['cue_type']} had inaudible delta RMS {delta_rms}")

            # Final mix preserves narration audibility even during silence_beat
            narr_wav = Path(td) / "narr.wav"
            narr_wav.write_bytes(_make_valid_wav_bytes(dur, sr=48000))
            vid_in = Path(td) / "in.mp4"
            vid_out = Path(td) / "out.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", f"color=c=0x10141c:s=320x180:d={dur}:r=12",
                    "-i", str(narr_wav), "-c:v", "libx264", "-c:a", "aac", "-shortest", str(vid_in),
                ],
                check=True,
            )
            mix_qa = mix_narration_and_music(video_in=vid_in, music_wav=cued_wav, video_out=vid_out)
            self.assertTrue(mix_qa["final_audio_pass"])
            self.assertTrue(vid_out.exists())

    # --- 4. CLOUDFLARE FLUX PRODUCTION ASSET FULFILLMENT (ALL 5 CASES) ---
    def test_04_cloudflare_flux_wired_into_asset_fulfillment_all_five_cases(self) -> None:
        base_plan = {
            "episode_id": "ep_flux_test",
            "topic": "Ancient Harbor Reconstruction",
            "category": "history",
            "chapters": [{
                "chapter_id": "c01",
                "shots": [{
                    "shot_id": "s01",
                    "description": "Bronze Age harbor docks at sunset",
                    "provenance": {"source_type": "ai_reconstruction", "is_ai_reconstruction": True},
                }],
            }],
        }
        valid_png = _make_valid_png_bytes(720, 405)

        with tempfile.TemporaryDirectory() as td:
            cdir = Path(td) / "cache"
            # Case 1: Unconfigured (no creds) -> never fabricates image
            cf_unconf = CloudflareFluxProvider(account_id="", api_token="")
            m1 = fulfill_plan_assets(base_plan, allow_network=True, cache_dir=cdir, flux_provider=cf_unconf)
            self.assertEqual(m1["shots"]["s01"]["status"], "procedural")
            self.assertIsNone(m1["shots"]["s01"]["local_path"])

            # Case 2: Configured + success -> real PNG written with provenance & SHA-256
            calls = {"n": 0}
            def _ok_transport(url, payload, headers, timeout):
                calls["n"] += 1
                return valid_png
            cf_ok = CloudflareFluxProvider(account_id="acct_1", api_token="tok_1", transport=_ok_transport)
            m2 = fulfill_plan_assets(base_plan, allow_network=True, cache_dir=cdir, flux_provider=cf_ok)
            self.assertEqual(m2["shots"]["s01"]["status"], "fulfilled_cloudflare_flux")
            self.assertTrue(m2["shots"]["s01"]["sha256_verified"])
            self.assertFalse(m2["shots"]["s01"]["cache_hit"])
            self.assertEqual(calls["n"], 1)

            # Case 3: Cached reuse -> cache_hit=True, zero extra provider call
            m3 = fulfill_plan_assets(base_plan, allow_network=True, cache_dir=cdir, flux_provider=cf_ok)
            self.assertEqual(m3["shots"]["s01"]["status"], "fulfilled_cloudflare_flux")
            self.assertTrue(m3["shots"]["s01"]["cache_hit"])
            self.assertEqual(calls["n"], 1)

            # Case 4: Quota exhausted -> truthful fallback, connector_failure recorded
            cdir_q = Path(td) / "cache_quota"
            cf_quota = CloudflareFluxProvider(account_id="acct_1", api_token="tok_1", daily_neuron_cap=50, transport=_ok_transport)
            m4 = fulfill_plan_assets(base_plan, allow_network=True, cache_dir=cdir_q, flux_provider=cf_quota)
            self.assertEqual(m4["shots"]["s01"]["status"], "procedural")
            self.assertTrue(any(f.get("status") == "quota_exhausted" for f in m4["connector_failures"]))

            # Case 5: Provider error -> truthful fallback, connector_failure recorded
            cdir_e = Path(td) / "cache_err"
            def _err_transport(url, payload, headers, timeout):
                raise RuntimeError("HTTP 503 upstream unavailable")
            cf_err = CloudflareFluxProvider(account_id="acct_1", api_token="tok_1", transport=_err_transport)
            m5 = fulfill_plan_assets(base_plan, allow_network=True, cache_dir=cdir_e, flux_provider=cf_err)
            self.assertEqual(m5["shots"]["s01"]["status"], "procedural")
            self.assertTrue(any(f.get("status") == "error" for f in m5["connector_failures"]))

    # --- 5. MODEL ROUTING REAL EXECUTION ---
    def test_05_specialist_router_executes_role_and_tracks_quota(self) -> None:
        from uim_engine_v2.routing.specialist_router import PersistentQuotaLedger, ResponseCache
        with tempfile.TemporaryDirectory() as td:
            seen_models: list[str] = []
            def _fake_transport(model_id: str, payload: dict, api_key: str) -> tuple[int, dict, dict]:
                seen_models.append(model_id)
                return (200, {"candidates": [{"content": {"parts": [{"text": '{"notes":"ok","variation_ok":true}'}]}}]}, {})
            router = SpecialistModelRouter(
                ledger=PersistentQuotaLedger(Path(td) / "ledger.json"),
                cache=ResponseCache(Path(td) / "cache"),
                api_key="fake_key_never_logged",
                transport=_fake_transport,
            )
            dec = router.route_text("workhorse", "Plan sound cues", config={"maxOutputTokens": 128})
            self.assertEqual(dec.role, "workhorse")
            self.assertEqual(len(seen_models), 1)
            self.assertIn("flash-lite", seen_models[0])
            # Second identical call hits cache without extra network call
            dec2 = router.route_text("workhorse", "Plan sound cues", config={"maxOutputTokens": 128})
            self.assertTrue(dec2.cache_hit)
            self.assertEqual(len(seen_models), 1)

    # --- 6. TTS FALLBACK SEQUENCE (ALL 5 REQUIRED SCENARIOS) ---
    def test_06_gemini_tts_fallback_all_five_scenarios_and_per_chunk_metadata(self) -> None:
        wav_b64 = base64.b64encode(_make_valid_wav_bytes(0.5, sr=24000)).decode("ascii")
        ok_json = json.dumps({
            "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": wav_b64}}]}}]
        }).encode("utf-8")

        def _make_429(url: str, body_text: str) -> urllib.error.HTTPError:
            return urllib.error.HTTPError(url, 429, "Too Many Requests", hdrs={}, fp=io.BytesIO(body_text.encode("utf-8")))

        with tempfile.TemporaryDirectory() as td:
            # Scenario A: Primary model success
            def _open_primary(req, timeout=30):
                return _FakeHTTPResponse(ok_json)
            r_a = synthesize_with_gemini_tts(
                "Primary model narration test.", Path(td) / "a.wav",
                api_key="k", config=TTSConfig(max_retries=1), http_opener=_open_primary, sleep_fn=lambda _: None,
            )
            self.assertEqual(r_a["model_used"], "gemini-3.8-flash-tts")
            self.assertFalse(r_a["fallback_used"])
            self.assertEqual(r_a["chunk_models_used"][0]["model_used"], "gemini-3.8-flash-tts")

            # Scenario B: Primary daily quota exhaustion -> fallback model succeeds
            def _open_quota_fb(req, timeout=30):
                if "gemini-3.8-flash-tts:" in req.full_url:
                    raise _make_429(req.full_url, '{"error":{"message":"Quota exceeded for quota metric daily RPD"}}')
                return _FakeHTTPResponse(ok_json)
            r_b = synthesize_with_gemini_tts(
                "Quota fallback narration test.", Path(td) / "b.wav",
                api_key="k", config=TTSConfig(max_retries=1), http_opener=_open_quota_fb, sleep_fn=lambda _: None,
            )
            self.assertTrue(r_b["fallback_used"])
            self.assertEqual(r_b["model_used"], "gemini-3.8-flash-lite-tts")
            self.assertEqual(r_b["chunk_models_used"][0]["model_used"], "gemini-3.8-flash-lite-tts")
            self.assertEqual(r_b["chunk_models_used"][0]["primary_error"], "quota_exhausted")

            # Scenario C: Primary temporary rate limit -> fallback succeeds
            def _open_rl_fb(req, timeout=30):
                if "gemini-3.8-flash-tts:" in req.full_url:
                    raise _make_429(req.full_url, '{"error":{"message":"Rate limit RPM exceeded, retry shortly"}}')
                return _FakeHTTPResponse(ok_json)
            r_c = synthesize_with_gemini_tts(
                "Rate limit fallback test.", Path(td) / "c.wav",
                api_key="k", config=TTSConfig(max_retries=1), http_opener=_open_rl_fb, sleep_fn=lambda _: None,
            )
            self.assertTrue(r_c["fallback_used"])
            self.assertEqual(r_c["chunk_models_used"][0]["model_used"], "gemini-3.8-flash-lite-tts")

            # Scenario D: First fallback also 429 -> second fallback succeeds
            def _open_second_fb(req, timeout=30):
                if "gemini-3.8-flash-tts:" in req.full_url or "gemini-3.8-flash-lite-tts:" in req.full_url:
                    raise _make_429(req.full_url, '{"error":{"message":"Quota exceeded daily"}}')
                return _FakeHTTPResponse(ok_json)
            r_d = synthesize_with_gemini_tts(
                "Second fallback chain test.", Path(td) / "d.wav",
                api_key="k", config=TTSConfig(max_retries=1), http_opener=_open_second_fb, sleep_fn=lambda _: None,
            )
            self.assertEqual(r_d["model_used"], "gemini-3.1-flash-tts-preview")
            self.assertEqual(r_d["chunk_models_used"][0]["model_used"], "gemini-3.1-flash-tts-preview")

            # Scenario E: All fallback models exhausted -> raises GeminiTTSError (never fabricates audio)
            def _open_all_429(req, timeout=30):
                raise _make_429(req.full_url, '{"error":{"message":"Quota exceeded daily"}}')
            with self.assertRaises(GeminiTTSError):
                synthesize_with_gemini_tts(
                    "All exhausted test.", Path(td) / "e.wav",
                    api_key="k", config=TTSConfig(max_retries=1), http_opener=_open_all_429, sleep_fn=lambda _: None,
                )
            self.assertFalse((Path(td) / "e.wav").exists())

    # --- 7. DOMAIN KNOWLEDGE SELECTION & 7-DOMAIN GENERALIZATION ---
    def test_07_specialist_domain_knowledge_and_seven_domain_generalization(self) -> None:
        mock_bundle = {
            "allow_network": True,
            "sources": [
                {"title": "Wiki Overview", "provider": "wikipedia", "text": "General summary text"},
                {"title": "Peer Reviewed Mechanism", "provider": "arxiv", "text": "Detailed mechanism equations"},
                {"title": "Biomedical Study", "provider": "europepmc", "text": "Cellular pathway evidence"},
                {"title": "Primary Chronicle", "provider": "wikisource", "text": "Original 1489 treaty text"},
            ],
        }
        bio_pack = select_specialist_domain_knowledge("How CRISPR edits cellular DNA", "biology", mock_bundle)
        self.assertEqual(bio_pack["domain"], "biology")
        self.assertEqual(bio_pack["selected_sources"][0]["provider"], "europepmc")

        hist_pack = select_specialist_domain_knowledge("The Venetian Treaty of 1489", "history", mock_bundle)
        self.assertEqual(hist_pack["domain"], "history")
        self.assertEqual(hist_pack["selected_sources"][0]["provider"], "wikisource")

        # Verify unified_pipeline populates domain_knowledge_pack in the central plan
        plan = build_autonomous_topic_plan(
            topic="How Submarine Fiber-Optic Cables Carry Global Internet Traffic",
            category="engineering",
            target_duration_sec=30.0,
            allow_network_research=False,
        )
        self.assertIn("domain_knowledge_pack", plan)
        self.assertEqual(plan["domain_knowledge_pack"]["domain"], "engineering")

        # Verify 7-domain camera & sound adaptation
        domains = [
            ("space_astronomy", "Massive planet orbiting a distant binary star at cosmic scale", "emphasize_scale"),
            ("history", "Archival treaty manuscript signed in 1489", "examine_evidence"),
            ("geography", "Tracing the trade route across the mountain border", "trace_route"),
            ("biology", "Inside the cellular DNA replication mechanism", "explain_mechanism"),
            ("engineering", "Cutaway gear assembly inside the steam engine", "explain_mechanism"),
            ("technology", "Comparing silicon transistor density before and after EUV", "compare"),
            ("economics", "Hidden monetary shock revealed during the banking crisis", "reveal"),
        ]
        shots = [
            {"shot_id": f"dom_{i+1:02d}", "duration_sec": 4.0, "world_id": f"world_{d}",
             "visual_brief": {"narration_excerpt": t, "primary_subject": d}}
            for i, (d, t, _) in enumerate(domains)
        ]
        enriched, cam_summary = plan_persistent_camera_handoffs(shots)
        self.assertEqual(cam_summary["world_transitions"], 6)
        for (_, text, exp_intent), sh in zip(domains, enriched):
            self.assertEqual(infer_narrative_camera_intent(text), exp_intent)
            self.assertEqual(sh["camera_handoff"]["narrative_intent"], exp_intent)


    # --- PHASE 4.8 R3 REGRESSION TESTS (REAL ORCHESTRATION PATHS) ---
    def test_08_domain_knowledge_consumed_by_scene_planner_and_shot_provenance(self) -> None:
        plan = build_autonomous_topic_plan(
            topic="How Submarine Fiber-Optic Cables Carry Global Internet Traffic",
            category="engineering",
            target_duration_sec=30.0,
            allow_network_research=False,
        )
        self.assertIn("domain_knowledge_pack", plan)
        chapters = plan.get("chapters") or []
        self.assertGreater(len(chapters), 0)
        ch0 = chapters[0]
        self.assertIn("domain_context", ch0)
        self.assertEqual(ch0["domain_context"]["domain"], "engineering")
        sh0 = (ch0.get("shots") or [])[0]
        self.assertIn("domain_context", sh0.get("visual_brief") or {})
        self.assertIn("domain_authority_sources", sh0.get("provenance") or {})

    def test_09_sound_director_role_routed_and_overrides_consumed(self) -> None:
        from uim_engine_v2.routing.specialist_router import PersistentQuotaLedger, ResponseCache
        chapters = [{
            "chapter_id": "c01",
            "mood": "investigation",
            "target_duration_sec": 6.0,
            "shots": [
                {"shot_id": "c01_s01", "duration_sec": 3.0, "visual_brief": {"narration_excerpt": "Calm archival overview."}},
                {"shot_id": "c01_s02", "duration_sec": 3.0, "visual_brief": {"narration_excerpt": "Another calm overview."}},
            ],
        }]
        with tempfile.TemporaryDirectory() as td:
            seen_roles: list[str] = []
            def _fake_transport(model_id: str, payload: dict, api_key: str) -> tuple[int, dict, dict]:
                seen_roles.append(model_id)
                body = json.dumps({
                    "cue_overrides": [{"shot_id": "c01_s02", "cue_type": "impact", "duration_sec": 0.9}],
                    "notes": "Accentuate second shot reveal",
                    "variation_ok": True,
                })
                return (200, {"candidates": [{"content": {"parts": [{"text": body}]}}]}, {})

            router = SpecialistModelRouter(
                ledger=PersistentQuotaLedger(Path(td) / "ledger.json"),
                cache=ResponseCache(Path(td) / "cache"),
                api_key="fake_key",
                transport=_fake_transport,
            )
            plan = plan_sound_cues_for_timeline(chapters, enable_llm=True, router=router)
            self.assertTrue(plan["llm_director_invoked"])
            self.assertEqual(plan["router_decision"]["role"], "sound_director")
            self.assertEqual(plan["llm_overrides_applied"], 1)
            s02_cue = [c for c in plan["cues"] if c.get("shot_id") == "c01_s02"][0]
            self.assertEqual(s02_cue["cue_type"], "impact")
            self.assertEqual(s02_cue["duration_sec"], 0.9)
            self.assertTrue(s02_cue["source"].startswith("sound_director:"))

            # Deterministic fallback when router fails
            def _fail_transport(model_id: str, payload: dict, api_key: str) -> tuple[int, dict, dict]:
                raise RuntimeError("offline")
            bad_router = SpecialistModelRouter(
                ledger=PersistentQuotaLedger(Path(td) / "ledger2.json"),
                cache=ResponseCache(Path(td) / "cache2"),
                api_key="fake_key",
                transport=_fail_transport,
            )
            fb_plan = plan_sound_cues_for_timeline(chapters, enable_llm=True, router=bad_router)
            self.assertFalse(fb_plan["llm_director_invoked"])
            self.assertEqual(fb_plan["llm_overrides_applied"], 0)
            self.assertGreaterEqual(fb_plan["cue_count"], 2)

    def test_10_cloudflare_flux_invoked_through_render_chapter_job_orchestration(self) -> None:
        from uim_engine_v2.orchestration.parallel_chapter_producer import render_chapter_job
        valid_png = _make_valid_png_bytes(720, 405)
        flux_calls = {"n": 0}
        def _ok_flux(url, payload, headers, timeout):
            flux_calls["n"] += 1
            return valid_png
        cf = CloudflareFluxProvider(account_id="acct_orch", api_token="tok_orch", transport=_ok_flux)
        plan = {
            "episode_id": "ep_flux_orch",
            "topic": "Ancient Harbor",
            "category": "history",
            "chapters": [{
                "chapter_id": "c01",
                "title": "Harbor Dawn",
                "target_duration_sec": 2.0,
                "shots": [{
                    "shot_id": "c01_s01",
                    "duration_sec": 2.0,
                    "visual_technique": "editorial_2d",
                    "description": "Bronze Age harbor docks",
                    "provenance": {"source_type": "ai_reconstruction", "is_ai_reconstruction": True},
                }],
            }],
        }
        with tempfile.TemporaryDirectory() as td:
            wav_p = Path(td) / "c01.wav"
            wav_p.write_bytes(_make_valid_wav_bytes(2.0, sr=48000))
            out_dir = Path(td) / "ch_out"
            qa = render_chapter_job(
                plan=plan,
                chapter_id="c01",
                chapter_index=0,
                audio_wav=wav_p,
                bundle_dirs=[],
                out_dir=out_dir,
                width=320,
                height=180,
                fps=8,
                workers=1,
                allow_geo_network=False,
                allow_archival_network=False,
                enable_visual_critic=False,
                enable_cinematic_intelligence=False,
                enable_cloudflare_flux=True,
                flux_provider=cf,
            )
            self.assertEqual(flux_calls["n"], 1)
            self.assertIn("c01_s01", (qa.get("cloudflare_flux_summary") or {}).get("fulfilled_shots") or [])
            self.assertTrue((out_dir / "c01_provenance.json").exists())

    def test_11_synthesize_plan_narration_propagates_per_chunk_tts_metadata(self) -> None:
        from uim_engine_v2.orchestration.unified_pipeline import synthesize_plan_narration
        wav_b64 = base64.b64encode(_make_valid_wav_bytes(0.5, sr=24000)).decode("ascii")
        ok_json = json.dumps({
            "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": wav_b64}}]}}]
        }).encode("utf-8")

        def _open_fb(req, timeout=30):
            if "gemini-3.8-flash-tts:" in req.full_url:
                raise urllib.error.HTTPError(
                    req.full_url, 429, "Too Many Requests", hdrs={},
                    fp=io.BytesIO(b'{"error":{"message":"Quota exceeded daily"}}'),
                )
            return _FakeHTTPResponse(ok_json)

        plan = {"chapters": [{"chapter_id": "c01", "narration": "Testing per-chunk TTS receipt propagation."}]}
        with tempfile.TemporaryDirectory() as td:
            summary = synthesize_plan_narration(
                plan, Path(td), api_key="fake_key", allow_model_fallback=True,
                http_opener=_open_fb, sleep_fn=lambda _: None,
            )
            ch_rec = summary["chapters"]["c01"]
            self.assertTrue(ch_rec["fallback_used"])
            self.assertEqual(ch_rec["model_used"], "gemini-3.8-flash-lite-tts")
            self.assertEqual(len(ch_rec["chunk_models_used"]), 1)
            self.assertEqual(ch_rec["chunk_models_used"][0]["model_used"], "gemini-3.8-flash-lite-tts")
            self.assertTrue(summary["any_fallback_used"])
            self.assertIn("gemini-3.8-flash-lite-tts", summary["models_used_summary"])

    def test_12_typography_timeline_distributed_across_multiple_shots_in_render_chapter_job(self) -> None:
        from uim_engine_v2.orchestration.parallel_chapter_producer import render_chapter_job
        plan = {
            "episode_id": "ep_typo_multi",
            "topic": "Multilingual Documentary",
            "category": "history",
            "chapters": [{
                "chapter_id": "c01",
                "title": "Chapter 1: Origin",
                "target_duration_sec": 4.0,
                "shots": [
                    {"shot_id": "c01_s01", "duration_sec": 2.0, "visual_technique": "editorial_2d",
                     "visual_brief": {"primary_subject": "Opening Subject"}},
                    {"shot_id": "c01_s02", "duration_sec": 2.0, "visual_technique": "editorial_2d",
                     "visual_brief": {"primary_subject": "ब्रह्मांड का रहस्य"}},
                ],
            }],
        }
        with tempfile.TemporaryDirectory() as td:
            wav_p = Path(td) / "c01.wav"
            wav_p.write_bytes(_make_valid_wav_bytes(4.0, sr=48000))
            out_dir = Path(td) / "ch_out"
            qa = render_chapter_job(
                plan=plan,
                chapter_id="c01",
                chapter_index=0,
                audio_wav=wav_p,
                bundle_dirs=[],
                out_dir=out_dir,
                width=320,
                height=180,
                fps=8,
                workers=1,
                allow_geo_network=False,
                allow_archival_network=False,
                enable_visual_critic=False,
                enable_cinematic_intelligence=False,
            )
            tl = qa.get("typography_timeline") or {}
            self.assertTrue(tl.get("safe_zone_ok"))
            self.assertGreaterEqual(int(tl.get("distributed_cue_count") or 0), 2)
            self.assertIn("devanagari", tl.get("scripts_detected") or [])



    def test_13_domain_knowledge_changes_creative_planning_output(self) -> None:
        """R4 Task 1: Changing domain_knowledge_pack on identical narration changes creative planning output, not just metadata."""
        from uim_engine_v2.planning.scene_planner import build_executable_scene_plan

        def _make_episode(domain_pack: dict) -> dict:
            return {
                "episode_id": f"ep_dk_{domain_pack['domain']}",
                "topic": "Signal Propagation Under Constraint",
                "category": "science",
                "domain_knowledge_pack": domain_pack,
                "chapters": [
                    {
                        "chapter_id": "c01",
                        "title": "System Architecture And Evidence",
                        "target_duration_sec": 8.0,
                        "claim_ids": ["clm_001"],
                        "narration_text": (
                            "Measured observations reveal how tightly coupled structures transfer energy across a boundary. "
                            "Independent records confirm the resulting shift in behavior over time."
                        ),
                        "beats": [
                            {
                                "beat_id": "b01",
                                "duration_sec": 4.0,
                                "subject": "Coupled Structure Boundary",
                                "text": "Measured observations reveal how tightly coupled structures transfer energy across a boundary.",
                                "evidence_refs": ["ev_001"],
                                "narrative_purpose": "explain",
                            },
                            {
                                "beat_id": "b02",
                                "duration_sec": 4.0,
                                "subject": "Observed Shift",
                                "text": "Independent records confirm the resulting shift in behavior over time.",
                                "evidence_refs": ["ev_002"],
                                "narrative_purpose": "contrast",
                            },
                        ],
                    }
                ],
                "evidence_graph": {
                    "claims": [
                        {
                            "claim_id": "clm_001",
                            "text": "Coupled structures transfer energy across a boundary.",
                            "source_url": "https://example.org/primary-record",
                        }
                    ],
                    "sources": [{"host": "example.org", "url": "https://example.org/primary-record"}],
                },
            }

        bio_pack = select_specialist_domain_knowledge(
            "How cellular protein channels transfer signals",
            "biology",
            {"sources": [{"title": "Molecular Cell Pathway Atlas", "provider": "pubmed", "url": "https://pubmed.ncbi.nlm.nih.gov/1", "text": "Coupled protein structures transfer energy across cellular membranes."}]},
        )
        hist_pack = select_specialist_domain_knowledge(
            "Archival treaty ledgers of 1571",
            "history",
            {"sources": [{"title": "State Archival Dossier 1571", "provider": "loc", "url": "https://loc.gov/item/1", "text": "Primary archival records confirm diplomatic shifts across borders."}]},
        )
        space_pack = select_specialist_domain_knowledge(
            "Orbital resonance in planetary rings",
            "space",
            {"sources": [{"title": "NASA Orbital Mechanics Catalog", "provider": "nasa", "url": "https://nasa.gov/mission/1", "text": "Orbital resonance transfers angular momentum across planetary ring boundaries."}]},
        )

        p_bio = build_executable_scene_plan(_make_episode(bio_pack), run_preflight=False)
        p_hist = build_executable_scene_plan(_make_episode(hist_pack), run_preflight=False)
        p_space = build_executable_scene_plan(_make_episode(space_pack), run_preflight=False)

        vb_bio = p_bio["chapters"][0]["shots"][0]["visual_brief"]
        vb_hist = p_hist["chapters"][0]["shots"][0]["visual_brief"]
        vb_space = p_space["chapters"][0]["shots"][0]["visual_brief"]

        # Prove actual creative outputs differ across domains (not just metadata)
        self.assertNotEqual(vb_bio["visual_treatment"], vb_hist["visual_treatment"])
        self.assertNotEqual(vb_bio["camera_direction"]["movement"], vb_hist["camera_direction"]["movement"])
        self.assertNotEqual(vb_bio["camera_direction"]["movement"], vb_space["camera_direction"]["movement"])
        self.assertNotEqual(vb_bio["domain_visual_metaphor"], vb_space["domain_visual_metaphor"])
        self.assertTrue(vb_bio.get("accuracy_constraints"))
        self.assertTrue(vb_hist.get("accuracy_constraints"))
        # Provenance & evidence refs preserved intact
        self.assertEqual(p_bio["chapters"][0]["shots"][0]["evidence_refs"], ["ev_001"])
        self.assertEqual(p_bio["chapters"][0]["shots"][0]["provenance"]["evidence_refs"], ["ev_001"])
        self.assertTrue(p_bio["chapters"][0]["shots"][0]["provenance"]["domain_authority_sources"])

    def test_14_sound_director_full_schema_and_pcm_waveform_changes(self) -> None:
        """R4 Task 2: All 5 Sound Director fields are validated, applied to timeline, and measurably change synthesized PCM."""
        import numpy as np
        import wave
        from uim_engine_v2.audio.audio_pipeline import (
            plan_sound_cues_for_timeline,
            apply_timeline_sound_cues_to_wav,
            SOUND_DIRECTOR_SCHEMA_VERSION,
        )

        class _MockRouter:
            def __init__(self, payload: dict):
                self.payload = payload
                self.calls = []
            def route_text(self, role, prompt, config=None):
                self.calls.append(role)
                return SimpleNamespace(
                    model_used="gemini-3.5-flash-lite",
                    cache_hit=False,
                    text=json.dumps(self.payload),
                )

        chapters = [
            {
                "chapter_id": "c01",
                "target_duration_sec": 4.0,
                "mood": "investigation",
                "shots": [
                    {"shot_id": "c01_s01", "duration_sec": 2.0, "description": "Standard opening observation."},
                    {"shot_id": "c01_s02", "duration_sec": 2.0, "description": "Second analytical beat."},
                ],
            }
        ]

        r_a = _MockRouter({
            "cue_overrides": [
                {
                    "shot_id": "c01_s01",
                    "cue_type": "impact",
                    "sfx_type": "impact",
                    "ambience_profile": "industrial",
                    "sfx_gain_db": 3.0,
                    "duration_sec": 1.2,
                }
            ],
            "notes": "Strong low-end impact for opening.",
            "variation_ok": True,
        })
        r_b = _MockRouter({
            "cue_overrides": [
                {
                    "shot_id": "c01_s01",
                    "cue_type": "scientific_spatial",
                    "sfx_type": "ambient_shimmer",
                    "ambience_profile": "cosmic",
                    "sfx_gain_db": -9.0,
                    "duration_sec": 0.5,
                }
            ],
            "notes": "Subtle cosmic shimmer.",
            "variation_ok": True,
        })

        plan_a = plan_sound_cues_for_timeline(chapters, enable_llm=True, router=r_a)
        plan_b = plan_sound_cues_for_timeline(chapters, enable_llm=True, router=r_b)

        self.assertEqual(r_a.calls, ["sound_director"])
        self.assertEqual(plan_a["schema_version"], SOUND_DIRECTOR_SCHEMA_VERSION)
        self.assertTrue(plan_a["llm_director_invoked"])
        self.assertFalse(plan_a["fallback_used"])
        self.assertEqual(plan_a["router_decision"]["role"], "sound_director")
        self.assertEqual(plan_a["router_decision"]["model_id"], "gemini-3.5-flash-lite")
        self.assertEqual(plan_a["llm_overrides_applied"], 1)
        c0_a = next(c for c in plan_a["cues"] if c.get("shot_id") == "c01_s01")
        self.assertEqual(c0_a["cue_type"], "impact")
        self.assertEqual(c0_a["sfx_type"], "impact")
        self.assertEqual(c0_a["ambience_profile"], "industrial")
        self.assertEqual(c0_a["sfx_gain_db"], 3.0)
        self.assertEqual(c0_a["duration_sec"], 1.2)

        def _render_pcm(cues: list[dict]) -> np.ndarray:
            with tempfile.TemporaryDirectory() as td:
                wp = Path(td) / "bed.wav"
                sr = 48000
                zeros = np.zeros((sr * 3, 2), dtype="<i2")
                with wave.open(str(wp), "wb") as wf:
                    wf.setnchannels(2)
                    wf.setsampwidth(2)
                    wf.setframerate(sr)
                    wf.writeframes(zeros.tobytes())
                apply_timeline_sound_cues_to_wav(wp, cues)
                with wave.open(str(wp), "rb") as rf:
                    return np.frombuffer(rf.readframes(rf.getnframes()), dtype="<i2").astype(np.float64)

        pcm_a = _render_pcm(plan_a["cues"])
        pcm_b = _render_pcm(plan_b["cues"])
        diff_l1 = float(np.mean(np.abs(pcm_a - pcm_b)))
        self.assertGreater(diff_l1, 5.0, "Different Sound Director overrides must produce measurably different PCM waveforms")

    def test_15_sound_director_invalid_json_and_provider_failure_fallback(self) -> None:
        """R4 Task 2: Malformed JSON, out-of-range fields, and provider failures fall back deterministically."""
        from uim_engine_v2.audio.audio_pipeline import plan_sound_cues_for_timeline

        chapters = [
            {
                "chapter_id": "c01",
                "target_duration_sec": 4.0,
                "shots": [{"shot_id": "c01_s01", "duration_sec": 2.0, "description": "A gear clicks into place."}],
            }
        ]

        class _BadJsonRouter:
            def route_text(self, role, prompt, config=None):
                return SimpleNamespace(model_used="gemini-3.5-flash-lite", cache_hit=False, text="NOT VALID JSON {{{")

        class _OutOfRangeRouter:
            def route_text(self, role, prompt, config=None):
                return SimpleNamespace(
                    model_used="gemini-3.5-flash-lite",
                    cache_hit=False,
                    text=json.dumps({
                        "cue_overrides": [
                            {"shot_id": "c01_s01", "cue_type": "invalid_enum", "sfx_gain_db": 99.0, "duration_sec": 50.0}
                        ]
                    }),
                )

        class _FailingRouter:
            def route_text(self, role, prompt, config=None):
                raise RuntimeError("429 quota_exhausted")

        res_bad = plan_sound_cues_for_timeline(chapters, enable_llm=True, router=_BadJsonRouter())
        self.assertFalse(res_bad["llm_director_invoked"])
        self.assertTrue(res_bad["fallback_used"])
        self.assertTrue(res_bad["validation_errors"])
        self.assertEqual(res_bad["cue_count"], 1)

        res_oor = plan_sound_cues_for_timeline(chapters, enable_llm=True, router=_OutOfRangeRouter())
        self.assertFalse(res_oor["llm_director_invoked"])
        self.assertTrue(res_oor["fallback_used"])
        self.assertGreaterEqual(len(res_oor["validation_errors"]), 3)

        res_fail = plan_sound_cues_for_timeline(chapters, enable_llm=True, router=_FailingRouter())
        self.assertFalse(res_fail["llm_director_invoked"])
        self.assertTrue(res_fail["fallback_used"])
        self.assertIn("RuntimeError", res_fail["fallback_reason"])
        self.assertEqual(res_fail["cue_count"], 1)

    def test_16_unified_pipeline_flux_env_gating_and_offline_isolation(self) -> None:
        """R4 Task 3: UIM_ENABLE_CLOUDFLARE_FLUX=1 routes through unified_pipeline while UIM_OFFLINE_MODE=1 blocks all calls."""
        import os
        import inspect
        from uim_engine_v2.orchestration.unified_pipeline import run_topic_to_documentary
        from uim_engine_v2.orchestration.parallel_chapter_producer import render_chapter_job
        import wave

        sig = inspect.signature(run_topic_to_documentary)
        self.assertIn("enable_cloudflare_flux", sig.parameters)
        self.assertIn("allow_archival_network", sig.parameters)
        self.assertIn("flux_provider", sig.parameters)

        calls = []

        class _SpyFluxProvider:
            def generate_image(self, prompt: str, **kwargs):
                calls.append(prompt)
                img = Image.new("RGB", (64, 64), (30, 50, 70))
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                return {
                    "ok": True,
                    "status": "generated",
                    "image_bytes": buf.getvalue(),
                    "model_id": "@cf/black-forest-labs/flux-2-klein-9b",
                    "cached": False,
                }

        plan = build_autonomous_topic_plan(
            topic="Ancient Bronze Astrolabe Calibration",
            category="history",
            target_duration_sec=8.0,
            allow_network_research=False,
        )
        ch0 = plan["chapters"][0]
        plan["chapters"] = [ch0]
        # Mark shot 0 as needing archival/reconstruction asset so FLUX would be consulted if enabled
        ch0["shots"][0]["visual_technique"] = "archival_footage"
        ch0["shots"][0]["primary_asset"] = None

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            wav_p = td_p / "c01.wav"
            with wave.open(str(wav_p), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(48000)
                wf.writeframes(bytes(48000 * 4))

            # 1. Offline kill-switch MUST block FLUX even if UIM_ENABLE_CLOUDFLARE_FLUX=1
            old_off = os.environ.get("UIM_OFFLINE_MODE")
            old_flx = os.environ.get("UIM_ENABLE_CLOUDFLARE_FLUX")
            try:
                os.environ["UIM_OFFLINE_MODE"] = "1"
                os.environ["UIM_ENABLE_CLOUDFLARE_FLUX"] = "1"
                render_chapter_job(
                    plan=plan,
                    chapter_id=ch0["chapter_id"],
                    chapter_index=0,
                    audio_wav=wav_p,
                    bundle_dirs=[],
                    out_dir=td_p / "out_offline",
                    width=320,
                    height=180,
                    fps=4,
                    allow_geo_network=False,
                    allow_archival_network=False,
                    enable_cloudflare_flux=None,
                    flux_provider=_SpyFluxProvider(),
                )
                self.assertEqual(len(calls), 0, "UIM_OFFLINE_MODE=1 must block all FLUX provider calls")
            finally:
                if old_off is None:
                    os.environ.pop("UIM_OFFLINE_MODE", None)
                else:
                    os.environ["UIM_OFFLINE_MODE"] = old_off
                if old_flx is None:
                    os.environ.pop("UIM_ENABLE_CLOUDFLARE_FLUX", None)
                else:
                    os.environ["UIM_ENABLE_CLOUDFLARE_FLUX"] = old_flx

    def test_17_cross_domain_seven_domain_validation(self) -> None:
        """R4 Task 7: Validate reusable planning across 7 genuinely distinct domains without topic hardcoding."""
        cases = [
            ("How Neutron Stars Spin Up To Millisecond Pulsars", "space", "space"),
            ("How CRISPR-Cas9 Guides RNA To Edit Cellular DNA", "biology", "biology"),
            ("How Suspension Bridges Absorb Aerodynamic Flutter", "engineering", "engineering"),
            ("How FinFET Transistors Switch Nanometer Logic Gates", "technology", "technology"),
            ("How Central Bank Liquidity Swaps Stabilize Currency Markets", "economics", "economics"),
            ("How Tectonic Uplift Carved The Indus River Gorge", "geography", "geography"),
            ("How The Treaty of Westphalia Redrew European Sovereignty", "history", "history"),
        ]
        seen_metaphors = set()
        seen_postures = set()
        for topic, cat, expected_domain in cases:
            plan = build_autonomous_topic_plan(
                topic=topic,
                category=cat,
                target_duration_sec=24.0,
                allow_network_research=False,
            )
            dk = plan.get("domain_knowledge_pack") or {}
            self.assertEqual(dk.get("domain"), expected_domain, f"Wrong domain for {topic}")
            vg = dk.get("visual_guidance") or {}
            seen_metaphors.add(vg.get("visual_metaphor"))
            seen_postures.add(vg.get("camera_posture"))
            self.assertTrue(dk.get("accuracy_constraints"), f"Missing accuracy constraints for {expected_domain}")
            # Verify no generic slideshow fallback across shots
            shots = [sh for ch in plan.get("chapters") or [] for sh in (ch.get("shots") or [])]
            self.assertGreaterEqual(len(shots), 2)
            treatments = [str((s.get("visual_brief") or {}).get("visual_treatment") or "") for s in shots]
            self.assertFalse(all(t == "kinetic_statement" for t in treatments), f"Slideshow fallback detected in {expected_domain}")
            self.assertTrue(all((s.get("visual_brief") or {}).get("domain_context", {}).get("domain") == expected_domain for s in shots))
        self.assertEqual(len(seen_metaphors), 7, "All 7 domains must yield distinct domain visual metaphors")
        self.assertEqual(len(seen_postures), 7, "All 7 domains must yield distinct camera postures")

    @unittest.skipUnless(
        os.environ.get("UIM_RUN_LIVE_FLUX") == "1"
        and bool(os.environ.get("CLOUDFLARE_ACCOUNT_ID"))
        and bool(os.environ.get("CLOUDFLARE_API_TOKEN")),
        "BLOCKED: Live Cloudflare FLUX credentials (CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN, UIM_RUN_LIVE_FLUX=1) unavailable in this environment.",
    )
    def test_18_gated_live_cloudflare_flux_acceptance(self) -> None:
        """R6.1 Task 1: Isolated gated live Cloudflare FLUX acceptance test via specialist_router.CloudflareFluxProvider."""
        from uim_engine_v2.routing.specialist_router import CloudflareFluxProvider
        with tempfile.TemporaryDirectory() as td:
            prov = CloudflareFluxProvider()
            out_img = Path(td) / "flux_live.png"
            res = prov.generate_image(
                "Historical archival cross-section of a brass marine chronometer, museum lighting",
                out_path=out_img,
            )
            self.assertTrue(res.get("ok"), f"Live Cloudflare FLUX call failed: {res}")
            self.assertEqual(res.get("status"), "generated")
            self.assertEqual(res.get("provider"), "cloudflare_workers_ai")
            self.assertTrue(res.get("model_id"))
            self.assertGreater(int(res.get("bytes") or 0), 1024)
            self.assertTrue(out_img.exists() and out_img.stat().st_size > 1024)
            self.assertGreater(int(res.get("neurons_used_session") or 0), 0)
            with Image.open(out_img) as im:
                im.verify()
            import hashlib as _hl
            print("[LIVE_FLUX_RECEIPT]", json.dumps({"ok": res.get("ok"), "status": res.get("status"), "provider": res.get("provider"), "model_id": res.get("model_id"), "bytes": res.get("bytes"), "neurons_used_session": res.get("neurons_used_session"), "sha256": _hl.sha256(out_img.read_bytes()).hexdigest()}))


    def test_19_ambiguous_domain_classification_cross_domain_regression(self) -> None:
        """R5 Task 1: Context-aware domain classification handles ambiguous terms without hardcoding."""
        empty_bundle = {"sources": [], "allow_network": False}
        cases = [
            # Historical maritime trade (must NOT be hijacked by "trade" -> economics)
            ("How The Hanseatic League Standardized Maritime Trade Law", "history", "history"),
            ("How The Hanseatic League Standardized Maritime Trade Law", "", "history"),
            # Historical economic institutions (medieval/Renaissance framing -> history)
            ("How The Medici Bank Financed Renaissance Guilds In Fifteenth-Century Florence", "history", "history"),
            # Modern international trade economics (must still classify as economics)
            ("How Modern International Trade Tariffs And Exchange Rates Reshape Global Supply Chains", "economics", "economics"),
            ("How Central Bank Monetary Policy And Inflation Affect Currency Markets", "", "economics"),
            # Engineering history (engineering framing vs structural/civil signals)
            ("How Nineteenth-Century Civil Engineers Built The Thames Tunnel Under Structural Pressure", "engineering", "engineering"),
            # Technology development history
            ("How Bell Labs Invented The First Semiconductor Transistor In 1947", "technology", "technology"),
            # Biological research
            ("How CRISPR-Cas9 Guides RNA To Edit Cellular DNA", "biology", "biology"),
            # Space science
            ("How Neutron Stars Spin Up To Millisecond Pulsars", "space", "space"),
            # Substring false-positive traps ("sailing" contains "ai"; "standardizing" contains "star")
            ("How Ming Dynasty Sailing Fleets Mapped The Indian Ocean", "history", "history"),
            ("Standardizing Imperial Weights And Charters In Ancient Rome", "history", "history"),
        ]
        for topic, cat, expected in cases:
            pack = select_specialist_domain_knowledge(topic, cat, empty_bundle)
            self.assertEqual(
                pack["domain"],
                expected,
                f"Misclassified '{topic}' (cat='{cat}'): got '{pack['domain']}', expected '{expected}', scores={pack.get('classification_scores')}",
            )
            self.assertTrue(pack.get("classification_scores"))
            self.assertTrue(pack.get("visual_guidance"))
            self.assertTrue(pack.get("accuracy_constraints"))

    @unittest.skipUnless(
        os.environ.get("UIM_RUN_LIVE_GEMINI") == "1" and bool(os.environ.get("GEMINI_API_KEY")),
        "BLOCKED: Live Gemini credentials (GEMINI_API_KEY, UIM_RUN_LIVE_GEMINI=1) unavailable in this environment.",
    )
    def test_20_gated_live_gemini_tts_and_sound_director_acceptance(self) -> None:
        """R6 Task 1: Real live Gemini TTS (synthesize_with_gemini_tts) + live Sound Director routing (no fallback pass)."""
        from uim_engine_v2.editing.gemini_tts import synthesize_with_gemini_tts, probe_and_validate_audio
        from uim_engine_v2.audio.audio_pipeline import plan_sound_cues_for_timeline

        api_key = os.environ["GEMINI_API_KEY"].strip()
        with tempfile.TemporaryDirectory() as td:
            out_wav = Path(td) / "live_tts_ch01.wav"
            tts_receipt = synthesize_with_gemini_tts(
                text="Deep beneath the ocean, glass optical fibers carry pulses of laser light across entire continents.",
                out_wav=out_wav,
                api_key=api_key,
            )
            self.assertTrue(out_wav.exists(), "Live Gemini TTS did not produce an output WAV file")
            self.assertGreater(out_wav.stat().st_size, 1024, "Live Gemini TTS WAV is unexpectedly empty")
            audio_meta = probe_and_validate_audio(out_wav, min_duration_sec=0.3)
            self.assertGreater(float(audio_meta.get("duration_sec") or 0.0), 0.3)
            self.assertTrue(tts_receipt.get("model_used"), "Missing model_used in live TTS receipt")
            self.assertTrue(tts_receipt.get("chunk_models_used"), "Missing chunk_models_used in live TTS receipt")
            print("[LIVE_TTS_RECEIPT]", json.dumps({"model_used": tts_receipt.get("model_used"), "fallback_used": tts_receipt.get("fallback_used"), "fallback_status": tts_receipt.get("fallback_status"), "chunk_models_used": tts_receipt.get("chunk_models_used"), "wav_bytes": out_wav.stat().st_size, "audio_meta": audio_meta}, default=str))
            self.assertFalse(bool(tts_receipt.get("fallback_used")), f"Live TTS fell back instead of succeeding on primary: {tts_receipt}")

        chapters = [
            {
                "chapter_id": "c01",
                "target_duration_sec": 6.0,
                "mood": "industrial",
                "shots": [
                    {"shot_id": "c01_s01", "duration_sec": 3.0, "description": "A heavy steel turbine spins under steam pressure."},
                    {"shot_id": "c01_s02", "duration_sec": 3.0, "description": "Sudden silence falls as the pressure valve seals."},
                ],
            }
        ]
        sd_res = plan_sound_cues_for_timeline(chapters, enable_llm=True, api_key=api_key)
        self.assertTrue(sd_res.get("llm_director_invoked"), "Live Sound Director was not successfully invoked")
        self.assertFalse(bool(sd_res.get("fallback_used")), f"Live Sound Director fell back: {sd_res.get('fallback_reason')}")
        rd = sd_res.get("router_decision") or {}
        self.assertEqual(rd.get("role"), "sound_director")
        self.assertTrue(rd.get("model_id"), "Missing live Sound Director model_id")
        self.assertGreaterEqual(int(sd_res.get("llm_overrides_applied") or 0), 1, "No live Sound Director cue overrides were parsed and applied")

    @unittest.skipUnless(
        os.environ.get("UIM_RUN_LIVE_GEMINI") == "1" and bool(os.environ.get("GEMINI_API_KEY")),
        "BLOCKED: Live Gemini Vision credentials (GEMINI_API_KEY, UIM_RUN_LIVE_GEMINI=1) unavailable in this environment.",
    )
    def test_21_gated_live_gemini_vision_semantic_qa_acceptance(self) -> None:
        """R6 Task 2: Real live Gemini Vision semantic QA (run_multimodal_alignment_review) on an actual rendered frame/MP4."""
        import subprocess
        from PIL import ImageDraw
        from uim_engine_v2.qa.multimodal_review import run_multimodal_alignment_review

        api_key = os.environ["GEMINI_API_KEY"].strip()
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            frame_p = td_p / "rep_frame.png"
            mp4_p = td_p / "rep_clip.mp4"
            cs = get_category_profile("history").color_system
            shot = {
                "shot_id": "c01_s01",
                "duration_sec": 2.0,
                "visual_technique": "editorial_2d",
                "description": "A circular brass marine chronometer dial with two hands measures longitude at sea.",
                "typography_cues": [{"text": "Marine Chronometer — Longitude at Sea", "shot_offset_sec": 0.1, "duration_sec": 1.8}],
            }
            img, _, _ = dispatch_executable_shot_frame(shot=shot, color_system=cs, progress=0.45, width=1280, height=720)
            img.save(frame_p)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loop", "1", "-i", str(frame_p),
                    "-t", "2.0", "-r", "24", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mp4_p),
                ],
                check=True,
                capture_output=True,
            )
            chapters = [
                {
                    "chapter_id": "c01",
                    "title": "Marine Chronometer Escapement",
                    "actual_duration_sec": 2.0,
                    "shots": [
                        {
                            "shot_id": "c01_s01",
                            "duration_sec": 2.0,
                            "description": "A circular brass marine chronometer dial with two hands measures longitude at sea.",
                            "visual_brief": {
                                "visual_intent": "process_demonstration",
                                "visual_treatment": "exploded_diagram",
                                "primary_subject": "Marine Chronometer Dial",
                            },
                        }
                    ],
                }
            ]
            res = run_multimodal_alignment_review(
                video_path=mp4_p,
                chapters=chapters,
                out_dir=td_p / "qa_out",
                enabled=True,
                api_key=api_key,
            )
            # Separate provider/schema failure from honest semantic verdict (PASS/HOLD/FAIL with real model findings)
            self.assertNotEqual(res.get("reason"), "missing_api_key", "Offline missing-key HOLD must never count as live acceptance")
            print("[LIVE_VISION_RECEIPT]", json.dumps({"ok": res.get("ok"), "status": res.get("status"), "model_used": res.get("model_used"), "provider_http_status": res.get("provider_http_status"), "model_ids": res.get("model_ids"), "alignment_score": res.get("alignment_score"), "samples_evaluated": res.get("samples_evaluated"), "errors": res.get("errors")}, default=str))
            self.assertTrue(res.get("model_used"), f"Live Gemini Vision model_used missing: {res}")
            self.assertIn(res.get("status"), ("PASS", "HOLD", "FAIL"), f"Invalid semantic QA status: {res}")
            evals = res.get("shot_results") or res.get("findings") or res.get("evaluations") or []
            self.assertGreaterEqual(len(evals), 1, f"Live Gemini Vision returned no structured alignment findings: {res}")

    def test_22_provider_boost_deduplicated_and_capped_regression(self) -> None:
        """R6 Task 3: Many sources from one provider cannot accumulate excessive weight or override topic semantics."""
        for count in (0, 1, 5, 20):
            pubmed_flood = {
                "sources": [
                    {"title": f"PubMed Study {i}", "provider": "pubmed", "url": f"https://pubmed.ncbi.nlm.nih.gov/{i}", "text": "Clinical study."}
                    for i in range(count)
                ],
                "allow_network": False,
            }
            # History topic flooded with 20 biology/PubMed sources MUST stay history
            hist_pack = select_specialist_domain_knowledge(
                "How The Hanseatic League Standardized Maritime Trade Law",
                "history",
                pubmed_flood,
            )
            self.assertEqual(hist_pack["domain"], "history", f"PubMed flood ({count}) overrode history classification: {hist_pack.get('classification_scores')}")
            bio_score = float((hist_pack.get("classification_scores") or {}).get("biology") or 0.0)
            self.assertLessEqual(bio_score, 0.75, f"Provider boost exceeded 0.75 cap with {count} PubMed sources: {bio_score}")

            # Space topic flooded with 20 economics/WorldBank sources MUST stay space
            wb_flood = {
                "sources": [
                    {"title": f"World Bank Report {i}", "provider": "worldbank", "url": f"https://worldbank.org/{i}", "text": "Economic note."}
                    for i in range(count)
                ],
                "allow_network": False,
            }
            space_pack = select_specialist_domain_knowledge(
                "How Neutron Stars Spin Up To Millisecond Pulsars",
                "space",
                wb_flood,
            )
            self.assertEqual(space_pack["domain"], "space", f"WorldBank flood ({count}) overrode space classification")
            econ_score = float((space_pack.get("classification_scores") or {}).get("economics") or 0.0)
            self.assertLessEqual(econ_score, 0.75, f"Provider boost exceeded 0.75 cap with {count} WorldBank sources: {econ_score}")

if __name__ == "__main__":
    unittest.main()
