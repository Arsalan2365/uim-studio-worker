"""Automated tests for Prompt 5/12 — Full-Text Ingestion, Rate Limiting, Caching & Editorial Quality."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from uim_engine_v2.autonomous.research_intelligence import (
    PerHostRateLimiter,
    _clean_ocr_fulltext,
    _http_get_bytes_polite,
    _parse_jats_fulltext_sections,
    build_evidence_graph,
    build_researched_documentary_script,
    compute_adaptive_chapter_structure,
    evaluate_documentary_quality,
)
from uim_engine_v2.visual_intelligence.visual_brief_director import _clean_editorial_text


class TestPrompt5FullTextEditorialQuality(unittest.TestCase):
    def test_europepmc_jats_fulltext_xml_parser_filters_boilerplate_sections(self) -> None:
        sample_xml = b"""
        <article>
          <body>
            <sec>
              <title>Introduction</title>
              <p>Neutron stars are the collapsed degenerate cores of massive supergiant stars formed during core-collapse supernovae, packing roughly 1.4 solar masses inside a radius near twelve kilometers across extreme gravitational fields.</p>
            </sec>
            <sec>
              <title>Equation of State</title>
              <p>Observations from NICER and gravitational wave detectors constrain the nuclear equation of state at supranuclear densities where protons and electrons combine into neutron-rich matter.</p>
            </sec>
            <sec>
              <title>Acknowledgments</title>
              <p>The authors thank the funding agency and administrative staff for generous travel grants and secretarial support during preparation of this manuscript.</p>
            </sec>
            <sec>
              <title>References</title>
              <p>Smith et al. 2019 Astrophysical Journal 880 12.</p>
            </sec>
          </body>
        </article>
        """
        secs = _parse_jats_fulltext_sections(sample_xml, max_sections=5)
        titles = [t for t, _ in secs]
        self.assertIn("Introduction", titles)
        self.assertIn("Equation of State", titles)
        self.assertNotIn("Acknowledgments", titles)
        self.assertNotIn("References", titles)

    def test_persistent_per_host_rate_limiter_and_http_disk_cache(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            state_file = Path(td) / "_host_rate_limits.json"
            http_cache = Path(td) / "_http_cache"
            limiter = PerHostRateLimiter(state_file, default_interval_sec=0.05)
            limiter.wait_for_host("https://example.org/resource-1")
            self.assertTrue(state_file.exists())

            # Reload from disk to verify persistence
            limiter2 = PerHostRateLimiter(state_file, default_interval_sec=0.05)
            self.assertIn("example.org", limiter2._last_hit)

            # Verify HTTP disk cache serves second request without calling urlopen
            class _FakeResp:
                def __init__(self, payload: bytes) -> None:
                    self._buf = [payload, b""]

                def read(self, _n: int = 65536) -> bytes:
                    return self._buf.pop(0) if self._buf else b""

                def __enter__(self) -> "_FakeResp":
                    return self

                def __exit__(self, *_args: object) -> None:
                    return None

            with patch("urllib.request.urlopen", return_value=_FakeResp(b'{"ok": true}')) as mock_open:
                b1 = _http_get_bytes_polite(
                    "https://example.org/cached-test",
                    rate_limiter=limiter2,
                    http_cache_dir=http_cache,
                )
                b2 = _http_get_bytes_polite(
                    "https://example.org/cached-test",
                    rate_limiter=limiter2,
                    http_cache_dir=http_cache,
                )
                self.assertEqual(b1, b'{"ok": true}')
                self.assertEqual(b2, b'{"ok": true}')
                self.assertEqual(mock_open.call_count, 1)

    def test_ipa_and_editorial_citation_stripping(self) -> None:
        raw = (
            "The Inca Empire (Quechua: Tawantinsuyu, pronounced [taˈwantiŋ ˈsuju], lit. 'land of four parts') "
            "was the largest empire in pre-Columbian America[1][citation needed] (listen)."
        )
        cleaned = _clean_editorial_text(raw)
        self.assertNotIn("pronounced", cleaned.lower())
        self.assertNotIn("ˈ", cleaned)
        self.assertNotIn("[1]", cleaned)
        self.assertNotIn("citation needed", cleaned.lower())
        self.assertIn("Inca Empire", cleaned)
        self.assertIn("largest empire in pre-Columbian America", cleaned)

    def test_supported_duration_allocation_eliminates_thin_trailing_chapters(self) -> None:
        # 10 verified sentences (~210 words = ~95s) requested as a 60-minute (3600s) documentary
        sentences = [
            f"Verified archival record {i} documents how Andean engineers built stone terraces and irrigation canals across steep mountain valleys in sector {i}."
            for i in range(1, 11)
        ]
        sources = [{
            "id": "EV-001",
            "title": "Andean Engineering",
            "section_title": "Terraces",
            "url": "https://archive.org/details/andean-eng",
            "excerpt": " ".join(sentences),
            "publication_date": "1995-01-01",
            "source_type": "historical_archive",
            "source_tier": "primary",
            "reliability": "primary_archive",
            "claim_status": "fact",
        }]
        specs_60m = compute_adaptive_chapter_structure(3600.0)
        self.assertEqual(len(specs_60m), 15)
        graph = build_evidence_graph("Inca Empire", sources, category="history", target_duration_sec=3600.0)
        script = build_researched_documentary_script(
            topic="Inca Empire",
            chapter_specs=specs_60m,
            evidence_graph=graph,
            category="history",
            allocate_by_supported_duration=True,
        )
        m = script["metrics"]
        self.assertEqual(m["requested_chapters"], 15)
        self.assertLessEqual(m["allocated_chapters"], 3)
        self.assertFalse(m["duration_supported"])
        self.assertGreater(m["duration_shortfall_sec"], 3400.0)
        # Zero thin (<55 word) supported chapters!
        qe = script["quality_evaluation"]
        self.assertEqual(qe["weak_chapter_progression"]["thin_supported_chapters"], [])
        self.assertEqual(qe["formulaic_transitions"]["count"], 0)
        self.assertTrue(qe["editorial_gate_passed"])

    def test_editorial_quality_evaluator_catches_formulaic_and_sensational_prose(self) -> None:
        bad_script = {
            "chapters": [
                {
                    "chapter_id": "c01",
                    "title": "Same Title",
                    "status": "supported",
                    "word_count": 28,
                    "narration": "Verified records anchor this story [taˈwantiŋ]. It changed history forever and shocked the entire world.",
                },
                {
                    "chapter_id": "c02",
                    "title": "Same Title",
                    "status": "supported",
                    "word_count": 22,
                    "narration": "Turning to the next chapter, verified records anchor this story again.",
                },
            ],
            "metrics": {
                "target_duration_sec": 300.0,
                "supported_estimated_duration_sec": 22.7,
                "duration_shortfall_sec": 277.3,
                "duration_supported": False,
                "duration_status": "live_source_depth_insufficient",
                "duplicate_sentences": 1,
            },
        }
        empty_graph = {"claims": [], "summary": {}, "distinct_hosts": [], "distinct_providers": []}
        qe = evaluate_documentary_quality(bad_script, empty_graph)
        self.assertFalse(qe["editorial_gate_passed"])
        self.assertGreaterEqual(qe["formulaic_transitions"]["count"], 2)
        self.assertGreaterEqual(qe["unsupported_dramatic_claims"]["count"], 2)
        self.assertTrue(qe["narration_readability"]["has_ipa_artifacts"])
        self.assertEqual(qe["weak_chapter_progression"]["duplicate_titles_count"], 1)
        self.assertEqual(len(qe["weak_chapter_progression"]["thin_supported_chapters"]), 2)

    def test_clean_ocr_fulltext_filters_noise(self) -> None:
        noisy = (
            "||| 123 ### @@@ ^^^ 888999 *** %%% $$$ !!! ???\n\n"
            "The Panama Canal construction required excavating millions of cubic meters of rock across the Culebra Cut while managing tropical rainfall and landslides.\n\n"
            "000 111 222 ~~~ ___ === +++ --- /// \\\\\\"
        )
        cleaned = _clean_ocr_fulltext(noisy, "Panama Canal")
        self.assertIn("Panama Canal construction", cleaned)
        self.assertNotIn("###", cleaned)


if __name__ == "__main__":
    unittest.main()
