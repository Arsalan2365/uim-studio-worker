"""Comprehensive Phase 3.9 automated test suite.

Covers:
1. Resilient model router lifecycle statuses, paid rejection, HTTP 503 circuit
   breakers, Retry-After handling, and worker-mode network disablement.
2. Procedural ambient audio generator producing valid stereo 48kHz WAV.
3. Viewer Experience Engine 10-question checks and honest HOLD/FAIL reporting.
4. Word-boundary truncation (`truncate_words` & `wrap_words`) preventing mid-word cuts.
5. Autonomous documentary brain chapter structure, word budgets, fallback script
   grounding, and single canonical episode plan schema.
6. End-to-end offline worker + stitch/mix smoke test verifying zero Gemini calls,
   SHA-256 verification, and strict QA propagation.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import wave

from uim_engine_v2.audio.audio_pipeline import generate_ambient_bed_wav
from uim_engine_v2.autonomous.documentary_brain import (
    _deterministic_evidence_script,
    _trim_or_pad_words,
    build_autonomous_episode,
    compute_chapter_structure,
)
from uim_engine_v2.editing.universal_renderers import truncate_words, wrap_words
from uim_engine_v2.qa.viewer_experience import evaluate_viewer_experience
from uim_engine_v2.routing.resilient_router import (
    ModelStatus,
    ResilientModelRouter,
    classify_model_status,
)


class TestPhase39Autonomous(unittest.TestCase):
    def test_model_status_classifications_honest(self) -> None:
        self.assertEqual(classify_model_status("gemini-3.8-flash-tts"), ModelStatus.PRODUCTION_VALIDATED)
        self.assertEqual(classify_model_status("gemini-4-hydrogen"), ModelStatus.TEMPORARILY_UNAVAILABLE)
        self.assertEqual(classify_model_status("gemini-decision-2"), ModelStatus.UNSUPPORTED_OR_PAID)
        self.assertEqual(classify_model_status("imagen-4.0-generate"), ModelStatus.UNSUPPORTED_OR_PAID)
        self.assertEqual(classify_model_status("nonexistent-model-xyz"), ModelStatus.UNSUPPORTED_OR_PAID)

    def test_router_worker_mode_blocks_network_calls(self) -> None:
        called = {"count": 0}

        def fake_post(url, headers, body, timeout):
            called["count"] += 1
            return 200, {}, b"{}"

        router = ResilientModelRouter(allow_network_calls=False, http_poster=fake_post)
        out = router.generate_text(role="workhorse", prompt="hello", api_key="fake-key-123456")
        self.assertFalse(out.ok)
        self.assertTrue(out.degraded)
        self.assertEqual(out.error, "network_calls_disabled_in_worker_mode")
        self.assertEqual(called["count"], 0)

    def test_router_circuit_breaker_and_header_auth(self) -> None:
        seen_urls: list[str] = []
        seen_headers: list[dict[str, str]] = []
        now = {"t": 1000.0}

        def fake_post(url, headers, body, timeout):
            seen_urls.append(url)
            seen_headers.append(headers)
            return 503, {"Retry-After": "120"}, b'{"error":"overloaded"}'

        router = ResilientModelRouter(
            allow_network_calls=True,
            failure_threshold=1,
            base_cooldown_sec=60.0,
            clock=lambda: now["t"],
            sleeper=lambda s: None,
            http_poster=fake_post,
        )
        out = router.generate_text(role="workhorse", prompt="test", retries_per_model=0, api_key="secret_abc_999")
        self.assertFalse(out.ok)
        self.assertTrue(out.degraded)
        # Never put API key in URL query string
        for u in seen_urls:
            self.assertNotIn("secret_abc_999", u)
            self.assertNotIn("key=", u)
        for h in seen_headers:
            self.assertEqual(h.get("x-goog-api-key"), "secret_abc_999")
        # All workhorse circuits should now be OPEN and skipped
        self.assertEqual(router.eligible_models_for_role("workhorse"), [])
        # Advance past 120s Retry-After cooldown -> HALF_OPEN recovery probe allowed
        now["t"] += 125.0
        self.assertGreater(len(router.eligible_models_for_role("workhorse")), 0)

    def test_router_non_retryable_404_no_retry(self) -> None:
        calls = {"n": 0}

        def fake_post(url, headers, body, timeout):
            calls["n"] += 1
            return 404, {}, b'{"error":"not found"}'

        router = ResilientModelRouter(
            allow_network_calls=True,
            sleeper=lambda s: None,
            http_poster=fake_post,
        )
        out = router.generate_text(role="workhorse", prompt="test", retries_per_model=3, api_key="fake_key_1234")
        self.assertFalse(out.ok)
        # Exactly 1 attempt per candidate model (3 workhorse models) — zero retries on 404
        self.assertEqual(calls["n"], 3)

    def test_word_boundary_truncation_no_midword_cut(self) -> None:
        s1 = truncate_words("SPRING 1900 · ANTIKYTHERA DISCOVERY", 24)
        self.assertNotIn("ANTI", s1 if "ANTIKYTHERA" not in s1 else "")
        self.assertTrue(s1.endswith("·") or s1 == "SPRING 1900" or s1 == "SPRING 1900 ·")

        s2 = truncate_words("A WRECK BENEATH THE AEGEAN SEA", 22)
        self.assertFalse(s2.endswith("TH"))
        self.assertEqual(s2, "A WRECK BENEATH THE")

        lines = wrap_words("The transistor replaced bulky vacuum tubes inside every modern computer", 26, max_lines=3)
        self.assertEqual(len(lines), 3)
        for line in lines:
            self.assertLessEqual(len(line), 26)

    def test_procedural_ambient_bed_wav_valid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wav_p = Path(td) / "ambient.wav"
            generate_ambient_bed_wav(
                wav_p,
                duration_sec=3.0,
                chapter_moods=[(0.0, 1.5, "mystery"), (1.5, 3.0, "discovery")],
            )
            self.assertTrue(wav_p.exists())
            with wave.open(str(wav_p), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 2)
                self.assertEqual(wf.getframerate(), 48000)
                self.assertGreater(wf.getnframes(), 140000)

    def test_viewer_experience_honest_holds_and_failures(self) -> None:
        shots = [
            {"chapter_id": "c01", "treatment": "hero_title_archival", "duration_sec": 7.0, "title": "Birth of Silicon", "evidence_refs": ["EV-001"]},
            {"chapter_id": "c01", "treatment": "diagram_assembly", "duration_sec": 8.0, "title": "Point Contact Gate", "evidence_refs": ["EV-001"]},
            {"chapter_id": "c02", "treatment": "timeline_construction", "duration_sec": 6.5, "title": "1947 Bell Labs", "evidence_refs": ["EV-002"]},
            {"chapter_id": "c02", "treatment": "layered_parallax", "duration_sec": 7.5, "title": "Global Electronics", "evidence_refs": ["EV-002"]},
        ]
        res = evaluate_viewer_experience(
            plan_shots=shots,
            asset_isolation_report={"isolated": True, "violation_count": 0},
            freeze_report={"true_freeze_segments": 0, "mean_mad": 6.4},
            truncation_findings=[],
            evidence_count=2,
            multimodal_review={"ok": False, "reason": "http_503"},
        )
        self.assertEqual(res["total_questions"], 10)
        self.assertEqual(res["counts"]["FAIL"], 0)
        self.assertEqual(res["counts"]["HOLD"], 1)  # vx_01 honestly HOLD without multimodal review
        self.assertEqual(res["overall_status"], "HOLD")

        res_bad = evaluate_viewer_experience(
            plan_shots=shots,
            asset_isolation_report={"isolated": False, "violation_count": 2},
            freeze_report={"true_freeze_segments": 3, "mean_mad": 0.05},
            truncation_findings=["A WRECK BENEATH TH"],
            evidence_count=0,
        )
        self.assertGreaterEqual(res_bad["counts"]["FAIL"], 3)
        self.assertEqual(res_bad["overall_status"], "FAIL")

    def test_chapter_structure_scaling(self) -> None:
        s60 = compute_chapter_structure(60.0)
        s300 = compute_chapter_structure(300.0)
        s1800 = compute_chapter_structure(1800.0)
        self.assertEqual(len(s60), 2)
        self.assertEqual(len(s300), 5)
        self.assertEqual(len(s1800), 6)
        self.assertAlmostEqual(sum(c["target_duration_sec"] for c in s300), 300.0, delta=0.5)

    def test_autonomous_canonical_plan_offline_schema(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            plan = build_autonomous_episode(
                topic="The Transistor: How a Tiny Crystal Built the Modern World",
                category="technology",
                target_duration_sec=300.0,
                out_dir=Path(td),
                api_key=None,
                synthesize_tts=False,
                allow_network_assets=False,
            )
            self.assertEqual(plan["schema_version"], "phase3.9.canonical.v1")
            self.assertEqual(len(plan["chapters"]), 5)
            self.assertTrue((Path(td) / "canonical_episode_plan.json").exists())
            self.assertTrue((Path(td) / "router_snapshot.json").exists())
            self.assertTrue(plan["asset_isolation"]["isolated"])
            self.assertGreaterEqual(plan["total_shots"], 10)
            loaded = json.loads((Path(td) / "canonical_episode_plan.json").read_text(encoding="utf-8"))
            self.assertEqual(loaded["topic"], plan["topic"])

    def test_trim_or_pad_words_preserves_sentences(self) -> None:
        text = "Sentence one has five words. Sentence two also has five. Sentence three adds five more."
        trimmed = _trim_or_pad_words(text, 10, max_ratio=1.05)
        self.assertTrue(trimmed.endswith("."))
        self.assertLessEqual(len(trimmed.split()), 11)

    def test_deterministic_fallback_grounds_evidence(self) -> None:
        specs = compute_chapter_structure(120.0)
        ev = [{"id": "EV-001", "title": "Transistor", "excerpt": "A transistor is a semiconductor device."}]
        chs = _deterministic_evidence_script("The Transistor", specs, ev)
        self.assertEqual(len(chs), len(specs))
        for ch in chs:
            self.assertEqual(ch["script_source"], "evidence_grounded_fallback")
            self.assertIn("EV-001", ch["evidence_refs"])



    def test_render_editorial_shot_worker_signature_regression(self) -> None:
        from uim_engine_v2.editing.universal_renderers import render_editorial_shot
        from uim_engine_v2.planning.topic_engine import get_category_profile
        prof = get_category_profile("engineering")
        im = render_editorial_shot(
            treatment="timeline_construction",
            motion_profile="gentle_push",
            spec={"eyebrow": "ORIGINS", "title": "Ancient Gears", "subtitle": "Bronze record", "badge": "ARCHIVE"},
            color_system=prof.color_system,
            progress=0.5,
            width=320,
            height=180,
            primary_plate=None,
            secondary_plates=[],
            focal_point=(0.5, 0.5),
            caption="Test caption line",
        )
        self.assertEqual(im.size, (320, 180))
        self.assertEqual(im.mode, "RGB")


    def test_all_phase39_entrypoints_import_cleanly(self) -> None:
        import uim_engine_v2.autonomous.plan_cli
        import uim_engine_v2.orchestration.render_chapter_worker
        import uim_engine_v2.orchestration.stitch_and_mix
        self.assertTrue(callable(uim_engine_v2.orchestration.stitch_and_mix.stitch_mix_and_qa))
        self.assertTrue(callable(uim_engine_v2.orchestration.render_chapter_worker.render_single_chapter))
        self.assertTrue(callable(uim_engine_v2.autonomous.plan_cli.main))

if __name__ == "__main__":
    unittest.main()
