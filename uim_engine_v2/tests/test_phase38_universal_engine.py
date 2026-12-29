"""Phase 3.8 unit & integration tests: Universal Topic Engine + 60-min architecture."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from uim_engine_v2.editing.universal_renderers import render_universal_frame
from uim_engine_v2.orchestration import (
    EpisodeState,
    build_concat_stitch_command,
    build_final_package_manifest,
    extract_clean_domain,
    load_episode_state,
    run_resumable_chapters,
    save_episode_state,
)
from uim_engine_v2.planning import (
    SUPPORTED_DURATION_TIERS_SEC,
    TOPIC_CATEGORIES,
    plan_duration_allocation,
    plan_topic_documentary,
)
from uim_engine_v2.qa import evaluate_documentary_quality_gates
from uim_engine_v2.routing.live_model_probe import TEXT_PROBE_CANDIDATES
from uim_engine_v2.routing.specialist_router import FORBIDDEN_PAID_MODELS


class TestPhase38UniversalEngine(unittest.TestCase):
    def test_all_eight_topic_categories_are_distinct(self) -> None:
        expected = {
            "science",
            "space_astronomy",
            "history",
            "technology",
            "geography",
            "mystery_investigation",
            "engineering",
            "biography",
        }
        self.assertEqual(set(TOPIC_CATEGORIES.keys()), expected)
        moods = {p.color_system["hook_10"] for p in TOPIC_CATEGORIES.values()}
        self.assertGreaterEqual(len(moods), 7, "Categories must not share one generic accent")
        arcs = {p.narrative_arc for p in TOPIC_CATEGORIES.values()}
        self.assertEqual(len(arcs), 8, "Every category must define its own narrative arc")

    def test_duration_matrix_never_hardcodes_12_chapters(self) -> None:
        counts = {}
        for sec in SUPPORTED_DURATION_TIERS_SEC:
            plan = plan_duration_allocation(sec, category="space_astronomy")
            counts[sec] = plan.chapter_count
            self.assertAlmostEqual(sum(c.target_duration_sec for c in plan.chapters), sec, places=1)
            self.assertTrue(plan.cpu_only_safe, f"Duration {sec}s must stay CPU-only safe")
            self.assertLessEqual(plan.max_chapter_ram_mb, 2048)
        self.assertEqual(counts[30], 1)
        self.assertLess(counts[300], 12)
        self.assertLess(counts[600], 12)
        self.assertEqual(counts[3600], 12)

    def test_topic_blueprint_for_non_constantinople_topics(self) -> None:
        jwst = plan_topic_documentary("James Webb Deep Field", "space_astronomy", 300)
        self.assertEqual(jwst.category, "space_astronomy")
        self.assertIn("nasa.gov", jwst.authoritative_domains)
        self.assertNotIn("Constantinople", json.dumps(jwst.to_dict()))
        eng = plan_topic_documentary("Panama Canal Locks", "engineering", 600)
        self.assertNotEqual(jwst.color_system["hook_10"], eng.color_system["hook_10"])
        self.assertEqual(eng.duration_plan["tier_label"], "mid_doc_10m")

    def test_universal_renderer_distinct_topics_and_motion(self) -> None:
        jwst_bp = plan_topic_documentary("James Webb Deep Field", "space_astronomy", 30)
        spec = {
            "eyebrow": "INFRARED TELESCOPE · L2 ORBIT",
            "title": "JAMES WEBB",
            "subtitle": "1.5 million km from Earth",
            "source_badge": "NASA / ESA / STScI",
        }
        f1 = render_universal_frame(
            renderer="cosmic_diagram",
            spec=spec,
            color_system=jwst_bp.color_system,
            progress=0.1,
            width=640,
            height=360,
            caption="Infrared optics reveal galaxies 13 billion years old.",
        )
        f2 = render_universal_frame(
            renderer="cosmic_diagram",
            spec=spec,
            color_system=jwst_bp.color_system,
            progress=0.85,
            width=640,
            height=360,
            caption="Infrared optics reveal galaxies 13 billion years old.",
        )
        mad = float(np.mean(np.abs(np.asarray(f1, dtype=np.float32) - np.asarray(f2, dtype=np.float32))))
        self.assertEqual(f1.size, (640, 360))
        self.assertGreater(mad, 0.5, "Universal stage must exhibit subtle drift motion")

        # Map with dark pill labels
        geo_bp = plan_topic_documentary("Panama Canal", "geography", 60)
        plate = Image.new("RGB", (640, 360), (185, 165, 130))
        f_map = render_universal_frame(
            renderer="geographic_theater",
            spec={
                "eyebrow": "ISTHMUS OF PANAMA",
                "map_labels": [{"text": "GATUN LAKE", "x": 0.45, "y": 0.45}],
            },
            color_system=geo_bp.color_system,
            progress=0.5,
            width=640,
            height=360,
            raw_plate=plate,
        )
        self.assertEqual(f_map.size, (640, 360))

    def test_resumable_orchestrator_skips_completed_chapters(self) -> None:
        bp = plan_topic_documentary("Voyager Golden Record", "space_astronomy", 600).to_dict()
        state = EpisodeState.from_blueprint("ep_voyager_test", bp)
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "handoff_state.json"
            calls: dict[str, int] = {}

            def worker_fail_on_c03(ch):
                calls[ch.chapter_id] = calls.get(ch.chapter_id, 0) + 1
                if ch.chapter_id == "c03":
                    raise RuntimeError("transient_tts_timeout")
                return {"status": "qa_passed", "mp4_path": f"/tmp/{ch.chapter_id}.mp4"}

            r1 = run_resumable_chapters(
                state, sp, worker_fail_on_c03, max_retries_per_chapter=0, stop_on_failure=True
            )
            self.assertFalse(r1["all_passed"])
            self.assertEqual(r1["failed"], ["c03"])
            self.assertEqual(r1["succeeded"], ["c01", "c02"])

            # Reload from disk and resume — c01 and c02 MUST NOT rerun
            reloaded = load_episode_state(sp)
            calls_after: dict[str, int] = {}

            def worker_ok(ch):
                calls_after[ch.chapter_id] = calls_after.get(ch.chapter_id, 0) + 1
                return {"status": "qa_passed", "mp4_path": f"/tmp/{ch.chapter_id}.mp4"}

            r2 = run_resumable_chapters(reloaded, sp, worker_ok, max_retries_per_chapter=1)
            self.assertTrue(r2["all_passed"])
            self.assertEqual(r2["skipped_already_passed"], ["c01", "c02"])
            self.assertNotIn("c01", calls_after)
            self.assertNotIn("c02", calls_after)

            # Verify deterministic concat command & package manifest
            cmd = build_concat_stitch_command(Path(td) / "concat.txt", Path(td) / "final.mp4")
            self.assertIn("concat", cmd)
            self.assertIn("copy", cmd)
            qa = evaluate_documentary_quality_gates(
                "ep_voyager_test",
                chapter_count=len(reloaded.chapters),
                has_distinct_narrative_roles=True,
                provenance_complete=True,
                all_sources_attributed=True,
                visual_relevance_ratio=0.95,
                contact_sheet_inspected=False,
                visual_art_director_passed=False,
                loudness_lufs=-14.1,
                true_peak_dbtp=-1.3,
                av_drift_sec=0.02,
                mp4_exists=False,
                is_live_production_render=False,
            )
            self.assertFalse(qa.production_ready)
            pkg = build_final_package_manifest(reloaded, qa.to_dict())
            self.assertEqual(pkg["chapters_passed"], len(reloaded.chapters))

    def test_clean_domain_extraction(self) -> None:
        self.assertEqual(extract_clean_domain("https://www.nasa.gov/missions/webb/deep-field?ref=1"), "nasa.gov")
        self.assertEqual(extract_clean_domain("stsci.edu/jwst/data"), "stsci.edu")

    def test_live_probe_excludes_all_paid_models(self) -> None:
        for role, model_id in TEXT_PROBE_CANDIDATES:
            self.assertNotIn(model_id, FORBIDDEN_PAID_MODELS, f"Paid model {model_id} in probe for {role}")


if __name__ == "__main__":
    unittest.main()
