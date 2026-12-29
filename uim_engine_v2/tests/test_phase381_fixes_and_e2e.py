"""Phase 3.8.1 regression tests: RGBA compositing, API key header security, QA strictness, universal pipeline."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from uim_engine_v2.editing.universal_renderers import _build_atmospheric_stage, render_universal_frame
from uim_engine_v2.qa import evaluate_documentary_quality_gates
from uim_engine_v2.routing.live_model_probe import _scrub_secret, build_probe_request


class TestPhase381Fixes(unittest.TestCase):
    def test_atmospheric_stage_diagonal_band_stays_subtle(self) -> None:
        mood = (7, 9, 15)
        hook = (56, 189, 248)
        stage_rgba = _build_atmospheric_stage(640, 360, mood, hook, progress=0.5, band_alpha=18)
        self.assertEqual(stage_rgba.mode, "RGBA")
        arr = np.asarray(stage_rgba.convert("RGB"), dtype=np.float32)
        # Base blue channel is 15; with ~7% alpha (18/255) over cyan (248), peak blue must stay << 60!
        # (Before the fix, ImageDraw overwrote alpha and produced opaque blue=248!)
        max_blue = float(arr[:, :, 2].max())
        self.assertLess(max_blue, 50.0, f"Diagonal band is too bright/opaque (max_blue={max_blue})")
        self.assertGreater(max_blue, float(mood[2]) + 4.0, "Diagonal band should still be subtly visible")

        # Full render stays clean and subtle across RGB conversion
        frame = render_universal_frame(
            renderer="cosmic_diagram",
            spec={"eyebrow": "L2 ORBIT", "title": "JAMES WEBB"},
            color_system={"mood_60": "#07090F", "subject_30": "#EBF0F7", "hook_10": "#38BDF8"},
            progress=0.5,
            width=640,
            height=360,
        )
        self.assertEqual(frame.mode, "RGB")

    def test_api_key_never_in_url_and_scrubbed(self) -> None:
        fake_key = "TEST_FAKE_KEY_987654321"
        req = build_probe_request("gemini-3.5-flash-lite", fake_key)
        self.assertNotIn(fake_key, req.full_url, "API key must NEVER appear in URL query params")
        self.assertNotIn("key=", req.full_url)
        # Python urllib stores header names capitalized as X-goog-api-key
        hdr_val = req.get_header("X-goog-api-key")
        self.assertEqual(hdr_val, fake_key)
        self.assertNotIn(fake_key, _scrub_secret(f"err {fake_key} end", fake_key))

    def test_qa_gates_block_production_ready_on_failures(self) -> None:
        # Silent audio MUST fail audio_quality and production_ready
        q_silent = evaluate_documentary_quality_gates(
            "ep_s",
            chapter_count=2,
            has_distinct_narrative_roles=True,
            provenance_complete=True,
            all_sources_attributed=True,
            visual_relevance_ratio=1.0,
            contact_sheet_inspected=True,
            visual_art_director_passed=True,
            loudness_lufs=None,
            true_peak_dbtp=None,
            av_drift_sec=0.01,
            mp4_exists=True,
            mp4_sha256="abc",
            is_live_production_render=True,
        )
        self.assertFalse(q_silent.production_ready)

        # Uninspected contact sheet MUST fail visual_quality and production_ready
        q_uninspected = evaluate_documentary_quality_gates(
            "ep_v",
            chapter_count=2,
            has_distinct_narrative_roles=True,
            provenance_complete=True,
            all_sources_attributed=True,
            visual_relevance_ratio=1.0,
            contact_sheet_inspected=False,
            visual_art_director_passed=False,
            loudness_lufs=-14.1,
            true_peak_dbtp=-1.3,
            av_drift_sec=0.01,
            mp4_exists=True,
            mp4_sha256="abc",
            is_live_production_render=True,
        )
        self.assertFalse(q_uninspected.production_ready)

        # Unit test run can NEVER set production_ready=True
        q_unit = evaluate_documentary_quality_gates(
            "ep_u",
            chapter_count=2,
            has_distinct_narrative_roles=True,
            provenance_complete=True,
            all_sources_attributed=True,
            visual_relevance_ratio=1.0,
            contact_sheet_inspected=True,
            visual_art_director_passed=True,
            loudness_lufs=-14.1,
            true_peak_dbtp=-1.3,
            av_drift_sec=0.01,
            mp4_exists=True,
            mp4_sha256="abc",
            is_live_production_render=False,
        )
        self.assertFalse(q_unit.production_ready)

    def test_universal_pipeline_and_jwst_spec_have_zero_constantinople(self) -> None:
        root = Path(__file__).resolve().parents[2]
        spec_text = (root / "episodes/jwst_deep_field_90s.json").read_text(encoding="utf-8")
        spec = json.loads(spec_text)
        self.assertEqual(spec["category"], "space_astronomy")
        self.assertEqual(len(spec["chapters"]), 2)
        for banned in ("constantinople", "theodosian", "bosphorus", "golden horn", "1453", "galata"):
            self.assertNotIn(banned, spec_text.lower())


if __name__ == "__main__":
    unittest.main()
