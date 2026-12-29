"""Phase 3.13 unit and regression tests for shadow-mode visual intelligence gates."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

from uim_engine_v2.visual_intelligence.preflight_gates import evaluate_plan_preflight
from uim_engine_v2.visual_intelligence.shot_variation_linter import lint_shot_variation
from uim_engine_v2.visual_intelligence.slideshow_risk import score_slideshow_risk

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_rich_plan(genre: str) -> dict:
    return {
        "episode_id": f"test_{genre}",
        "category": genre,
        "chapters": [
            {
                "chapter_id": "c01",
                "title": "Opening",
                "shots": [
                    {
                        "shot_id": "s01",
                        "treatment": "hero_establishing",
                        "shot_size": "wide",
                        "motion_profile": "slow_push",
                        "composition": "rule_of_thirds",
                        "transition": "fade_in",
                        "narrative_purpose": "Establish setting and scale",
                        "primary_asset": "assets/s01.jpg",
                        "evidence_refs": ["ref_1"],
                        "description": "Wide dawn view of the bronze observatory mechanism.",
                    },
                    {
                        "shot_id": "s02",
                        "treatment": "detail_closeup_crop",
                        "shot_size": "closeup",
                        "motion_profile": "pan_right",
                        "composition": "centered_macro",
                        "transition": "cut",
                        "narrative_purpose": "Reveal corroded gear tooth profile",
                        "primary_asset": "assets/s02.jpg",
                        "evidence_refs": ["ref_2"],
                        "description": "Macro view of interlocking bronze epicyclic gear teeth.",
                    },
                    {
                        "shot_id": "s03",
                        "treatment": "document_examination",
                        "shot_size": "medium",
                        "motion_profile": "static",
                        "intentional_static": True,
                        "static_reason": "Viewer reads primary archival inscription.",
                        "composition": "flat_lay",
                        "transition": "dissolve",
                        "narrative_purpose": "Inspect dated archival ledger entry",
                        "primary_asset": "assets/s03.jpg",
                        "evidence_refs": ["ref_3"],
                        "description": "Contemplative hold on 1901 museum catalog manuscript.",
                    },
                    {
                        "shot_id": "s04",
                        "treatment": "animated_diagram",
                        "shot_size": "medium_wide",
                        "motion_profile": "orbit",
                        "composition": "split_comparison",
                        "transition": "match_cut",
                        "narrative_purpose": "Demonstrate thermodynamic efficiency ratio",
                        "primary_asset": "assets/s04.png",
                        "evidence_refs": ["ref_4"],
                        "description": "Cutaway showing thermodynamic heat transfer across chamber walls.",
                    },
                ],
            }
        ],
    }


class TestPhase313VisualIntelligence(unittest.TestCase):
    def test_all_five_genres_score_clean_and_non_blocking(self) -> None:
        for genre in ("history", "science", "space", "mystery", "engineering"):
            plan = _make_rich_plan(genre)
            snapshot = copy.deepcopy(plan)
            report = evaluate_plan_preflight(plan)
            self.assertEqual(plan, snapshot, "Shadow gate must not mutate input plan")
            self.assertEqual(report["mode"], "shadow")
            self.assertFalse(report["blocking"])
            self.assertEqual(report["genre"], genre)
            self.assertLess(report["slideshow_risk"]["average_score"], 2.0)
            self.assertLess(report["shot_variation"]["variation_score"], 1.5)
            # Word-boundary guard: 'thermodynamic' must NOT trigger 'dynamic'
            self.assertEqual(report["shot_variation"]["generic_phrase_hits"], [])

    def test_intentional_static_exempted_from_motion_penalty(self) -> None:
        plan = _make_rich_plan("history")
        res = score_slideshow_risk(plan)
        self.assertEqual(res["dimensions"]["insufficient_meaningful_motion"]["score"], 0.0)
        self.assertTrue(any("s03" in msg for msg in res["false_positive_indicators"]))

    def test_intentional_motif_repetition_exempted(self) -> None:
        plan = {
            "category": "mystery",
            "chapters": [
                {
                    "chapter_id": "c01",
                    "shots": [
                        {
                            "shot_id": f"m{i}",
                            "treatment": "hero_establishing",
                            "shot_size": "wide",
                            "motion_profile": "slow_push",
                            "visual_metaphor": "locked_brass_dial",
                            "is_motif": True,
                            "motif_id": "brass_dial",
                            "primary_asset": f"a{i}.jpg",
                            "evidence_refs": [f"e{i}"],
                            "description": "Recurring brass dial motif connecting clues across chapters.",
                        }
                        for i in range(4)
                    ],
                }
            ],
        }
        report = evaluate_plan_preflight(plan)
        self.assertEqual(report["slideshow_risk"]["dimensions"]["repetitive_visual_treatments"]["score"], 0.0)
        self.assertEqual(report["shot_variation"]["warnings"], [])
        self.assertGreater(len(report["false_positive_indicators"]), 0)

    def test_detects_weak_generic_descriptions_and_repetitive_compositions(self) -> None:
        plan = {
            "category": "space",
            "chapters": [
                {
                    "chapter_id": "c01",
                    "shots": [
                        {
                            "shot_id": f"w{i}",
                            "treatment": "kinetic_thesis",
                            "shot_size": "medium",
                            "motion_profile": "static",
                            "composition": "centered",
                            "transition": "cut",
                            "description": "A stunning, breathtaking, dynamic futuristic cinematic 3D flythrough.",
                        }
                        for i in range(5)
                    ],
                }
            ],
        }
        report = evaluate_plan_preflight(plan)
        sr = report["slideshow_risk"]
        sv = report["shot_variation"]
        self.assertGreaterEqual(sr["average_score"], 3.0)
        self.assertGreater(sr["dimensions"]["excessive_typography_dependence"]["score"], 3.0)
        self.assertGreater(sr["dimensions"]["unsupported_cinematic_claims"]["score"], 3.0)
        self.assertGreater(sr["dimensions"]["insufficient_meaningful_motion"]["score"], 3.0)
        rules = {w["rule"] for w in sv["warnings"]}
        self.assertIn("consecutive_shot_size", rules)
        self.assertIn("consecutive_composition", rules)
        self.assertIn("consecutive_treatment", rules)
        self.assertIn("generic_phrase", rules)
        self.assertIn("transition_monotony", rules)

    def test_malformed_plans_do_not_crash(self) -> None:
        for bad in (None, {}, [], "not a dict", {"chapters": ["bad", {"shots": [123]}]}):
            rep = evaluate_plan_preflight(bad)
            self.assertEqual(rep["mode"], "shadow")
            self.assertFalse(rep["blocking"])
            self.assertEqual(rep["shot_count"], 0)

    def test_deterministic_scoring(self) -> None:
        plan = _make_rich_plan("engineering")
        r1 = evaluate_plan_preflight(plan)
        r2 = evaluate_plan_preflight(plan)
        r1.pop("elapsed_ms")
        r2.pop("elapsed_ms")
        self.assertEqual(json.dumps(r1, sort_keys=True), json.dumps(r2, sort_keys=True))

    def test_real_repository_episode_plans(self) -> None:
        ep_files = sorted((_REPO_ROOT / "episodes").glob("*.json"))
        self.assertGreaterEqual(len(ep_files), 6)
        for ep in ep_files:
            data = json.loads(ep.read_text(encoding="utf-8"))
            snap = copy.deepcopy(data)
            rep = evaluate_plan_preflight(data)
            self.assertEqual(data, snap, f"Must not mutate {ep.name}")
            self.assertEqual(rep["mode"], "shadow")
            self.assertFalse(rep["blocking"])
            self.assertGreater(rep["shot_count"], 0)
            self.assertIn(rep["slideshow_risk"]["verdict"], ("strong", "acceptable", "revise", "high_risk"))


if __name__ == "__main__":
    unittest.main()
