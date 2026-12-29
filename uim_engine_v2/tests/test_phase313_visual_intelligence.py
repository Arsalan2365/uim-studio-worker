"""Phase 3.13 unit and regression tests for shadow-mode visual intelligence gates."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

from uim_engine_v2.visual_intelligence.preflight_gates import evaluate_plan_preflight
from uim_engine_v2.visual_intelligence.shot_variation_linter import lint_shot_variation
from uim_engine_v2.visual_intelligence.slideshow_risk import (
    assess_plan_completeness,
    score_slideshow_risk,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_rich_plan(genre: str = "engineering") -> dict:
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


def _clone_rich_shots(count: int = 6) -> list[dict]:
    base = _make_rich_plan("science")["chapters"][0]["shots"]
    treatments = [
        "hero_establishing",
        "detail_closeup_crop",
        "map_route_overlay",
        "animated_diagram",
        "document_examination",
        "split_screen_compare",
    ]
    sizes = ["wide", "closeup", "medium_wide", "medium", "macro", "establishing"]
    motions = ["slow_push", "pan_right", "tilt_up", "orbit", "drift_left", "crane_down"]
    comps = ["rule_of_thirds", "centered_macro", "leading_lines", "split_comparison", "flat_lay", "diagonal"]
    trans = ["fade_in", "cut", "dissolve", "match_cut", "wipe", "cut"]
    out = []
    for i in range(count):
        s = copy.deepcopy(base[i % len(base)])
        s["shot_id"] = f"f{i + 1:02d}"
        s["treatment"] = treatments[i % len(treatments)]
        s["shot_size"] = sizes[i % len(sizes)]
        s["motion_profile"] = motions[i % len(motions)]
        s["composition"] = comps[i % len(comps)]
        s["transition"] = trans[i % len(trans)]
        s.pop("intentional_static", None)
        s.pop("static_reason", None)
        out.append(s)
    return out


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

    def test_scoring_sensitivity_eight_controlled_fixtures(self) -> None:
        # 1. Excellent visual variety
        excellent = {"category": "science", "chapters": [{"chapter_id": "c01", "shots": _clone_rich_shots(6)}]}
        r_exc = score_slideshow_risk(excellent)
        self.assertEqual(r_exc["average_score"], 0.0)

        # 2. Moderate repetition (one repeated consecutive pair, 3/6 same treatment)
        mod_shots = _clone_rich_shots(6)
        mod_shots[1]["treatment"] = mod_shots[0]["treatment"]
        mod_shots[4]["treatment"] = mod_shots[0]["treatment"]
        r_mod = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": mod_shots}]})
        self.assertGreater(r_mod["dimensions"]["repetitive_visual_treatments"]["score"], 0.0)
        self.assertGreater(r_mod["average_score"], r_exc["average_score"])

        # 3. Heavy repetitive treatments (all 6 identical non-motif)
        heavy_shots = _clone_rich_shots(6)
        for s in heavy_shots:
            s["treatment"] = "subject_spotlight"
        r_heavy = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": heavy_shots}]})
        self.assertGreater(
            r_heavy["dimensions"]["repetitive_visual_treatments"]["score"],
            r_mod["dimensions"]["repetitive_visual_treatments"]["score"],
        )

        # 4. Decorative filler shots
        deco_shots = _clone_rich_shots(6)
        for s in deco_shots:
            s["description"] = "Abstract background geometric filler with ambient gradient."
            s.pop("primary_asset", None)
            s.pop("evidence_refs", None)
        r_deco = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": deco_shots}]})
        self.assertEqual(r_deco["dimensions"]["decorative_visuals"]["score"], 5.0)
        self.assertGreater(r_deco["average_score"], r_exc["average_score"])

        # 5. Missing narrative intent
        intent_shots = _clone_rich_shots(6)
        for s in intent_shots:
            s.pop("narrative_purpose", None)
            s.pop("eyebrow", None)
            s.pop("title", None)
            s["description"] = "Short shot."
        r_intent = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": intent_shots}]})
        self.assertEqual(r_intent["dimensions"]["weak_shot_intent"]["score"], 5.0)

        # 6. Excessive text cards
        text_shots = _clone_rich_shots(6)
        for i, s in enumerate(text_shots):
            s["treatment"] = "text_card" if i < 5 else "hero_establishing"
        r_text = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": text_shots}]})
        self.assertGreater(r_text["dimensions"]["excessive_typography_dependence"]["score"], 3.0)

        # 7. Unsupported cinematic claims
        claim_shots = _clone_rich_shots(6)
        for s in claim_shots:
            s["description"] = "Photorealistic ray-traced 3D flythrough across volumetric nebula clouds."
            s["render_backend"] = "canvas_2d"
        r_claim = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": claim_shots}]})
        self.assertEqual(r_claim["dimensions"]["unsupported_cinematic_claims"]["score"], 5.0)

        # 8. Missing meaningful motion (explicit static without justification)
        motion_shots = _clone_rich_shots(6)
        for s in motion_shots:
            s["treatment"] = "hero_establishing"
            s["motion_profile"] = "static"
            s["description"] = "Plain bronze plate facing camera straight ahead."
        r_motion = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": motion_shots}]})
        self.assertGreater(r_motion["dimensions"]["insufficient_meaningful_motion"]["score"], 4.0)
        self.assertIn("explicit_static=6", r_motion["dimensions"]["insufficient_meaningful_motion"]["explanation"])

    def test_inherited_chapter_narration_deduplicates_generic_phrase_warnings(self) -> None:
        plan = {
            "category": "space",
            "chapters": [
                {
                    "chapter_id": "c01",
                    "title": "Test",
                    "renderer": "space_plate",
                    "target_duration_sec": 60,
                    "asset_file": "assets/a.jpg",
                    "editorial_treatments": [
                        "subject_spotlight",
                        "detail_closeup_crop",
                        "document_examination",
                        "split_screen_compare",
                        "annotated_evidence",
                    ],
                    "narration": "A single breathtaking discovery reshaped our understanding.",
                }
            ],
        }
        res = lint_shot_variation(plan)
        gp_warnings = [w for w in res["warnings"] if w["rule"] == "generic_phrase"]
        self.assertEqual(len(gp_warnings), 1, "One chapter phrase must emit exactly 1 warning, not 5")
        self.assertEqual(gp_warnings[0]["scope"], "chapter_narration")
        self.assertEqual(len(gp_warnings[0]["shot_ids"]), 5)
        self.assertEqual(len(res["generic_phrase_hits"]), 1)

    def test_genuine_repeated_phrases_in_distinct_shots_preserved(self) -> None:
        shots = _clone_rich_shots(4)
        shots[0]["description"] = "A breathtaking launch tower silhouetted against dusk sky."
        shots[2]["description"] = "A breathtaking view of the solar array unfolding."
        plan = {"category": "space", "chapters": [{"chapter_id": "c01", "shots": shots}]}
        res = lint_shot_variation(plan)
        gp_warnings = [w for w in res["warnings"] if w["rule"] == "generic_phrase"]
        self.assertEqual(len(gp_warnings), 2)
        self.assertEqual({w["shot_ids"][0] for w in gp_warnings}, {"f01", "f03"})

    def test_plan_completeness_distinguishes_granularity(self) -> None:
        shot_level = assess_plan_completeness(_make_rich_plan("engineering"))
        self.assertEqual(shot_level["granularity"], "shot_level")
        self.assertEqual(shot_level["explicit_shot_count"], 4)

        ch_only = assess_plan_completeness({
            "target_duration_sec": 90,
            "chapters": [
                {"chapter_id": "c01", "target_duration_sec": 45, "narration": "One."},
                {"chapter_id": "c02", "target_duration_sec": 45, "narration": "Two."},
            ],
        })
        self.assertEqual(ch_only["granularity"], "chapter_only")
        self.assertEqual(ch_only["chapter_fallback_count"], 2)
        self.assertEqual(ch_only["avg_sec_per_unit"], 45.0)
        self.assertEqual(ch_only["motion_metadata_missing_count"], 2)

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

    def test_severity_guard_prevents_mean_masking(self) -> None:
        # Clean plan stays 'strong' without guard firing
        clean = {"category": "science", "chapters": [{"chapter_id": "c01", "shots": _clone_rich_shots(6)}]}
        rc = score_slideshow_risk(clean)
        self.assertEqual(rc["verdict"], "strong")
        self.assertFalse(rc["severity_guard_triggered"])

        # All 6 decorative filler shots: avg is only 0.83, but max dim is 5.0 -> must NOT be 'strong'
        deco_shots = _clone_rich_shots(6)
        for s in deco_shots:
            s["description"] = "Abstract background geometric filler with ambient gradient."
            s.pop("primary_asset", None)
            s.pop("evidence_refs", None)
        rd = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": deco_shots}]})
        self.assertEqual(rd["average_score"], 0.83)
        self.assertEqual(rd["raw_average_verdict"], "strong")
        self.assertTrue(rd["severity_guard_triggered"])
        self.assertEqual(rd["max_dimension_name"], "decorative_visuals")
        self.assertEqual(rd["max_dimension_score"], 5.0)
        self.assertEqual(rd["verdict"], "high_risk")
        self.assertEqual(len(rd["dimensions"]), 6)

        # Moderate single-dimension risk (4/6 text cards in space -> dim5 ~2.78) floors at 'acceptable'
        mod_text = _clone_rich_shots(6)
        for i in (0, 2, 4, 5):
            mod_text[i]["treatment"] = "text_card"
        rm = score_slideshow_risk({"category": "space", "chapters": [{"chapter_id": "c01", "shots": mod_text}]})
        self.assertGreaterEqual(rm["max_dimension_score"], 2.5)
        self.assertIn(rm["verdict"], ("acceptable", "revise", "high_risk"))

    def test_motion_three_state_distinction_and_uncertainty(self) -> None:
        # 1. Missing motion metadata -> uncertainty warning, NO automatic penalty, NOT 'strong' or 'high_risk'
        missing_shots = _clone_rich_shots(4)
        for s in missing_shots:
            s.pop("motion_profile", None)
            s.pop("motion", None)
            s.pop("camera", None)
        rm = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": missing_shots}]})
        self.assertEqual(rm["dimensions"]["insufficient_meaningful_motion"]["score"], 0.0)
        self.assertEqual(rm["dimensions"]["insufficient_meaningful_motion"]["status"], "uncertain")
        self.assertTrue(rm["has_uncertainty"])
        self.assertGreater(len(rm["uncertainty_warnings"]), 0)
        self.assertEqual(rm["motion_state_counts"]["missing"], 4)
        self.assertEqual(rm["motion_state_counts"]["explicit_static"], 0)
        self.assertEqual(rm["motion_state_counts"]["meaningful_motion"], 0)
        self.assertEqual(rm["motion_evidence_coverage"], 0.0)
        self.assertEqual(rm["verdict"], "uncertain")

        # 2. Explicit static (unexempted) -> full penalty + high_risk
        static_shots = _clone_rich_shots(4)
        for s in static_shots:
            s["treatment"] = "hero_establishing"
            s["motion_profile"] = "static"
            s["description"] = "Plain bronze plate facing camera straight ahead."
        rs = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": static_shots}]})
        self.assertGreater(rs["dimensions"]["insufficient_meaningful_motion"]["score"], 4.0)
        self.assertEqual(rs["dimensions"]["insufficient_meaningful_motion"]["status"], "evaluated")
        self.assertFalse(rs["has_uncertainty"])
        self.assertEqual(rs["motion_state_counts"]["explicit_static"], 4)
        self.assertEqual(rs["verdict"], "high_risk")

        # 3. Explicit static with intentional_static=True -> exempted, strong
        hold_shots = _clone_rich_shots(4)
        for s in hold_shots:
            s["motion_profile"] = "static"
            s["intentional_static"] = True
            s["static_reason"] = "Viewer reads archival inscription."
        rh = score_slideshow_risk({"category": "history", "chapters": [{"chapter_id": "c01", "shots": hold_shots}]})
        self.assertEqual(rh["dimensions"]["insufficient_meaningful_motion"]["score"], 0.0)
        self.assertEqual(rh["motion_state_counts"]["intentional_static"], 4)
        self.assertEqual(rh["motion_state_counts"]["explicit_static"], 0)
        self.assertFalse(rh["has_uncertainty"])
        self.assertEqual(rh["verdict"], "strong")

        # 4. Meaningful motion -> evaluated, 0 penalty, no uncertainty, strong
        dyn_shots = _clone_rich_shots(4)
        rd = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": dyn_shots}]})
        self.assertEqual(rd["dimensions"]["insufficient_meaningful_motion"]["score"], 0.0)
        self.assertEqual(rd["dimensions"]["insufficient_meaningful_motion"]["status"], "evaluated")
        self.assertFalse(rd["has_uncertainty"])
        self.assertEqual(rd["motion_state_counts"]["meaningful_motion"], 4)
        self.assertEqual(rd["motion_evidence_coverage"], 1.0)
        self.assertEqual(rd["verdict"], "strong")

        # 5. Mixed states -> counts all 3 accurately and evaluates only known shots
        mix = _clone_rich_shots(4)
        mix[0].pop("motion_profile", None)  # missing
        mix[1]["motion_profile"] = "static"  # explicit_static (unexempted)
        mix[1]["treatment"] = "hero_establishing"
        mix[1]["description"] = "Plain wall facing camera straight ahead."
        # mix[2] & mix[3] stay meaningful_motion
        rx = score_slideshow_risk({"category": "science", "chapters": [{"chapter_id": "c01", "shots": mix}]})
        self.assertEqual(rx["motion_state_counts"]["missing"], 1)
        self.assertEqual(rx["motion_state_counts"]["explicit_static"], 1)
        self.assertEqual(rx["motion_state_counts"]["meaningful_motion"], 2)
        self.assertEqual(rx["dimensions"]["insufficient_meaningful_motion"]["status"], "partial_evidence")
        self.assertEqual(rx["motion_evidence_coverage"], 0.75)
        self.assertTrue(rx["has_uncertainty"])

    def test_malformed_plans_do_not_crash(self) -> None:
        for bad in (None, {}, [], "not a dict", {"chapters": ["bad", {"shots": [123]}]}):
            rep = evaluate_plan_preflight(bad)
            self.assertEqual(rep["mode"], "shadow")
            self.assertFalse(rep["blocking"])
            self.assertEqual(rep["shot_count"], 0)
            self.assertEqual(rep["plan_completeness"]["granularity"], "empty")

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
            self.assertIn(rep["slideshow_risk"]["verdict"], ("strong", "acceptable", "revise", "high_risk", "uncertain"))
            self.assertIn(
                rep["plan_completeness"]["granularity"],
                ("shot_level", "chapter_with_treatments", "chapter_only", "scene_list", "mixed"),
            )


if __name__ == "__main__":
    unittest.main()
