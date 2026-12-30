"""Prompt 6/12 tests: narrative coherence, non-encyclopedic openings, source balance,
duration ±5% accuracy (adaptive + measured TTS), and strengthened quality evaluation.
"""

from __future__ import annotations

import unittest

from uim_engine_v2.autonomous.research_intelligence import (
    _is_broken_fragment,
    _is_encyclopedia_definition,
    _split_clean_sentences,
    build_evidence_graph,
    build_researched_documentary_script,
    compute_adaptive_chapter_structure,
    estimate_narration_duration_sec,
    evaluate_documentary_quality,
)


def _make_rich_synthetic_sources(topic: str, n_pri: int = 8, n_sec: int = 8) -> list[dict]:
    """Build multi-host synthetic verified sources with rich distinct factual sentences."""
    sources: list[dict] = []
    # Secondary encyclopedia-style source starting with textbook definition
    sources.append({
        "id": "EV-001",
        "title": f"{topic} — Overview",
        "section_title": "Overview",
        "url": f"https://en.wikipedia.org/wiki/{topic.replace(' ', '_')}#Overview",
        "excerpt": (
            f"The {topic} (Spanish: {topic} Local) is a major complex system documented across multiple centuries. "
            f"Engineers and historians first surveyed the {topic} corridor in 1854 after earlier proposals failed. "
            f"By 1914, the completed {topic} network carried over 14,000 vessels annually across a 82 km passage. "
            f"Modern operations still rely on freshwater reservoirs supplying 52 million gallons per transit."
        ),
        "publication_date": "2026-01-10",
        "claim_status": "fact",
        "source_type": "encyclopedia_reference",
        "source_tier": "secondary",
        "reliability": "high_secondary",
        "source_provider": "wikipedia_sections_api",
    })
    for i in range(n_sec):
        yr = 1860 + i * 15
        sources.append({
            "id": f"EV-S{i+2:02d}",
            "title": f"{topic} — Section {i+1}",
            "section_title": f"Historical Phase {i+1}",
            "url": f"https://en.wikipedia.org/wiki/{topic.replace(' ', '_')}#Phase_{i+1}",
            "excerpt": (
                f"In {yr}, survey teams mapped structural gradients across sector {i+1} of the {topic} project using precision leveling instruments. "
                f"Construction crews excavated {12 + i * 3} million cubic meters of rock and clay while mitigating seasonal rainfall runoff. "
                f"Regional trade volumes expanded by {18 + i * 4}% within five years of opening sector {i+1} to commercial traffic. "
                f"Long-term maintenance records from {yr + 10} documented enduring structural resilience under heavy operational loads."
            ),
            "publication_date": "2026-01-10",
            "claim_status": "fact",
            "source_type": "encyclopedia_reference",
            "source_tier": "secondary",
            "reliability": "high_secondary",
            "source_provider": "wikipedia_sections_api",
        })
    hosts = [
        ("doi.org", "openalex_public_api", "scientific_publication"),
        ("europepmc.org", "europepmc_public_api", "scientific_publication"),
        ("archive.org", "internet_archive_fulltext", "historical_archive"),
        ("en.wikisource.org", "wikisource_public_domain", "historical_archive"),
    ]
    for i in range(n_pri):
        host, prov, stype = hosts[i % len(hosts)]
        yr = 1875 + i * 14
        sources.append({
            "id": f"EV-P{i+1:02d}",
            "title": f"Primary Study {i+1} on {topic}",
            "section_title": "Primary Analysis" if i % 2 == 0 else "Legacy & Impact",
            "url": f"https://{host}/study/{topic.lower().replace(' ', '-')}-{i+1}",
            "excerpt": (
                f"Hydrological measurements recorded in {yr} showed the {topic} watershed delivering {45 + i * 5} million gallons during peak dry seasons. "
                f"Archival engineering blueprints for {topic} revealed how multi-chamber lock gates balanced hydrostatic pressure across {20 + i} meters of elevation. "
                f"Independent shipping manifests confirmed that {topic} cut interoceanic voyage distances by {7000 + i * 250} km for Pacific-bound freighters. "
                f"Today, the enduring legacy of {topic} continues to reshape global supply chains and climate-resilience planning worldwide."
            ),
            "publication_date": f"{min(2025, yr + 5)}-06-01",
            "claim_status": "fact",
            "source_type": stype,
            "source_tier": "primary",
            "reliability": "peer_reviewed" if stype == "scientific_publication" else "primary_archive",
            "source_provider": prov,
        })
    return sources


class TestPrompt6NarrativeCoherenceDurationBalance(unittest.TestCase):
    def test_abbreviations_ocr_hyphens_and_dangling_fragments_cleaned(self) -> None:
        raw = (
            "The Inca Empire (Quechua: Tawantinsuyu) maintained records through knotted cords (e.g. khipu archives). "
            "J. F. Stevens reorganized rail logistics across pro- cesses in the U.S. engineering division. "
            "Shonts, and a new chief engineer was appointed in 1905. "
            "This chapter is focused on cataloging archival footnotes for specialists. "
            "I argue that earlier monographs overlooked coastal trade."
        )
        sents = _split_clean_sentences(raw)
        joined = " ".join(sents)
        self.assertNotIn("Quechua:", joined)
        self.assertIn("processes", joined)
        self.assertIn("J. F. Stevens", joined)
        self.assertIn("(e.g. khipu archives)", joined)
        self.assertFalse(any(s.startswith("Shonts,") for s in sents))
        self.assertFalse(any(s.lower().startswith("this chapter is focused") for s in sents))
        self.assertFalse(any(s.lower().startswith("i argue") for s in sents))
        self.assertTrue(_is_broken_fragment("Shonts, and a new chief engineer was appointed."))
        self.assertTrue(_is_broken_fragment("Researchers speculated on written communication (e.g."))

    def test_non_encyclopedic_opening_and_paragraph_continuity(self) -> None:
        sources = _make_rich_synthetic_sources("Alpine Aqueduct", n_pri=6, n_sec=6)
        graph = build_evidence_graph("Alpine Aqueduct", sources, category="engineering", target_duration_sec=300.0)
        specs = compute_adaptive_chapter_structure(300.0)
        script = build_researched_documentary_script(
            topic="Alpine Aqueduct",
            chapter_specs=specs,
            evidence_graph=graph,
            category="engineering",
            allocate_by_supported_duration=True,
        )
        qe = script["quality_evaluation"]
        self.assertFalse(qe["opening_strength"]["starts_with_encyclopedia_definition"])
        self.assertGreaterEqual(qe["opening_strength"]["score"], 0.85)
        self.assertEqual(qe["paragraph_continuity"]["unresolved_pronoun_openings_count"], 0)
        self.assertEqual(qe["paragraph_continuity"]["abrupt_connector_openings_count"], 0)
        self.assertEqual(qe["dangling_sentences"]["count"], 0)
        self.assertEqual(qe["narrative_coherence"]["canned_bridge_count"], 0)
        self.assertTrue(qe["editorial_gate_passed"])

    def test_duration_accuracy_within_5pct_and_measured_tts_override(self) -> None:
        # Build genuinely distinct sentences (no repeated boilerplate) for 180s target (~396 words)
        distinct_topics = [
            "granite foundation blocks", "hydraulic valve chambers", "steel miter gates",
            "upstream reservoir spillways", "centrifugal drainage pumps", "towing locomotive tracks",
            "tidal surge barriers", "reinforced concrete culverts", "sedimentation basins",
            "emergency stop-log dams", "hydroelectric control turbines", "winter ice-deflection booms",
            "vessel draft sensors", "automated signal towers", "deep-water approach channels",
            "masonry retaining embankments", "seismic expansion joints", "salinity mitigation locks",
        ]
        sources = _make_rich_synthetic_sources("Maritime Lock System", n_pri=2, n_sec=2)
        for idx, feat in enumerate(distinct_topics):
            yr = 1880 + idx * 7
            host = "doi.org" if idx % 2 == 0 else "en.wikipedia.org"
            sources.append({
                "id": f"EV-D{idx:02d}",
                "title": f"Maritime Lock System — {feat.title()}",
                "section_title": feat.title(),
                "url": f"https://{host}/maritime-lock/{idx}",
                "excerpt": (
                    f"In {yr}, chief engineers installed {feat} across the Maritime Lock System to withstand {22 + idx * 4} meters of hydrostatic load. "
                    f"Field inspections documented how {feat} reduced transit delays by {9 + idx}% during seasonal shipping surges across the corridor."
                ),
                "publication_date": f"{min(2025, yr + 8)}-04-01",
                "claim_status": "fact",
                "source_type": "scientific_publication" if idx % 2 == 0 else "encyclopedia_reference",
                "source_tier": "primary" if idx % 2 == 0 else "secondary",
                "reliability": "peer_reviewed" if idx % 2 == 0 else "high_secondary",
                "source_provider": "openalex_public_api" if idx % 2 == 0 else "wikipedia_sections_api",
            })
        graph = build_evidence_graph("Maritime Lock System", sources, category="engineering", target_duration_sec=180.0)
        specs = compute_adaptive_chapter_structure(180.0)
        script = build_researched_documentary_script(
            topic="Maritime Lock System",
            chapter_specs=specs,
            evidence_graph=graph,
            category="engineering",
            allocate_by_supported_duration=True,
        )
        da = script["quality_evaluation"]["duration_accuracy"]
        self.assertTrue(da["duration_supported"])
        self.assertTrue(da["within_5pct_tolerance"])
        self.assertLessEqual(abs(da["duration_error_pct"]), 5.0)

        # Verify measured TTS duration path overrides flat 132 WPM assumption
        meas_map = {ch["chapter_id"]: round(float(ch["target_duration_sec"]) * 1.01, 2) for ch in script["chapters"]}
        script_meas = build_researched_documentary_script(
            topic="Maritime Lock System",
            chapter_specs=specs,
            evidence_graph=graph,
            category="engineering",
            allocate_by_supported_duration=True,
            measured_tts_durations_sec=meas_map,
        )
        self.assertIsNotNone(script_meas["metrics"]["measured_duration_sec"])
        self.assertAlmostEqual(script_meas["metrics"]["measured_duration_sec"], sum(meas_map.values()), places=1)

        # Prosody estimator slows down slightly on dense technical vocabulary vs simple prose
        _, wpm_simple = estimate_narration_duration_sec("The sun rose over the red hills and the sea grew calm.")
        _, wpm_dense = estimate_narration_duration_sec(
            "Electroencephalographic magnetohydrodynamics at 14,500 kelvin demonstrates anisotropic superconductivity."
        )
        self.assertLess(wpm_dense, wpm_simple)

    def test_source_balance_and_irrelevant_source_filtering(self) -> None:
        sources = _make_rich_synthetic_sources("Tidal Turbines", n_pri=6, n_sec=6)
        # Inject an off-topic primary paper that should be filtered out by relevance
        sources.append({
            "id": "EV-NOISE",
            "title": "Medieval Pottery Glazes in Northern France",
            "section_title": "Abstract",
            "url": "https://doi.org/10.9999/offtopic-pottery",
            "excerpt": "Ceramic kilns excavated near Rouen demonstrate lead-glaze firing temperatures around 950 degrees.",
            "publication_date": "2024-03-01",
            "claim_status": "fact",
            "source_type": "scientific_publication",
            "source_tier": "primary",
            "reliability": "peer_reviewed",
            "source_provider": "openalex_public_api",
        })
        graph = build_evidence_graph("Tidal Turbines", sources, category="engineering", target_duration_sec=300.0)
        claim_urls = {c["source_url"] for c in graph["claims"]}
        self.assertNotIn("https://doi.org/10.9999/offtopic-pottery", claim_urls)

        specs = compute_adaptive_chapter_structure(300.0)
        script = build_researched_documentary_script(
            topic="Tidal Turbines",
            chapter_specs=specs,
            evidence_graph=graph,
            category="engineering",
            allocate_by_supported_duration=True,
        )
        sc = script["quality_evaluation"]["source_concentration"]
        self.assertGreater(sc["script_primary_word_share"], 0.25)
        self.assertLess(sc["script_wikipedia_word_share"], 0.75)

    def test_quality_evaluator_catches_injected_defects(self) -> None:
        sources = _make_rich_synthetic_sources("Geothermal Grid", n_pri=2, n_sec=2)
        graph = build_evidence_graph("Geothermal Grid", sources, category="engineering", target_duration_sec=120.0)
        bad_script = {
            "topic": "Geothermal Grid",
            "opening_strategy": "fallback",
            "chapters": [
                {
                    "chapter_id": "c01",
                    "title": "Geothermal Grid: Overview",
                    "act_key": "orientation",
                    "status": "supported",
                    "word_count": 70,
                    "claim_ids": ["CLM-001"],
                    "narration": (
                        "The Geothermal Grid is a power network. "
                        "Shonts, and a new chief engineer was appointed. "
                        "Secret alien superconductors caused the turbine meltdown in 2099. "
                        "Retrieved accounts diverge here: ['a', 'b'] gap=10y."
                    ),
                },
                {
                    "chapter_id": "c02",
                    "title": "Next",
                    "act_key": "impact_legacy",
                    "status": "supported",
                    "word_count": 60,
                    "claim_ids": ["CLM-002"],
                    "narration": (
                        "He wrote in his journal about steam pressure. "
                        "Those developments left consequences that outlasted the immediate moment."
                    ),
                },
            ],
            "metrics": {
                "target_duration_sec": 120.0,
                "supported_estimated_duration_sec": 59.0,
                "duration_error_pct": -50.8,
                "within_5pct_tolerance": False,
                "duration_supported": False,
                "duration_status": "live_source_depth_insufficient",
                "duplicate_sentences": 0,
            },
        }
        qe = evaluate_documentary_quality(bad_script, graph)
        self.assertFalse(qe["editorial_gate_passed"])
        self.assertTrue(qe["opening_strength"]["starts_with_encyclopedia_definition"])
        self.assertGreaterEqual(qe["dangling_sentences"]["count"], 1)
        self.assertGreaterEqual(qe["paragraph_continuity"]["unresolved_pronoun_openings_count"], 1)
        self.assertGreaterEqual(qe["unsupported_causal_claims"]["count"], 1)
        self.assertTrue(qe["narration_readability"]["has_debug_repr_artifacts"])
        self.assertGreaterEqual(qe["narrative_coherence"]["canned_bridge_count"], 1)


if __name__ == "__main__":
    unittest.main()
