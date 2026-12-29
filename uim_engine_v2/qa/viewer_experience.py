"""Phase 3.9 Viewer Experience Engine (10-Question Editorial & Perceptual QA).

Evaluates every documentary plan and rendered chapter/master against 10 explicit
viewer-experience questions. Never fakes PASS when multimodal review or runtime
evidence is unavailable — marks unverified checks honestly as `HOLD`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ViewerQuestionResult:
    id: str
    question: str
    status: str  # PASS | HOLD | FAIL
    evidence: str
    score: float | None = None  # 0.0..1.0 when objectively measured


def _gate(qid: str, question: str, status: str, evidence: str, score: float | None = None) -> ViewerQuestionResult:
    if status not in ("PASS", "HOLD", "FAIL"):
        status = "HOLD"
    return ViewerQuestionResult(id=qid, question=question, status=status, evidence=evidence, score=score)


def evaluate_viewer_experience(
    *,
    plan_shots: list[dict[str, Any]],
    asset_isolation_report: dict[str, Any] | None = None,
    freeze_report: dict[str, Any] | None = None,
    truncation_findings: list[str] | None = None,
    evidence_count: int = 0,
    multimodal_review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run all 10 viewer-experience checks honestly without silent PASS substitution."""
    results: list[ViewerQuestionResult] = []
    n_shots = len(plan_shots)

    # 1. Narration-to-visual alignment (requires multimodal review for full PASS)
    if multimodal_review and multimodal_review.get("ok"):
        mm_score = multimodal_review.get("alignment_score")
        st = "PASS" if (mm_score is not None and mm_score >= 0.75) else "HOLD"
        results.append(_gate(
            "vx_01_narration_alignment",
            "Do the visuals match what the narrator is saying in each scene?",
            st,
            f"multimodal_model={multimodal_review.get('model_id')} score={mm_score}",
            mm_score,
        ))
    else:
        reason = (multimodal_review or {}).get("reason", "multimodal_review_unavailable_or_503")
        results.append(_gate(
            "vx_01_narration_alignment",
            "Do the visuals match what the narrator is saying in each scene?",
            "HOLD",
            f"honest_hold:{reason}; scene_isolation_checked_separately",
            None,
        ))

    # 2. Evidence consistency
    if evidence_count > 0:
        linked = sum(1 for s in plan_shots if s.get("evidence_refs"))
        ratio = linked / max(1, n_shots)
        st = "PASS" if ratio >= 0.5 else "HOLD"
        results.append(_gate(
            "vx_02_evidence_consistency",
            "Are visual claims and annotations traceable to verified evidence records?",
            st,
            f"evidence_records={evidence_count}, shots_with_refs={linked}/{n_shots} ({ratio:.0%})",
            round(ratio, 3),
        ))
    else:
        results.append(_gate(
            "vx_02_evidence_consistency",
            "Are visual claims and annotations traceable to verified evidence records?",
            "HOLD",
            "no_evidence_records_supplied",
            None,
        ))

    # 3. Readability & zero mid-word truncation
    if truncation_findings is not None:
        st = "PASS" if len(truncation_findings) == 0 else "FAIL"
        results.append(_gate(
            "vx_03_readability_no_truncation",
            "Is on-screen typography readable, well-margined, and free of mid-word truncation?",
            st,
            f"truncation_violations={len(truncation_findings)}" + (f" sample={truncation_findings[:3]}" if truncation_findings else ""),
            1.0 if not truncation_findings else 0.0,
        ))
    else:
        results.append(_gate(
            "vx_03_readability_no_truncation",
            "Is on-screen typography readable, well-margined, and free of mid-word truncation?",
            "HOLD",
            "truncation_audit_not_run",
            None,
        ))

    # 4. Visual hierarchy (distinct treatments + no generic single-layout dump)
    treatments = [str(s.get("treatment", "")) for s in plan_shots if s.get("treatment")]
    uniq_t = len(set(treatments))
    if n_shots > 0 and uniq_t >= min(4, n_shots):
        results.append(_gate(
            "vx_04_visual_hierarchy",
            "Is there clear visual hierarchy across hero, evidence, timeline, and diagram shots?",
            "PASS",
            f"distinct_treatments={uniq_t} across {n_shots} shots",
            round(min(1.0, uniq_t / 6.0), 3),
        ))
    else:
        results.append(_gate(
            "vx_04_visual_hierarchy",
            "Is there clear visual hierarchy across hero, evidence, timeline, and diagram shots?",
            "HOLD" if n_shots == 0 else "FAIL",
            f"distinct_treatments={uniq_t} across {n_shots} shots",
            round(uniq_t / max(1, min(6, max(1, n_shots))), 3),
        ))

    # 5. Visual diversity (adjacent treatment changes)
    adj_same = sum(1 for i in range(1, len(treatments)) if treatments[i] == treatments[i - 1])
    if len(treatments) <= 1:
        results.append(_gate(
            "vx_05_visual_diversity",
            "Does the edit maintain visual diversity across shots?",
            "HOLD",
            "insufficient_shots_for_diversity_check",
            None,
        ))
    else:
        change_rate = 1.0 - (adj_same / (len(treatments) - 1))
        st = "PASS" if change_rate >= 0.70 else "HOLD"
        results.append(_gate(
            "vx_05_visual_diversity",
            "Does the edit maintain visual diversity across shots?",
            st,
            f"adjacent_treatment_change_rate={change_rate:.0%} (same_pairs={adj_same})",
            round(change_rate, 3),
        ))

    # 6. Repetition & chapter asset isolation
    if asset_isolation_report is not None:
        isolated = bool(asset_isolation_report.get("isolated", False))
        vcount = int(asset_isolation_report.get("violation_count", 0))
        results.append(_gate(
            "vx_06_no_unwanted_repetition_or_leakage",
            "Are chapters free of unrelated asset leakage and excessive repetition?",
            "PASS" if (isolated and vcount == 0) else "FAIL",
            f"isolated={isolated}, violation_count={vcount}",
            1.0 if (isolated and vcount == 0) else 0.0,
        ))
    else:
        results.append(_gate(
            "vx_06_no_unwanted_repetition_or_leakage",
            "Are chapters free of unrelated asset leakage and excessive repetition?",
            "HOLD",
            "asset_isolation_report_missing",
            None,
        ))

    # 7. Pacing (shot duration band)
    durations = [float(s.get("duration_sec", 0.0)) for s in plan_shots if float(s.get("duration_sec", 0.0)) > 0]
    if durations:
        avg_d = sum(durations) / len(durations)
        max_d = max(durations)
        st = "PASS" if (3.0 <= avg_d <= 14.0 and max_d <= 22.0) else "HOLD"
        results.append(_gate(
            "vx_07_pacing",
            "Does shot pacing match documentary rhythm without sluggish holds or frantic cuts?",
            st,
            f"avg_shot_sec={avg_d:.2f}, max_shot_sec={max_d:.2f}",
            round(1.0 if st == "PASS" else 0.5, 3),
        ))
    else:
        results.append(_gate(
            "vx_07_pacing",
            "Does shot pacing match documentary rhythm without sluggish holds or frantic cuts?",
            "HOLD",
            "no_shot_durations_present",
            None,
        ))

    # 8. Visual continuity (true freeze check)
    if freeze_report is not None:
        true_freezes = int(freeze_report.get("true_freeze_segments", 0))
        st = "PASS" if true_freezes == 0 else "FAIL"
        results.append(_gate(
            "vx_08_motion_continuity",
            "Are shots continuously alive with smooth motion and zero accidental freezes?",
            st,
            f"true_freeze_segments={true_freezes}, mean_mad={freeze_report.get('mean_mad')}",
            1.0 if true_freezes == 0 else 0.0,
        ))
    else:
        results.append(_gate(
            "vx_08_motion_continuity",
            "Are shots continuously alive with smooth motion and zero accidental freezes?",
            "HOLD",
            "freeze_report_missing",
            None,
        ))

    # 9. Cognitive overload (check concise on-screen labels)
    long_labels = [
        str(s.get("title", "")) for s in plan_shots
        if len(str(s.get("title", "")).split()) > 14
    ]
    st = "PASS" if len(long_labels) == 0 else "HOLD"
    results.append(_gate(
        "vx_09_cognitive_load",
        "Are on-screen titles and callouts concise enough to read without cognitive overload?",
        st,
        f"overlong_titles={len(long_labels)}/{n_shots}",
        1.0 if len(long_labels) == 0 else 0.6,
    ))

    # 10. Narrative progression across chapters
    chapters = [str(s.get("chapter_id", "")) for s in plan_shots if s.get("chapter_id")]
    uniq_ch = sorted(set(chapters))
    if len(uniq_ch) >= 2:
        results.append(_gate(
            "vx_10_narrative_progression",
            "Does the episode progress cleanly across distinct narrative chapters/acts?",
            "PASS",
            f"distinct_chapters={len(uniq_ch)} ({', '.join(uniq_ch[:6])})",
            1.0,
        ))
    else:
        results.append(_gate(
            "vx_10_narrative_progression",
            "Does the episode progress cleanly across distinct narrative chapters/acts?",
            "HOLD",
            f"distinct_chapters={len(uniq_ch)}",
            None,
        ))

    counts = {
        "PASS": sum(1 for r in results if r.status == "PASS"),
        "HOLD": sum(1 for r in results if r.status == "HOLD"),
        "FAIL": sum(1 for r in results if r.status == "FAIL"),
    }
    return {
        "total_questions": len(results),
        "counts": counts,
        "overall_status": "FAIL" if counts["FAIL"] > 0 else ("HOLD" if counts["HOLD"] > 0 else "PASS"),
        "questions": [asdict(r) for r in results],
    }
