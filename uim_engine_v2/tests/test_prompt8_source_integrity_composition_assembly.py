from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from uim_engine_v2.autonomous.research_intelligence import (
    build_evidence_graph,
    detect_snippet_contamination,
    validate_claim_topic_relevance,
)
from uim_engine_v2.cinematic.visual_brief_renderer import render_visual_brief_frame
from uim_engine_v2.orchestration.parallel_chapter_producer import (
    render_bookend_sequence,
    validate_final_documentary,
)
from uim_engine_v2.visual_intelligence.creative_memory import audit_episode_repetition
from uim_engine_v2.visual_intelligence.visual_brief_director import (
    VisualBriefDirector,
    classify_visual_motif,
)


class TestPrompt8SourceIntegrityCompositionAssembly(unittest.TestCase):
    def test_adversarial_source_contamination_rejects_exact_defects_and_24_unrelated_snippets(self) -> None:
        # 1. Exact 3 previously observed contamination defects
        exact_defects = [
            ("Bretton Woods system", "Copyright © 2004 John Wiley & Sons, Ltd."),
            ("Printing press", "I spent the New Year's holiday in a backcountry hut with friends and family, reflecting on 2024 and what I'm hoping."),
            ("Messenger RNA", "Vesicular diseases in swine are identical clinically and require veterinary quarantine."),
        ]
        for topic, snippet in exact_defects:
            ok, reason, _ = validate_claim_topic_relevance(snippet, topic, domain_vocab={"currency", "press", "mrna", "ribosome"})
            self.assertFalse(ok, f"Expected rejection for exact defect on {topic}: {snippet}")
            self.assertTrue(bool(reason))

        # 2. 24 automatically constructed unrelated & contaminated snippets across domains
        unrelated_snippets = [
            "All rights reserved. Reprinted by permission of Elsevier Science B.V.",
            "Corresponding author: Dr. Jane Doe, Department of Marketing, University of Nowhere.",
            "Click here to subscribe to our weekly cooking newsletter and privacy policy updates.",
            "Skip to main content. Table of contents. Download PDF. Share on Twitter.",
            "Published by Springer Nature under Creative Commons Attribution 4.0 license.",
            "Received 12 March 2021; Accepted 18 July 2021; DOI: 10.1000/xyz123.",
            "Author contributions: J.S. conceived the study; competing interests: none declared.",
            "I enjoyed my weekend hiking trip with my friends and family in Montana.",
            "Thanks for reading this blog post and listening to our latest podcast episode!",
            "### @@@ %%% *** $$$ ^^^ &&& ~~~ ||| === +++ ### @@@ %%% ***",
            "A B C D E F G H I J K L M N O P Q R S T",
            "ALL CAPS PUBLISHER HEADER DUMP WITHOUT ANY PROSE STRUCTURE AT ALL",
            "Fresh sourdough bread requires 75% hydration and overnight cold proofing in a Dutch oven.",
            "Premier League midfielders covered twelve kilometers during Sunday's championship derby.",
            "Installing ceramic bathroom tiles demands waterproof mortar and quarter-inch spacers.",
            "Stock car pit crews changed four Goodyear racing tires in under ten seconds.",
            "Golden retriever puppies require socialization training before sixteen weeks of age.",
            "Acoustic guitars use spruce soundboards to amplify string vibrations across the soundhole.",
            "Ski resorts in Aspen opened three black-diamond chairlifts after overnight powder snowfall.",
            "Espresso extraction at nine bars of pressure yields thick crema from freshly ground beans.",
            "Origami cranes fold square paper sheets through forty-two symmetrical crease steps.",
            "Vintage vinyl record collectors store LPs vertically to prevent sleeve warping.",
            "Urban beekeeping hives on apartment rooftops produce wildflower honey each autumn.",
            "Chess grandmasters frequently open with the Sicilian Defense against king's pawn pushes.",
        ]
        self.assertGreaterEqual(len(unrelated_snippets), 20)

        # Build evidence graph mixing genuine primary-source Panama Canal claims with all 24 contaminated/unrelated snippets
        sources = [
            {
                "id": "EV-CLEAN-1",
                "title": "Panama Canal",
                "url": "https://en.wikipedia.org/wiki/Panama_Canal",
                "excerpt": (
                    "The Panama Canal is an 82-kilometer artificial waterway connecting the Atlantic and Pacific oceans through Gatun Lake. "
                    "Gravity-fed canal locks lift ships 26 meters above sea level across the Isthmus of Panama. "
                    "Copyright © 2004 John Wiley & Sons, Ltd. "
                    "I spent the New Year's holiday in a backcountry hut with friends and family."
                ),
                "source_type": "encyclopedia_reference",
                "reliability": "high_secondary",
                "claim_status": "fact",
            },
            {
                "id": "EV-NOISY-2",
                "title": "Miscellaneous Unrelated Abstract",
                "url": "https://example.org/noisy-paper",
                "excerpt": " ".join(unrelated_snippets),
                "source_type": "academic_paper",
                "reliability": "peer_reviewed",
                "claim_status": "fact",
            },
        ]
        graph = build_evidence_graph("Panama Canal", sources)
        claim_texts = [c["claim_text"] for c in graph["claims"]]
        # Genuine claims preserved with full provenance
        self.assertTrue(any("Gatun Lake" in t for t in claim_texts))
        for c in graph["claims"]:
            self.assertTrue(c["source_url"].startswith("https://"))
            self.assertNotIn("John Wiley", c["claim_text"])
            self.assertNotIn("backcountry hut", c["claim_text"])
            self.assertNotIn("sourdough", c["claim_text"].lower())
            self.assertNotIn("swine", c["claim_text"].lower())
            self.assertNotIn("Premier League", c["claim_text"])
            self.assertNotIn("Elsevier", c["claim_text"])

        contam = graph["summary"]["contamination_audit"]
        self.assertGreater(contam["rejected_sources_count"] + contam["rejected_claims_count"], 0)
        # Verify every single one of the 24 unrelated snippets is rejected directly
        rejected_cnt = 0
        for snip in unrelated_snippets:
            ok, _, _ = validate_claim_topic_relevance(snip, "Panama Canal", domain_vocab={"panama", "canal", "gatun", "locks", "isthmus"})
            if not ok:
                rejected_cnt += 1
        self.assertEqual(rejected_cnt, len(unrelated_snippets))

    def test_eight_universal_editorial_compositions_selected_and_rendered_1080p(self) -> None:
        cases = [
            ("Merchant caravans expanded into new provinces during the winter expedition.", "geographic_movement_vector"),
            ("The imperial senate and provincial ministries enacted a formal law of administration.", "institutional_power_graph"),
            ("Artisans, merchants, and daily workers sustained urban communities across busy neighborhoods.", "human_scale_vignette"),
            ("The prolonged crisis triggered a lasting aftermath that reshaped regional trade.", "consequence_aftermath_ripple"),
            ("A sweeping historical transition replaced medieval guilds with industrial workshops.", "historical_transition_arc"),
            ("Surviving stone inscriptions and documented records confirmed the discovery.", "evidence_reveal_frame"),
            ("Between 1450 and 1620, output rose sharply before stabilizing in 1705.", "chronological_shift_ledger"),
            ("Abstract equilibrium principles connect competing theoretical frameworks cleanly.", "conceptual_bridge_diagram"),
        ]
        director = VisualBriefDirector()
        for text, expected_motif in cases:
            got = classify_visual_motif(text, category="history")
            self.assertEqual(got, expected_motif, f"Expected {expected_motif} for: {text}")
            shot = {"shot_id": "s01", "description": text, "narration_text": text, "duration_sec": 4.0}
            brief = director.build_shot_brief(
                shot=shot, topic="Editorial Test", category="history", chapter_title="Chapter 1", recent_treatments=[]
            )
            brief["visual_treatment"] = "exploded_diagram"
            brief["visual_motif"] = expected_motif
            f0, _ = render_visual_brief_frame(brief=brief, width=1920, height=1080, progress=0.1, allow_geo_network=False)
            f1, _ = render_visual_brief_frame(brief=brief, width=1920, height=1080, progress=0.9, allow_geo_network=False)
            self.assertEqual(f0.size, (1920, 1080))
            delta = float(np.mean(np.abs(np.asarray(f1, dtype=np.float32) - np.asarray(f0, dtype=np.float32))))
            self.assertGreater(delta, 0.15, f"Expected purposeful motion on {expected_motif}")

    def test_repetition_audit_distinguishes_purposeful_continuity_from_accidental_reuse(self) -> None:
        # Accidental reuse: identical layout_key on adjacent shots with zero continuity reason
        accidental_plan = {
            "chapters": [{
                "shots": [
                    {"shot_id": "s1", "visual_brief": {"visual_treatment": "exploded_diagram", "narrative_mode": "mechanism_reveal", "visual_motif": "hydraulic_chamber", "camera_framing_variant": 0, "primary_subject": "Aqueduct"}},
                    {"shot_id": "s2", "visual_brief": {"visual_treatment": "exploded_diagram", "narrative_mode": "mechanism_reveal", "visual_motif": "hydraulic_chamber", "camera_framing_variant": 0, "primary_subject": "Aqueduct"}},
                ]
            }]
        }
        acc_audit = audit_episode_repetition(accidental_plan)
        self.assertFalse(acc_audit["passed"])
        self.assertGreater(acc_audit["issue_count"], 0)

        # Purposeful continuity: distinct treatment/framing + explicit motif_continuity_reason
        purposeful_plan = {
            "chapters": [{
                "shots": [
                    {"shot_id": "s1", "visual_brief": {"visual_treatment": "exploded_diagram", "narrative_mode": "mechanism_reveal", "visual_motif": "hydraulic_chamber", "camera_framing_variant": 0, "primary_subject": "Aqueduct"}},
                    {"shot_id": "s2", "visual_brief": {"visual_treatment": "atmospheric_scene_plate", "narrative_mode": "geographic_context", "visual_motif": "hydraulic_chamber", "motif_continuity_reason": "Continued hydraulic_chamber across sequential mechanism beats with distinct framing.", "camera_framing_variant": 1, "primary_subject": "Aqueduct"}},
                ]
            }]
        }
        purp_audit = audit_episode_repetition(purposeful_plan)
        self.assertTrue(purp_audit["passed"])
        self.assertEqual(purp_audit["metrics"]["purposeful_continuity_shots"], 1)

    def test_bookend_sequence_and_final_documentary_validator_1080p24(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_mp4 = Path(td) / "opening.mp4"
            info = render_bookend_sequence(
                kind="opening",
                topic="Bioluminescence",
                category="science",
                out_mp4=out_mp4,
                duration_sec=2.0,
                width=1920,
                height=1080,
                fps=24,
                subtitle_line="Evidence-Grounded Autonomous Documentary",
            )
            self.assertTrue(out_mp4.exists())
            self.assertTrue(bool(info["mp4_sha256"]))
            val = validate_final_documentary(out_mp4, sample_fps=2.0)
            self.assertEqual(val["resolution"], "1920x1080")
            self.assertAlmostEqual(val["fps"], 24.0, delta=0.2)
            self.assertEqual(val["video_codec"], "h264")
            self.assertEqual(val["audio_codec"], "aac")
            self.assertEqual(val["audio_sample_rate_hz"], 48000)
            self.assertEqual(val["black_frame_segments"], 0)
            self.assertEqual(val["frozen_segments"], 0)
            self.assertLess(val["av_drift_sec"], 0.25)



class TestPhase40WorkflowActivation(unittest.TestCase):
    def test_synthesize_plan_narration_requires_api_key(self) -> None:
        from uim_engine_v2.orchestration.unified_pipeline import synthesize_plan_narration

        plan = {"chapters": [{"chapter_id": "c01", "narration": "Real narration text."}]}
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                synthesize_plan_narration(plan, Path(td), api_key="")

    def test_relocate_chapter_qa_paths_resolves_downloaded_artifacts(self) -> None:
        from uim_engine_v2.orchestration.unified_pipeline import _relocate_chapter_qa_paths

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            mp4 = d / "c01.mp4"
            srt = d / "c01.srt"
            ckpt = d / "c01_checkpoint.json"
            mp4.write_bytes(b"mp4")
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
            qa = {
                "chapter_id": "c01",
                "mp4_path": "/nonexistent/runner/out_ch_c01/c01.mp4",
                "srt_path": "/nonexistent/runner/out_ch_c01/c01.srt",
            }
            relocated = _relocate_chapter_qa_paths(qa, ckpt)
            self.assertEqual(Path(relocated["mp4_path"]), mp4)
            self.assertEqual(Path(relocated["srt_path"]), srt)

    def test_production_workflow_wires_phase40_unified_pipeline(self) -> None:
        wf = Path(".github/workflows/phase39_autonomous_parallel.yml").read_text(encoding="utf-8")
        self.assertIn("uim_engine_v2.orchestration.unified_pipeline plan", wf)
        self.assertIn("uim_engine_v2.orchestration.unified_pipeline render-chapter", wf)
        self.assertIn("uim_engine_v2.orchestration.unified_pipeline assemble", wf)
        self.assertIn("GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}", wf)
        self.assertIn("uim_engine_v2.autonomous.plan_cli", wf)


if __name__ == "__main__":
    unittest.main()
