"""Phase 4 Unified Studio Recovery & Integration Test Suite."""

from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from PIL import Image

from uim_engine_v2.acquisition.asset_fulfillment import fulfill_plan_assets
from uim_engine_v2.cinematic.geo_map_engine import GeoDataUnavailableError, render_real_geo_map_frame
from uim_engine_v2.cinematic.transition_director import (
    TRANSITION_TYPES,
    TransitionDirector,
    audit_episode_transitions,
    render_transition_frame,
)
from uim_engine_v2.cinematic.visual_brief_renderer import (
    UnresolvedVisualIntentError,
    render_visual_brief_frame,
)
from uim_engine_v2.orchestration.render_chapter_worker import dispatch_executable_shot_frame
from uim_engine_v2.orchestration.unified_pipeline import build_autonomous_topic_plan
from uim_engine_v2.planning.scene_planner import build_executable_scene_plan
from uim_engine_v2.planning.topic_engine import get_category_profile
from uim_engine_v2.qa.visual_critic_repair import VisualCriticRepairEngine, inspect_shot_frames
from uim_engine_v2.visual_intelligence.creative_memory import CreativeMemoryStore


class TestPhase4UnifiedStudio(unittest.TestCase):
    def test_geo_map_fails_explicitly_as_unresolved_when_data_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(GeoDataUnavailableError) as ctx:
                render_real_geo_map_frame(
                    width=320,
                    height=180,
                    progress=0.5,
                    text="The wreck lay off Antikythera island in Greece.",
                    topic="Antikythera",
                    cache_dir=Path(td),
                    allow_network=False,
                )
            self.assertIn("UNRESOLVED", str(ctx.exception))

    def test_missing_archival_plate_fails_explicitly_as_unresolved(self) -> None:
        brief = {
            "schema": "uim.visual_brief.v1",
            "shot_id": "c01_s01",
            "topic": "Antikythera Mechanism",
            "category": "history",
            "visual_treatment": "archival_plate_composite",
            "require_verified_asset": True,
            "headline_text": "Sponge Divers of 1900",
        }
        with self.assertRaises(UnresolvedVisualIntentError) as ctx:
            render_visual_brief_frame(brief=brief, width=640, height=360, progress=0.5, primary_plate=None)
        self.assertIn("UNRESOLVED", str(ctx.exception))

    def test_asset_fulfillment_rejects_unrelated_topic_assets(self) -> None:
        plan = {
            "episode_id": "ep_voyager",
            "topic": "Voyager Golden Record in Interstellar Space",
            "category": "space",
            "chapters": [{
                "chapter_id": "c01",
                "title": "Voyager Probe",
                "shots": [{
                    "shot_id": "c01_s01",
                    "visual_technique": "archival_footage",
                    "description": "Voyager 1 crossed the heliopause into interstellar space.",
                    "narrative_purpose": "Show Voyager spacecraft trajectory.",
                    "provenance": {"source_type": "archival_real", "is_ai_reconstruction": False},
                }],
            }],
        }
        repo_root = Path(__file__).resolve().parents[2]
        res = fulfill_plan_assets(plan, local_bundle_dirs=[repo_root / "assets" / "antikythera_verified"], allow_network=False)
        self.assertEqual(res["shots"]["c01_s01"]["status"], "unfulfilled")

    def test_all_transition_renderers_and_audit(self) -> None:
        a = Image.new("RGB", (320, 180), (220, 80, 40))
        b = Image.new("RGB", (320, 180), (40, 120, 220))
        for tt in TRANSITION_TYPES:
            mid = render_transition_frame(a, b, transition_type=tt, progress=0.5, direction="left_to_right")
            self.assertEqual(mid.size, (320, 180))
        ep = {
            "episode_id": "ep_trans",
            "topic": "Antikythera Mechanism",
            "category": "history",
            "chapters": [{
                "chapter_id": "c01",
                "title": "Discovery",
                "narration": (
                    "In 1900 sponge divers off Antikythera island found bronze gears. "
                    "Because corrosion fused the plates, scholars struggled to read them. "
                    "Unlike simple sundials, the gear train tracked eclipses across 19 years."
                ),
            }],
        }
        plan = build_executable_scene_plan(ep, run_preflight=True)
        audit = audit_episode_transitions(plan)
        self.assertEqual(audit["consecutive_non_cut_repeats"], 0)
        for sh in plan["chapters"][0]["shots"]:
            self.assertIn("continuity", sh)
            self.assertIn("visual_brief", sh)
            self.assertEqual(sh["transition"]["schema"], "uim.transition_instruction.v1")

    def test_visual_critic_real_inspection_and_targeted_repair(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mem = CreativeMemoryStore(Path(td) / "creative_memory.json")
            critic = VisualCriticRepairEngine(memory=mem)
            shot = {
                "shot_id": "c01_s02",
                "intentional_static": False,
                "treatment": "dark_placeholder",
                "visual_brief": {
                    "schema": "uim.visual_brief.v1",
                    "shot_id": "c01_s02",
                    "topic": "Antikythera Mechanism",
                    "category": "engineering",
                    "visual_treatment": "dark_placeholder",
                    "headline_text": "Epicyclic Gear Train",
                    "sub_label": "30 BRONZE GEARS",
                    "callout_nodes": ["Main drive wheel", "Pin-and-slot lunar anomaly", "Metonic spiral dial"],
                    "key_metrics": ["30", "19 years", "223 months"],
                    "palette": {"bg": [15, 18, 24], "accent": [235, 162, 66], "secondary": [96, 186, 226], "ink": [242, 240, 232]},
                    "narration_excerpt": "Thirty meshing bronze gears modeled lunar anomalies and eclipses.",
                },
            }

            def _render_samples(s: dict) -> list[Image.Image]:
                if s["visual_brief"]["visual_treatment"] == "dark_placeholder":
                    # Simulate genuine defective dark static placeholder card
                    return [Image.new("RGB", (640, 360), (6, 6, 8)) for _ in range(3)]
                return [
                    render_visual_brief_frame(brief=s["visual_brief"], width=640, height=360, progress=p)[0]
                    for p in (0.1, 0.5, 0.9)
                ]

            proof_path = Path(td) / "repair_proof.png"
            result = critic.inspect_and_repair_shot(
                episode_id="ep_antikythera",
                shot=shot,
                render_sample_fn=_render_samples,
                proof_out_path=proof_path,
            )
            self.assertTrue(result["repaired"])
            self.assertTrue(result["resolved"])
            self.assertEqual(result["before"]["status"], "FAIL")
            self.assertEqual(result["after"]["status"], "PASS")
            self.assertTrue(proof_path.exists())
            # CreativeMemoryStore persisted the successful repair
            reloaded = CreativeMemoryStore(Path(td) / "creative_memory.json")
            self.assertEqual(len(reloaded.data["successful_repairs"]), 1)

    def test_cross_domain_autonomous_planning_and_dispatch(self) -> None:
        domains = [
            ("1815 Eruption of Mount Tambora", "history"),
            ("How mRNA Ribosomes Synthesize Spike Proteins", "science"),
            ("James Webb Space Telescope at Lagrange Point L2", "space"),
            ("1930s Dust Bowl Migration Across the Great Plains", "human"),
        ]
        with tempfile.TemporaryDirectory() as td:
            mem_path = Path(td) / "creative_memory.json"
            all_treatments: set[str] = set()
            for topic, cat in domains:
                plan = build_autonomous_topic_plan(
                    topic=topic,
                    category=cat,
                    target_duration_sec=45.0,
                    allow_network_research=False,
                    creative_memory_path=mem_path,
                )
                self.assertGreater(len(plan["chapters"]), 0)
                shots = [s for c in plan["chapters"] for s in c["shots"]]
                self.assertGreater(len(shots), 0)
                profile = get_category_profile(cat if cat != "human" else "history")
                for sh in shots[:2]:
                    tr = sh["visual_brief"]["visual_treatment"]
                    all_treatments.add(tr)
                    if tr == "real_geo_map":
                        continue
                    img, backend, _ = dispatch_executable_shot_frame(
                        shot=sh,
                        color_system=profile.color_system,
                        progress=0.5,
                        width=640,
                        height=360,
                        allow_geo_network=False,
                    )
                    self.assertEqual(img.size, (640, 360))
                    self.assertTrue(backend)
            self.assertGreaterEqual(len(all_treatments), 3)
            reloaded = CreativeMemoryStore(mem_path)
            self.assertEqual(len(reloaded.data["episodes"]), 4)



    def test_dispatcher_precedence_visual_brief_over_generic_3d(self) -> None:
        profile = get_category_profile("science")
        shot_with_brief = {
            "shot_id": "s_mrna",
            "visual_technique": "physical_simulation",
            "description": "Ribosomes translate mRNA codons into folded spike proteins.",
            "visual_brief": {
                "schema": "uim.visual_brief.v1",
                "shot_id": "s_mrna",
                "topic": "mRNA Ribosome Synthesis",
                "category": "science",
                "visual_treatment": "exploded_diagram",
                "headline_text": "mRNA Ribosome Synthesis",
                "sub_label": "PROTEIN TRANSLATION",
                "callout_nodes": ["Ribosome binds mRNA strand", "Codons recruit transfer RNA", "Polypeptide folds into spike protein"],
                "key_metrics": ["3 bases", "20 amino acids"],
                "palette": {"bg": [12, 19, 28], "accent": [78, 206, 218], "secondary": [236, 184, 86], "ink": [238, 244, 250]},
                "narration_excerpt": "Ribosomes translate mRNA codons into folded spike proteins.",
            },
        }
        img, backend, _ = dispatch_executable_shot_frame(
            shot=shot_with_brief,
            color_system=profile.color_system,
            progress=0.5,
            width=640,
            height=360,
        )
        self.assertEqual(img.size, (640, 360))
        self.assertEqual(backend, "visual_brief:exploded_diagram")

        # Without visual_brief, generic 3D still executes as fallback
        shot_no_brief = {
            "shot_id": "s_legacy3d",
            "visual_technique": "physical_simulation",
            "description": "Wave interference field.",
        }
        _, backend_3d, _ = dispatch_executable_shot_frame(
            shot=shot_no_brief,
            color_system=profile.color_system,
            progress=0.5,
            width=320,
            height=180,
        )
        self.assertEqual(backend_3d, "phase311_science_wave_field_3d")

    def test_semantic_callout_shortening_no_midword_cuts(self) -> None:
        from uim_engine_v2.visual_intelligence.visual_brief_director import shorten_semantic_phrase

        samples = [
            "In this chapter we examine the 1815 Eruption of Mount Tambora in Indonesia and its global volcanic winter",
            "Understanding this development helps explain why primary records remain essential to separating verified history",
            "Ribosomes translate messenger deoxyribonucleic-derived mRNA sequences into folded spike proteins",
            "James Webb Space Telescope orbits the Sun-Earth Lagrange Point L2 at 1.5 million kilometers from Earth",
        ]
        for s in samples:
            out = shorten_semantic_phrase(s, max_chars=56)
            self.assertTrue(out)
            # Every word in output must be a complete word from the source (zero mid-word slicing)
            src_words = {w.strip(".,;:!?") for w in s.split()}
            for w in out.split():
                self.assertIn(w.strip(".,;:!?"), src_words, f"Mid-word cut detected: {w!r} in {out!r}")
            # Must not end in a dangling article/preposition
            self.assertNotIn(out.split()[-1].lower(), {"a", "an", "the", "of", "in", "to", "for", "why", "and"})

    def test_legacy_3d_disclosure_clears_bottom_18_pct_subtitle_zone(self) -> None:
        import numpy as np
        from uim_engine_v2.cinematic.renderer_3d import _overlay_disclosure

        blank = Image.new("RGB", (1280, 720), (0, 0, 0))
        stamped = _overlay_disclosure(blank, "PHYSICAL MODEL VISUALIZATION", "SCIENCE")
        arr = np.asarray(stamped, dtype=np.uint8)
        # Bottom 18% band (y >= int(720 * 0.82) = 590) must be completely untouched (all zeros)
        bottom_band = arr[int(720 * 0.82):, :, :]
        self.assertEqual(int(bottom_band.max()), 0)
        # Top header band must contain the disclosure & category pills
        top_band = arr[:80, :, :]
        self.assertGreater(int(top_band.max()), 150)

    def test_wrap_text_auxiliary_cleanup_and_preservation(self) -> None:
        from PIL import Image, ImageDraw
        from uim_engine_v2.cinematic.visual_brief_renderer import _DANGLING_TRAILING_WORDS, _font, _wrap_text

        img = Image.new("RGB", (1920, 1080), (0, 0, 0))
        draw = ImageDraw.Draw(img)

        # 1. Truncated callout across multiple resolutions must fill lines properly and never end in dangling aux/prep
        phrases = [
            "01 · The Antikythera mechanism is an ancient Greek hand-powered orrery built to predict eclipses",
            "mRNA ribosomes synthesize SARS-CoV-2 spike glycoproteins along the endoplasmic reticulum membrane",
            "The 1815 stratospheric eruption of Mount Tambora triggered the Year Without a Summer across Europe",
            "James Webb Space Telescope infrared detectors were calibrated while orbiting Lagrange Point L2",
        ]
        for width in (640, 1280, 1920):
            f = _font(max(14, int(width * 0.015)), bold=True)
            box_w = int(width * 0.30)
            for phrase in phrases:
                lines = _wrap_text(draw, phrase, f, box_w, max_lines=2)
                self.assertTrue(1 <= len(lines) <= 2, f"bad line count for {width}px: {lines}")
                last_word = lines[-1].split()[-1].lower().strip(".,;:-")
                self.assertNotIn(
                    last_word,
                    _DANGLING_TRAILING_WORDS,
                    f"dangling ending {last_word!r} in {lines!r} at {width}px",
                )

        # 2. Exact line-fill regression for max_lines=2 (must not stop after 1 word on line 2)
        f_med = _font(20, bold=True)
        lines_2 = _wrap_text(
            draw,
            "01 · The Antikythera mechanism is an ancient Greek hand-powered orrery",
            f_med,
            390,
            max_lines=2,
        )
        self.assertEqual(len(lines_2), 2)
        self.assertGreaterEqual(len(lines_2[1].split()), 2)

        # 3. Non-truncated valid sentences ending with auxiliaries must keep their ending words intact
        f_small = _font(16, bold=True)
        for intact in ("What it actually is", "Where the fleet was", "How stable they are"):
            out = _wrap_text(draw, intact, f_small, 900, max_lines=2)
            self.assertEqual(" ".join(out), intact)


if __name__ == "__main__":
    unittest.main()
