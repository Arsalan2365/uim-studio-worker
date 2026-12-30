"""Automated tests for Prompt 3/12 — Autonomous Documentary Research & Evidence Intelligence."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from uim_engine_v2.autonomous.documentary_brain import (
    _deterministic_evidence_script,
    compute_chapter_structure,
)
from uim_engine_v2.autonomous.research_intelligence import (
    EVIDENCE_GRAPH_SCHEMA,
    MEASURED_DEFAULT_WPM,
    build_evidence_graph,
    build_researched_documentary_script,
    classify_visual_evidence,
    gather_public_research,
    select_narrative_structure,
)
from uim_engine_v2.cinematic.visual_brief_renderer import (
    UnresolvedVisualIntentError,
    _capitalize_clause,
    render_visual_brief_frame,
)
from uim_engine_v2.orchestration.unified_pipeline import build_autonomous_topic_plan
from uim_engine_v2.visual_intelligence.visual_brief_director import VisualBriefDirector


class TestPrompt3ResearchEvidenceIntelligence(unittest.TestCase):
    def test_evidence_graph_source_traceability_and_classification(self) -> None:
        sources = [
            {
                "id": "EV-001",
                "title": "Panama Canal",
                "url": "https://en.wikipedia.org/wiki/Panama_Canal",
                "excerpt": (
                    "The Panama Canal is an artificial 82 km waterway in Panama that connects the Atlantic Ocean with the Pacific Ocean. "
                    "Some historians disagree over the exact death toll among early construction workers. "
                    "Engineers hypothesized that tidal locks would reduce excavation costs across the continental divide."
                ),
                "publication_date": "2026-10-01",
                "source_type": "encyclopedia_reference",
                "reliability": "high_secondary",
                "claim_status": "fact",
            }
        ]
        graph = build_evidence_graph("Panama Canal", sources)
        self.assertEqual(graph["schema"], EVIDENCE_GRAPH_SCHEMA)
        self.assertEqual(graph["sources_count"], 1)
        classes = {c["claim_classification"] for c in graph["claims"]}
        self.assertIn("established_fact", classes)
        self.assertIn("disputed_interpretation", classes)
        self.assertIn("hypothesis", classes)
        for c in graph["claims"]:
            self.assertTrue(c["source_url"].startswith("https://"))
            self.assertEqual(c["publication_date"], "2026-10-01")
            self.assertTrue(c["evidence_excerpt"])
            self.assertIn(c["uncertainty"], ("low", "moderate", "high"))

    def test_conflicting_evidence_detection_between_sources(self) -> None:
        sources = [
            {
                "id": "EV-001",
                "title": "Archive Record A",
                "url": "https://example.org/record-a",
                "excerpt": "The Inca Empire expanded its Andean road network across Cusco territories in 1438 under Pachacuti.",
                "publication_date": "2025-05-01",
                "source_type": "encyclopedia_reference",
                "reliability": "high_secondary",
                "claim_status": "fact",
            },
            {
                "id": "EV-002",
                "title": "Scholarly Paper B",
                "url": "https://doi.org/10.1000/test-inca",
                "excerpt": "The Inca Empire expanded its Andean road network across Cusco territories in 1445 under Pachacuti.",
                "publication_date": "2024-08-12",
                "source_type": "scientific_publication",
                "reliability": "peer_reviewed",
                "claim_status": "fact",
            },
        ]
        graph = build_evidence_graph("Inca Empire", sources)
        self.assertGreaterEqual(graph["summary"]["conflict_count"], 1)
        conflicted = [c for c in graph["claims"] if c["conflicting_evidence"]]
        self.assertEqual(len(conflicted), 2)
        for c in conflicted:
            self.assertEqual(c["claim_classification"], "disputed_interpretation")
            self.assertEqual(c["conflicting_evidence"][0]["conflict_type"], "date_discrepancy")

    def test_offline_and_network_failure_never_fabricates_evidence(self) -> None:
        res = gather_public_research("Strait of Hormuz", category="geography", allow_network=False)
        self.assertEqual(res["network_status"], "offline_disabled")
        self.assertEqual(res["sources"], [])
        graph = build_evidence_graph("Strait of Hormuz", res["sources"])
        self.assertEqual(graph["summary"]["supported_claims"], 0)
        self.assertEqual(graph["summary"]["unsupported_claims"], 1)
        self.assertEqual(graph["summary"]["evidence_coverage_ratio"], 0.0)
        self.assertEqual(graph["claims"][0]["claim_classification"], "unsupported")
        self.assertEqual(graph["claims"][0]["source_url"], "")

        # Failed Wikipedia stub must also yield unsupported, never a fabricated fact
        failed_stub = [{
            "id": "EV-000",
            "title": "Neutron Stars",
            "url": "",
            "excerpt": "Live Wikipedia search unavailable: timeout",
            "claim_status": "unknown",
        }]
        g2 = build_evidence_graph("Neutron Stars", failed_stub)
        self.assertEqual(g2["summary"]["supported_claims"], 0)
        self.assertEqual(g2["summary"]["unsupported_claims"], 1)

    def test_narrative_structures_vary_by_domain_and_eliminate_boilerplate(self) -> None:
        self.assertEqual(select_narrative_structure("1997 Asian Financial Crisis", "economics")["structure_name"], "economic_system")
        self.assertEqual(select_narrative_structure("How mRNA Ribosomes Build Proteins", "biology")["structure_name"], "scientific_mechanism")
        self.assertEqual(select_narrative_structure("Panama Canal Hydraulic Locks", "engineering")["structure_name"], "engineering_system")
        self.assertEqual(select_narrative_structure("Strait of Hormuz Oil Chokepoint", "geography")["structure_name"], "geographic_geopolitics")
        self.assertEqual(select_narrative_structure("Biography of Ada Lovelace", "biography")["structure_name"], "biographical_arc")
        self.assertEqual(select_narrative_structure("The Bronze Age Collapse", "history")["structure_name"], "historical_chronology")

        sources = [
            {
                "id": "EV-001",
                "title": "mRNA Translation",
                "url": "https://en.wikipedia.org/wiki/Translation_(biology)",
                "excerpt": (
                    "In molecular biology, translation is the process in which ribosomes in the cytoplasm synthesize proteins after transcription. "
                    "Transfer RNA molecules deliver specific amino acids that match three-nucleotide codons along the messenger RNA strand. "
                    "Peptide bonds link successive amino acids into a growing polypeptide chain that folds into a functional protein."
                ),
                "publication_date": "2026-06-15",
                "source_type": "encyclopedia_reference",
                "reliability": "high_secondary",
                "claim_status": "fact",
            }
        ]
        graph = build_evidence_graph("mRNA Translation", sources)
        specs = compute_chapter_structure(90.0)
        script = build_researched_documentary_script(
            topic="mRNA Translation",
            chapter_specs=specs,
            evidence_graph=graph,
            category="biology",
        )
        self.assertEqual(script["narrative_structure"], "scientific_mechanism")
        full_text = " ".join(c["narration"] for c in script["chapters"])
        self.assertNotIn("In this chapter, we examine", full_text)
        self.assertNotIn("Understanding this development helps explain why", full_text)
        # Duration math must match exact word_count / MEASURED_DEFAULT_WPM * 60
        expected_dur = round((script["metrics"]["word_count"] / MEASURED_DEFAULT_WPM) * 60.0, 2)
        self.assertAlmostEqual(script["metrics"]["estimated_duration_sec"], expected_dur, places=2)

    def test_visual_evidence_four_classes_never_mislabel_synthetic_as_archival(self) -> None:
        supported = [{"claim_id": "CLM-001", "claim_classification": "established_fact", "source_type": "scientific_publication"}]
        arch = classify_visual_evidence(
            visual_treatment="archival_plate_composite",
            visual_motif="biographical_arc",
            has_verified_plate=True,
            supporting_claims=supported,
        )
        self.assertEqual(arch["visual_evidence_class"], "genuine_archival")

        sci = classify_visual_evidence(
            visual_treatment="real_geo_map",
            visual_motif="cartographic_atlas",
            has_verified_plate=False,
            supporting_claims=supported,
            source_is_sourced_map=True,
        )
        self.assertEqual(sci["visual_evidence_class"], "scientific_institutional")

        rec = classify_visual_evidence(
            visual_treatment="exploded_diagram",
            visual_motif="hydraulic_chamber",
            has_verified_plate=False,
            supporting_claims=supported,
        )
        self.assertEqual(rec["visual_evidence_class"], "evidence_based_reconstruction")
        self.assertTrue(rec["disclosure_required"])

        ill = classify_visual_evidence(
            visual_treatment="atmospheric_scene_plate",
            visual_motif="cartographic_atlas",
            has_verified_plate=False,
            supporting_claims=supported,
            source_is_sourced_map=False,
        )
        self.assertEqual(ill["visual_evidence_class"], "illustrative_conceptual")
        self.assertIn("NOT A SOURCED MAP", ill["disclosure_label"])

    def test_geographic_fallback_renders_cartographic_atlas_and_not_stratified_layers(self) -> None:
        director = VisualBriefDirector()
        for topic, narration in (
            (
                "Inca Empire and the Andes Road Network",
                "The Inca Empire linked highland cities across the Andes mountain range with a 40,000 kilometer road corridor.",
            ),
            (
                "Strait of Hormuz Global Oil Chokepoint",
                "The Strait of Hormuz forms a narrow maritime chokepoint carrying roughly 20 percent of global petroleum trade.",
            ),
        ):
            brief = director.build_shot_brief(
                shot={"shot_id": "s01", "description": narration, "visual_technique": "editorial_2d"},
                topic=topic,
                category="geography",
                chapter_title="Geography",
                recent_treatments=[],
            )
            self.assertEqual(brief["visual_motif"], "cartographic_atlas")
            self.assertEqual(brief["visual_evidence_class"], "illustrative_conceptual")
            # Force real_geo_map with network disabled + allow_illustrative_geo_fallback=True
            brief_geo = dict(brief)
            brief_geo["visual_treatment"] = "real_geo_map"
            brief_geo["allow_illustrative_geo_fallback"] = True
            with tempfile.TemporaryDirectory() as empty_geo:
                img, renderer_tag = render_visual_brief_frame(
                    brief=brief_geo,
                    width=960,
                    height=540,
                    progress=0.5,
                    allow_geo_network=False,
                    geo_cache_dir=Path(empty_geo),
                )
                self.assertEqual(img.size, (960, 540))
                self.assertIn("visual_brief:", renderer_tag)

        # Strict mode (allow_illustrative_geo_fallback=False) still raises UnresolvedVisualIntentError
        with tempfile.TemporaryDirectory() as empty_geo:
            with self.assertRaises(UnresolvedVisualIntentError):
                render_visual_brief_frame(
                    brief={
                        "shot_id": "s_strict",
                        "visual_treatment": "real_geo_map",
                        "narration_excerpt": "Unknown region with no local map tiles.",
                        "topic": "Unknown Region",
                        "allow_illustrative_geo_fallback": False,
                    },
                    width=640,
                    height=360,
                    allow_geo_network=False,
                    geo_cache_dir=Path(empty_geo),
                )

    def test_cause_effect_capitalization_preserves_scientific_tokens(self) -> None:
        self.assertEqual(_capitalize_clause("rapid capital flight across Asia"), "Rapid capital flight across Asia")
        self.assertEqual(_capitalize_clause("mRNA strands guide ribosome assembly"), "mRNA strands guide ribosome assembly")
        self.assertEqual(_capitalize_clause("pH shifts alter enzyme folding"), "pH shifts alter enzyme folding")

    def test_autonomous_topic_plan_offline_attaches_evidence_graph_and_metrics(self) -> None:
        plan = build_autonomous_topic_plan(
            topic="EUV Semiconductor Lithography",
            category="technology",
            target_duration_sec=120.0,
            allow_network_research=False,
        )
        self.assertEqual(plan["evidence_graph"]["schema"], EVIDENCE_GRAPH_SCHEMA)
        self.assertEqual(plan["narrative_structure"], "engineering_system")
        self.assertEqual(plan["research_metadata"]["network_status"], "offline_disabled")
        self.assertEqual(plan["script_metrics"]["unsupported_claims_count"], 1)
        # Every shot brief carries a valid visual_evidence_class
        for ch in plan["chapters"]:
            for sh in ch["shots"]:
                vb = sh["visual_brief"]
                self.assertIn(
                    vb["visual_evidence_class"],
                    ("genuine_archival", "scientific_institutional", "evidence_based_reconstruction", "illustrative_conceptual"),
                )


if __name__ == "__main__":
    unittest.main()
