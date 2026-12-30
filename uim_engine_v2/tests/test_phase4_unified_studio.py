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
            src_words = {w.lower().strip(".,;:!?") for w in s.split()}
            for w in out.split():
                self.assertIn(w.lower().strip(".,;:!?"), src_words, f"Mid-word cut detected: {w!r} in {out!r}")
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

    def test_prompt2_motif_originality_text_sanitization_and_anti_repetition(self) -> None:
        import numpy as np
        from uim_engine_v2.cinematic.visual_brief_renderer import render_visual_brief_frame
        from uim_engine_v2.visual_intelligence.visual_brief_director import (
            VisualBriefDirector,
            _clean_editorial_text,
            _extract_key_entities,
            classify_visual_motif,
            shorten_semantic_phrase,
        )

        # 1. Clean editorial sanitizer removes Wikipedia coordinates, BOM, Greek scripts, numeric junk
        noisy = "35°53′23″N 23°18′28″E\ufeff / \ufeff35.8897°N 23.3078°E\ufeff / 35.8897; 23.3078 Antikythera wreck The Antikythera wreck (Greek: ναυάγιο των Αντικυθήρων) is a shipwreck"
        cleaned = _clean_editorial_text(noisy)
        self.assertNotIn("35°53", cleaned)
        self.assertNotIn("ναυάγιο", cleaned)
        self.assertNotIn("\ufeff", cleaned)
        self.assertIn("Antikythera wreck", cleaned)

        # 2. No leading lowercase "why" after filler removal
        short = shorten_semantic_phrase("Understanding this development helps explain why The Antikythera Mechanism: The Ancient Machine mattered", max_chars=58)
        self.assertFalse(short.lower().startswith("why "))
        self.assertTrue(short[0].isupper())

        # 3. Trailing prepositions stripped from entities (Dust Bowl "Migration Across")
        ents = _extract_key_entities("1930s Dust Bowl Migration Across Oklahoma and California", fallback="Dust Bowl")
        for ent in ents:
            self.assertFalse(ent.endswith("Across"), f"Trailing preposition in entity: {ent!r}")

        # 4. Distinct domain-agnostic structural motifs
        self.assertEqual(classify_visual_motif("The Antikythera mechanism bronze gear train and orrery"), "interlocking_gears")
        self.assertEqual(classify_visual_motif("How mRNA ribosomes synthesize spike proteins from codons"), "molecular_strand")
        self.assertEqual(classify_visual_motif("James Webb Space Telescope orbiting Lagrange Point L2 with sunshield"), "orbital_observatory")
        self.assertEqual(classify_visual_motif("1930s Dust Bowl drought and migration across Oklahoma"), "environmental_terrain")

        # 5. Episode-level anti-repetition prevents identical kinetic quotes & shifts map framing
        director = VisualBriefDirector()
        ep = {
            "topic": "Antikythera Mechanism",
            "category": "history",
            "chapters": [
                {
                    "title": "Overview",
                    "shots": [
                        {"shot_id": "c01_s01", "visual_technique": "editorial_2d", "description": "It could also be used to track the four-year cycle of athletic games."},
                        {"shot_id": "c01_s02", "visual_technique": "map", "description": "Antikythera is an island in the Aegean Sea near Crete."},
                    ],
                },
                {
                    "title": "Legacy",
                    "shots": [
                        {"shot_id": "c02_s01", "visual_technique": "editorial_2d", "description": "It could also be used to track the four-year cycle of athletic games."},
                        {"shot_id": "c02_s02", "visual_technique": "map", "description": "Antikythera is an island in the Aegean Sea near Crete."},
                    ],
                },
            ],
        }
        director.attach_episode_briefs(ep)
        b1 = ep["chapters"][0]["shots"][0]["visual_brief"]
        b2 = ep["chapters"][1]["shots"][0]["visual_brief"]
        self.assertTrue(b2["excerpt_repeated"])
        self.assertNotEqual(b2["visual_treatment"], "kinetic_statement")
        m1 = ep["chapters"][0]["shots"][1]["visual_brief"]
        m2 = ep["chapters"][1]["shots"][1]["visual_brief"]
        self.assertNotEqual(m1["camera_framing_variant"], m2["camera_framing_variant"])

        # 6. Structural diversity across rendered exploded_diagram motifs (grayscale edge correlation check)
        motif_frames = {}
        for motif, title in (
            ("interlocking_gears", "Antikythera Gear Train"),
            ("molecular_strand", "mRNA Ribosome Synthesis"),
            ("orbital_observatory", "JWST at Lagrange Point L2"),
        ):
            img, _ = render_visual_brief_frame(
                brief={
                    "visual_treatment": "exploded_diagram",
                    "visual_motif": motif,
                    "headline_text": title,
                    "sub_label": motif.upper(),
                    "callout_nodes": [f"{title} assembly"],
                    "key_metrics": [],
                    "palette": {"bg": [14, 18, 26], "accent": [224, 174, 78], "secondary": [96, 186, 224], "ink": [244, 240, 232]},
                },
                width=640,
                height=360,
                progress=0.55,
            )
            gray = np.asarray(img.convert("L"), dtype=np.float32)
            # Crop central illustration region (excluding header/right callout box)
            motif_frames[motif] = gray[70:285, 25:365]
        # Verify distinct pixel structures across all 3 motifs (not identical diagrams recolored)
        g_diff_gm = float(np.abs(motif_frames["interlocking_gears"] - motif_frames["molecular_strand"]).mean())
        g_diff_go = float(np.abs(motif_frames["interlocking_gears"] - motif_frames["orbital_observatory"]).mean())
        g_diff_mo = float(np.abs(motif_frames["molecular_strand"] - motif_frames["orbital_observatory"]).mean())
        self.assertGreater(g_diff_gm, 8.0)
        self.assertGreater(g_diff_go, 8.0)
        self.assertGreater(g_diff_mo, 8.0)

    def test_prompt3_scientific_casing_timeline_procedural_and_memory_persistence(self) -> None:
        import numpy as np
        from uim_engine_v2.cinematic.visual_brief_renderer import render_visual_brief_frame
        from uim_engine_v2.planning.scene_planner import build_executable_scene_plan
        from uim_engine_v2.visual_intelligence.creative_memory import CreativeMemoryStore
        from uim_engine_v2.visual_intelligence.visual_brief_director import shorten_semantic_phrase

        # 1. Scientific abbreviations preserved + offline suffix stripped
        s1 = shorten_semantic_phrase("In this chapter, we examine mRNA ribosomes and its role in the story of Spike Proteins", max_chars=64)
        self.assertIn("mRNA", s1)
        self.assertNotIn("MRNA", s1)
        self.assertNotIn("and its role", s1.lower())

        s2 = shorten_semantic_phrase("1815 Eruption of Mount Tambora in Indonesia and its role", max_chars=64)
        self.assertNotIn("and its role", s2.lower())

        s3 = shorten_semantic_phrase("jwst measures dna and rna co2 signatures", max_chars=64)
        for tok in ("JWST", "DNA", "RNA", "CO2"):
            self.assertIn(tok, s3)

        # 2. Single-event timeline renders cleanly without error
        tl_img, tl_backend = render_visual_brief_frame(
            brief={
                "visual_treatment": "timeline_progression",
                "visual_motif": "environmental_terrain",
                "headline_text": "Mount Tambora",
                "sub_label": "1815",
                "callout_nodes": ["1815 Eruption of Mount Tambora in Indonesia"],
                "key_metrics": ["1815"],
                "palette": {"bg": [18, 16, 14], "accent": [228, 178, 78], "secondary": [152, 186, 212], "ink": [244, 238, 224]},
            },
            width=1280,
            height=720,
            progress=0.55,
        )
        self.assertEqual(tl_img.size, (1280, 720))
        self.assertEqual(tl_backend, "visual_brief:timeline_progression")

        # 3. Atmospheric fallback without plate differentiates motifs (no generic identical ring box)
        atm_frames = {}
        for motif in ("interlocking_gears", "molecular_strand"):
            im, _ = render_visual_brief_frame(
                brief={
                    "visual_treatment": "atmospheric_scene_plate",
                    "visual_motif": motif,
                    "headline_text": motif,
                    "sub_label": "CONTEXT",
                    "callout_nodes": ["Verified narrative detail"],
                    "key_metrics": [],
                    "palette": {"bg": [14, 18, 26], "accent": [224, 174, 78], "secondary": [96, 186, 224], "ink": [244, 240, 232]},
                },
                width=960,
                height=540,
                progress=0.5,
            )
            atm_frames[motif] = np.asarray(im.convert("L"), dtype=np.float32)[90:410, 40:530]
        self.assertGreater(float(np.abs(atm_frames["interlocking_gears"] - atm_frames["molecular_strand"]).mean()), 8.0)

        # 4. CreativeMemoryStore persists immediately inside build_executable_scene_plan() and survives reload
        with tempfile.TemporaryDirectory() as td:
            mp = Path(td) / "creative_memory.json"
            mem = CreativeMemoryStore(mp)
            ep = {
                "episode_id": "ep_mem_check",
                "topic": "Antikythera Mechanism",
                "category": "history",
                "chapters": [
                    {
                        "chapter_id": "c01",
                        "title": "Bronze Gears",
                        "narration": "The Antikythera mechanism uses bronze gears to model eclipses. It was recovered from a shipwreck in 1901.",
                        "target_duration_sec": 30.0,
                    }
                ],
            }
            build_executable_scene_plan(ep, run_preflight=True, creative_memory=mem)
            self.assertTrue(mp.exists())
            reloaded = CreativeMemoryStore(mp)
            self.assertEqual(len(reloaded.data["episodes"]), 1)
            self.assertGreater(sum(reloaded.data["treatment_counts"].values()), 0)
            self.assertGreater(sum(reloaded.data["motif_counts"].values()), 0)
            self.assertGreater(len(reloaded.data["used_excerpts"]), 0)



    def test_prompt4_editorial_splitting_motif_granularity_and_critic(self) -> None:
        import tempfile
        from uim_engine_v2.qa.visual_critic_repair import (
            build_repaired_visual_brief,
            inspect_shot_editorial_and_continuity,
        )
        from uim_engine_v2.visual_intelligence.creative_memory import CreativeMemoryStore
        from uim_engine_v2.visual_intelligence.visual_brief_director import (
            VisualBriefDirector,
            classify_visual_motif,
            split_semantic_clauses,
        )

        # 1. Semantic clause splitting preserves complete sentences without mid-phrase chopping
        sentence = "The Antikythera mechanism is an ancient Greek hand-powered orrery discovered in 1901."
        clauses = split_semantic_clauses(sentence, max_clauses=4, max_chars=108)
        self.assertEqual(len(clauses), 1)
        self.assertIn("hand-powered orrery discovered in 1901", clauses[0])

        # 2. Shot-level motif classification is decoupled from episode topic
        self.assertEqual(classify_visual_motif("The wreck lay off the Aegean island coast.", narrative_mode="geographic_context"), "cartographic_atlas")
        self.assertEqual(classify_visual_motif("It tracked the four-year cycle of the ancient Olympic Games."), "astronomical_cycles")
        self.assertEqual(classify_visual_motif("Divers salvaged corroded fragments from the shipwreck in 1901."), "archival_dossier")
        self.assertEqual(classify_visual_motif("Interlocking bronze gears rotated on a central axle."), "interlocking_gears")

        ep = {
            "episode_id": "p4_motif_test",
            "topic": "The Antikythera Mechanism: Ancient Bronze Computer",
            "category": "history",
            "chapters": [{
                "chapter_id": "c01",
                "title": "Discovery",
                "shots": [
                    {"shot_id": "s1", "visual_technique": "map", "description": "The shipwreck lay near Antikythera island in the Aegean Sea."},
                    {"shot_id": "s2", "visual_technique": "editorial_2d", "description": "It could track the four-year cycle of the ancient Olympic Games."},
                    {"shot_id": "s3", "visual_technique": "editorial_2d", "description": "Inside, interlocking bronze gears turned on a differential axle."},
                ],
            }],
        }
        VisualBriefDirector().attach_episode_briefs(ep)
        motifs = [s["visual_brief"]["visual_motif"] for s in ep["chapters"][0]["shots"]]
        self.assertEqual(ep["episode_theme"], "interlocking_gears")
        self.assertEqual(motifs, ["cartographic_atlas", "astronomical_cycles", "interlocking_gears"])

        # 3. CreativeMemoryStore separates episode_theme from shot-level motifs & compositions
        with tempfile.TemporaryDirectory(dir="/working_dir/c_2d0580df2d6397be") as td:
            mem = CreativeMemoryStore(Path(td) / "mem_p4.json")
            mem.record_episode_plan(ep)
            reloaded = CreativeMemoryStore(Path(td) / "mem_p4.json")
            self.assertEqual(reloaded.data["episode_theme_counts"].get("interlocking_gears"), 1)
            self.assertEqual(len(reloaded.data["motif_counts"]), 3)
            self.assertTrue(len(reloaded.data["composition_counts"]) >= 2)
            self.assertTrue(len(reloaded.data["framing_variant_counts"]) >= 2)

        # 4. Strengthened Visual Critic detects & repairs editorial and repetition defects
        bad_shot = {
            "shot_id": "c01_s09",
            "treatment": "exploded_diagram",
            "transition": {"type": "match_cut"},
            "visual_brief": {
                "visual_treatment": "exploded_diagram",
                "primary_subject": "Antikythera",
                "camera_framing_variant": 0,
                "headline_text": "Antikythera PHASE 2",
                "sub_label": "and its role",
                "callout_nodes": ["The mechanism is a device of"],
                "narration_excerpt": "The Antikythera mechanism is an ancient Greek hand-powered orrery discovered in 1901.",
            },
        }
        prev = [
            {"transition": {"type": "match_cut"}, "visual_brief": {"visual_treatment": "exploded_diagram", "primary_subject": "Antikythera", "camera_framing_variant": 0}},
            {"transition": {"type": "match_cut"}, "visual_brief": {"visual_treatment": "exploded_diagram", "primary_subject": "Antikythera", "camera_framing_variant": 0}},
        ]
        defects = inspect_shot_editorial_and_continuity(bad_shot, prev_shots=prev)
        for expected in ("unsupported_label", "awkward_typography", "repeated_framing", "repetitive_transition"):
            self.assertIn(expected, defects)
        repaired = build_repaired_visual_brief(bad_shot, defects)
        self.assertNotEqual(repaired["visual_treatment"], "exploded_diagram")
        self.assertEqual(repaired["camera_framing_variant"], 1)
        self.assertIn("hand-powered orrery discovered in 1901", repaired["callout_nodes"][0])

if __name__ == "__main__":
    unittest.main()
