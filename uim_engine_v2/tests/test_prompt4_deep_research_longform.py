"""Adversarial & long-form tests for Prompt 4/12 — Deep Research, Long-Form Narrative & Evidence Validation."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from uim_engine_v2.autonomous.research_intelligence import (
    MEASURED_DEFAULT_WPM,
    _fetch_crossref_sources,
    _fetch_openalex_sources,
    build_evidence_graph,
    build_researched_documentary_script,
    compute_adaptive_chapter_structure,
    gather_public_research,
    validate_narration_statistics,
)
from uim_engine_v2.orchestration.unified_pipeline import build_autonomous_topic_plan
from uim_engine_v2.visual_intelligence.visual_brief_director import _extract_key_entities


class TestPrompt4DeepResearchLongForm(unittest.TestCase):
    def test_adversarial_conflicting_historical_dates_and_severity(self) -> None:
        sources = [
            {
                "id": "EV-001",
                "title": "Chronicle A",
                "url": "https://archive.org/details/chronicle-a",
                "excerpt": "Construction of the Great Library of Alexandria began in 295 BCE under Ptolemy I Soter in Egypt.",
                "publication_date": "1998-01-01",
                "source_type": "historical_archive",
                "source_tier": "primary",
                "reliability": "primary_archive",
                "claim_status": "fact",
            },
            {
                "id": "EV-002",
                "title": "Monograph B",
                "url": "https://doi.org/10.1000/alexandria-study",
                "excerpt": "Construction of the Great Library of Alexandria began in 1820 under Ptolemy I Soter in Egypt.",
                "publication_date": "2020-05-10",
                "source_type": "scientific_publication",
                "source_tier": "primary",
                "reliability": "peer_reviewed",
                "claim_status": "fact",
            },
            {
                "id": "EV-003",
                "title": "Journal C",
                "url": "https://university.edu/alexandria-note",
                "excerpt": "Construction of the Great Library of Alexandria began in 1865 under Ptolemy I Soter in Egypt.",
                "publication_date": "2021-03-01",
                "source_type": "scientific_publication",
                "source_tier": "primary",
                "reliability": "peer_reviewed",
                "claim_status": "fact",
            },
        ]
        graph = build_evidence_graph("Library of Alexandria", sources, category="history", target_duration_sec=180.0)
        self.assertGreaterEqual(graph["summary"]["conflict_count"], 1)
        self.assertGreaterEqual(graph["summary"]["high_severity_conflicts"], 1)
        high_conflicts = [
            cf
            for c in graph["claims"]
            for cf in c["conflicting_evidence"]
            if cf.get("severity") == "high" and cf.get("unresolved") is True
        ]
        self.assertTrue(high_conflicts)

    def test_adversarial_unsupported_statistics_detection(self) -> None:
        sources = [{
            "id": "EV-001",
            "title": "Panama Canal",
            "url": "https://en.wikipedia.org/wiki/Panama_Canal",
            "excerpt": "The Panama Canal is an artificial 82 km waterway in Panama connecting the Atlantic Ocean with the Pacific Ocean.",
            "publication_date": "2026-01-10",
            "source_type": "encyclopedia_reference",
            "claim_status": "fact",
        }]
        graph = build_evidence_graph("Panama Canal", sources, category="engineering")
        narration = "The canal spans 82 km and generates 94% of global maritime revenue worth 42 billion dollars."
        flagged = validate_narration_statistics(narration, graph)
        flagged_stats = [f["statistic"] for f in flagged]
        self.assertTrue(any("94%" in s for s in flagged_stats))
        self.assertTrue(any("42 billion" in s.lower() for s in flagged_stats))
        self.assertFalse(any("82 km" in s.lower() for s in flagged_stats))

    def test_adversarial_syndicated_sources_not_counted_as_independent_corroboration(self) -> None:
        shared_copy = (
            "The Panama Canal locks lift ships 26 meters above sea level using gravity-fed water from Gatun Lake. "
            "Each lock chamber measures 33.5 meters wide and 305 meters long to accommodate ocean vessels."
        )
        sources = [
            {
                "id": "EV-001",
                "title": "Original Wire Report",
                "url": "https://wire-a.org/panama-locks",
                "excerpt": shared_copy,
                "publication_date": "2025-04-01",
                "source_type": "encyclopedia_reference",
                "claim_status": "fact",
            },
            {
                "id": "EV-002",
                "title": "Syndicated Mirror B",
                "url": "https://mirror-b.com/reprint/panama-locks",
                "excerpt": shared_copy,
                "publication_date": "2025-04-02",
                "source_type": "encyclopedia_reference",
                "claim_status": "fact",
            },
            {
                "id": "EV-003",
                "title": "Syndicated Mirror C",
                "url": "https://blog-c.net/panama-locks",
                "excerpt": shared_copy,
                "publication_date": "2025-04-03",
                "source_type": "encyclopedia_reference",
                "claim_status": "fact",
            },
        ]
        graph = build_evidence_graph("Panama Canal", sources, category="engineering")
        self.assertEqual(graph["syndicated_duplicates_filtered"], 2)
        self.assertEqual(graph["sources_count"], 1)
        for c in graph["claims"]:
            self.assertEqual(c["independent_corroboration_count"], 0)

    def test_independent_corroboration_across_distinct_hosts_succeeds(self) -> None:
        sources = [
            {
                "id": "EV-001",
                "title": "Wikipedia Overview",
                "url": "https://en.wikipedia.org/wiki/Panama_Canal",
                "excerpt": "Gravity-fed water from Gatun Lake fills the Panama Canal lock chambers to lift ships across the isthmus.",
                "publication_date": "2026-01-01",
                "source_type": "encyclopedia_reference",
                "claim_status": "fact",
            },
            {
                "id": "EV-002",
                "title": "Engineering Study",
                "url": "https://doi.org/10.1000/panama-hydraulics",
                "excerpt": "Hydrological measurements confirm that Gatun Lake supplies gravity-fed water to operate the Panama Canal lock chambers daily.",
                "publication_date": "2023-06-15",
                "source_type": "scientific_publication",
                "source_tier": "primary",
                "reliability": "peer_reviewed",
                "claim_status": "fact",
            },
        ]
        graph = build_evidence_graph("Panama Canal", sources, category="engineering")
        self.assertEqual(graph["syndicated_duplicates_filtered"], 0)
        self.assertEqual(graph["primary_sources_count"], 1)
        self.assertEqual(graph["secondary_sources_count"], 1)
        self.assertTrue(any(c["independent_corroboration_count"] >= 1 for c in graph["claims"]))

    def test_adversarial_missing_paper_abstracts_are_skipped_not_fabricated(self) -> None:
        fake_crossref = {
            "message": {
                "items": [
                    {"DOI": "10.1000/no-abs", "title": ["Paper Without Abstract"], "URL": "https://doi.org/10.1000/no-abs"},
                    {
                        "DOI": "10.1000/with-abs",
                        "title": ["Paper With Abstract"],
                        "URL": "https://doi.org/10.1000/with-abs",
                        "abstract": "<jats:p>This peer-reviewed study measures extreme ultraviolet lithography mirror reflectivity at 13.5 nanometers across multilayer silicon coatings.</jats:p>",
                        "published-print": {"date-parts": [[2024, 5, 1]]},
                    },
                ]
            }
        }
        with patch("uim_engine_v2.autonomous.research_intelligence._http_get_json_polite", return_value=fake_crossref):
            srcs, errs, skipped = _fetch_crossref_sources("EUV lithography", max_items=3)
        self.assertEqual(errs, [])
        self.assertEqual(skipped, 1)
        self.assertEqual(len(srcs), 1)
        self.assertEqual(srcs[0]["source_tier"], "primary")

        fake_openalex = {
            "results": [
                {"id": "https://openalex.org/W1", "title": "No Abstract Work", "abstract_inverted_index": None},
            ]
        }
        with patch("uim_engine_v2.autonomous.research_intelligence._http_get_json_polite", return_value=fake_openalex):
            oa_srcs, _, oa_skipped = _fetch_openalex_sources("EUV lithography", max_items=2)
        self.assertEqual(oa_srcs, [])
        self.assertEqual(oa_skipped, 1)

    def test_adversarial_misleading_publication_date_flagged(self) -> None:
        sources = [{
            "id": "EV-001",
            "title": "Anachronistic Record",
            "url": "https://example.org/anachronistic",
            "excerpt": "The James Webb Space Telescope deployed its primary mirror at Lagrange Point 2 in 2022.",
            "publication_date": "1999-05-01",
            "source_type": "encyclopedia_reference",
            "claim_status": "fact",
        }]
        graph = build_evidence_graph("James Webb Space Telescope", sources, category="astronomy")
        self.assertGreaterEqual(graph["summary"]["publication_date_warnings"], 1)
        c = graph["claims"][0]
        self.assertIn("2022", c["event_dates"])
        self.assertIn("Misleading publication date", str(c["publication_date_warning"]))
        self.assertEqual(c["uncertainty"], "high")

    def test_adversarial_insufficient_source_depth_and_no_fabricated_duration_padding(self) -> None:
        # Only 2 short sentences for a 20-minute (1200s = 2640 words) documentary!
        sources = [{
            "id": "EV-001",
            "title": "Brief Stub",
            "url": "https://en.wikipedia.org/wiki/Brief_Stub",
            "excerpt": (
                "The Antikythera mechanism is an ancient Greek hand-powered astronomical device discovered in 1901. "
                "It used bronze gears to predict lunar phases and eclipse cycles."
            ),
            "publication_date": "2026-01-01",
            "source_type": "encyclopedia_reference",
            "claim_status": "fact",
        }]
        specs = compute_adaptive_chapter_structure(1200.0)
        self.assertEqual(len(specs), 10)
        graph = build_evidence_graph("Antikythera mechanism", sources, category="history", target_duration_sec=1200.0)
        # Critically: evidence_coverage_ratio must NOT be 1.00 when only 2 sentences exist for 20 minutes!
        self.assertLess(graph["summary"]["evidence_coverage_ratio"], 0.55)
        script = build_researched_documentary_script(
            topic="Antikythera mechanism",
            chapter_specs=specs,
            evidence_graph=graph,
            category="history",
            network_status="live_verified",
        )
        m = script["metrics"]
        self.assertFalse(m["duration_supported"])
        self.assertEqual(m["duration_status"], "live_source_depth_insufficient")
        self.assertGreater(m["duration_shortfall_sec"], 1100.0)
        self.assertEqual(m["duplicate_sentences"], 0)
        self.assertEqual(len(m["chapter_word_distribution"]), 10)

    def test_offline_cache_preservation_and_honest_shortfall(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td)
            # 1. Offline with empty cache -> offline_insufficient, 0 supported words
            plan_empty = build_autonomous_topic_plan(
                topic="Strait of Hormuz",
                category="geography",
                target_duration_sec=600.0,
                allow_network_research=False,
                research_cache_dir=cache_dir,
            )
            self.assertEqual(plan_empty["research_metadata"]["network_status"], "offline_disabled")
            self.assertFalse(plan_empty["script_metrics"]["duration_supported"])
            self.assertEqual(plan_empty["script_metrics"]["supported_word_count"], 0)
            self.assertEqual(plan_empty["script_metrics"]["duration_status"], "offline_insufficient")

            # 2. Seed verified cache file -> offline_cached reuses verified sources honestly
            cached_payload = {
                "topic": "Strait of Hormuz",
                "category": "geography",
                "retrieval_date": "2026-12-29",
                "sources": [{
                    "id": "EV-001",
                    "title": "Strait of Hormuz",
                    "url": "https://en.wikipedia.org/wiki/Strait_of_Hormuz",
                    "excerpt": (
                        "The Strait of Hormuz connects the Persian Gulf with the Gulf of Oman and the Arabian Sea. "
                        "At its narrowest point the strait is roughly 39 kilometers wide and carries about 20 percent of global petroleum trade."
                    ),
                    "publication_date": "2026-12-01",
                    "source_type": "encyclopedia_reference",
                    "claim_status": "fact",
                }],
                "archival_media_records": [],
                "errors": [],
            }
            from uim_engine_v2.autonomous.research_intelligence import _cache_file_for_topic
            _cache_file_for_topic(cache_dir, "Strait of Hormuz").write_text(
                json.dumps(cached_payload), encoding="utf-8"
            )
            plan_cached = build_autonomous_topic_plan(
                topic="Strait of Hormuz",
                category="geography",
                target_duration_sec=600.0,
                allow_network_research=False,
                research_cache_dir=cache_dir,
            )
            self.assertEqual(plan_cached["research_metadata"]["network_status"], "offline_cached")
            self.assertTrue(plan_cached["research_metadata"]["cache_hit"])
            self.assertGreater(plan_cached["script_metrics"]["supported_word_count"], 30)
            # Still honestly reports shortfall for 10m target!
            self.assertFalse(plan_cached["script_metrics"]["duration_supported"])
            self.assertEqual(plan_cached["script_metrics"]["duration_status"], "offline_cache_insufficient")

    def test_adaptive_chapter_scaling_30s_to_60m_and_entity_headlines(self) -> None:
        self.assertEqual(len(compute_adaptive_chapter_structure(30.0)), 2)
        self.assertEqual(len(compute_adaptive_chapter_structure(60.0)), 2)
        self.assertEqual(len(compute_adaptive_chapter_structure(180.0)), 3)
        self.assertEqual(len(compute_adaptive_chapter_structure(600.0)), 7)
        self.assertEqual(len(compute_adaptive_chapter_structure(1200.0)), 10)
        self.assertEqual(len(compute_adaptive_chapter_structure(3600.0)), 15)

        self.assertIn("Inca Empire", _extract_key_entities("The Inca Empire linked highland cities across the Andes.", "Inca Empire"))
        self.assertIn("Strait of Hormuz", _extract_key_entities("The Strait of Hormuz forms a narrow maritime chokepoint.", "Strait of Hormuz"))


if __name__ == "__main__":
    unittest.main()
