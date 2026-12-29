"""Phase 3.10 Automated Semantic Visual QA Gate.

Checks:
  - static_frame_ratio
  - repeated_motion
  - unsupported_actions
  - text_clipping_and_overlap
  - text_safe_area
  - contrast_ratio
  - visual_density
  - unjustified_asset_reuse
  - missing_evidence_labels
  - invalid_reconstruction_disclosure
  - animation_discontinuity
  - map_diagram_relationship_check

Strict honesty policy:
  - Missing measurements ALWAYS return `HOLD`, never `PASS`.
  - Thresholds are never weakened to fake green status.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..editing.kinetic_typography import (
    check_text_clipping,
    check_text_collisions,
    contrast_ratio,
)
from ..visual_intelligence.visual_action_planner import validate_visual_action


def compute_frame_motion_metrics(frames_rgb: list[Any]) -> dict[str, Any]:
    """Compute real pixel-level frame-to-frame MAD metrics for a rendered sequence."""
    if not frames_rgb or len(frames_rgb) < 2:
        return {
            "measured": False,
            "frame_count": len(frames_rgb or []),
            "static_frame_ratio": None,
            "mean_pair_mad": None,
            "max_pair_mad": None,
            "min_pair_mad": None,
        }
    mads: list[float] = []
    prev = np.asarray(frames_rgb[0], dtype=np.float32)
    for fr in frames_rgb[1:]:
        cur = np.asarray(fr, dtype=np.float32)
        mad = float(np.mean(np.abs(cur - prev)))
        mads.append(mad)
        prev = cur
    static_pairs = sum(1 for m in mads if m < 0.05)
    return {
        "measured": True,
        "frame_count": len(frames_rgb),
        "static_frame_ratio": round(static_pairs / max(1, len(mads)), 4),
        "mean_pair_mad": round(float(np.mean(mads)), 4),
        "max_pair_mad": round(float(np.max(mads)), 4),
        "min_pair_mad": round(float(np.min(mads)), 4),
    }


def evaluate_semantic_visual_qa(
    *,
    actions: list[dict[str, Any]] | None = None,
    beats: list[dict[str, Any]] | None = None,
    continuity: list[dict[str, Any]] | None = None,
    text_boxes: list[dict[str, Any]] | None = None,
    frame_metrics: dict[str, Any] | None = None,
    frame_size: tuple[int, int] = (1280, 720),
    bg_rgb: tuple[int, int, int] = (12, 15, 21),
    max_static_ratio: float = 0.20,
    max_discontinuity_mad: float = 35.0,
    min_contrast_ratio: float = 4.5,
    max_text_elements_per_shot: int = 8,
) -> dict[str, Any]:
    """Run all 12 Phase 3.10 semantic visual QA checks."""
    gates: dict[str, dict[str, Any]] = {}
    w, h = frame_size
    beat_map = {str(b.get("beat_id")): b for b in (beats or [])}

    # 1. static_frame_ratio
    if not frame_metrics or not frame_metrics.get("measured"):
        gates["static_frame_ratio"] = {"status": "HOLD", "reason": "frame_metrics_missing"}
    else:
        sr = float(frame_metrics["static_frame_ratio"])
        gates["static_frame_ratio"] = {
            "status": "PASS" if sr <= max_static_ratio else "FAIL",
            "measured": sr,
            "threshold": max_static_ratio,
        }

    # 2. animation_discontinuity
    if not frame_metrics or not frame_metrics.get("measured"):
        gates["animation_discontinuity"] = {"status": "HOLD", "reason": "frame_metrics_missing"}
    else:
        max_m = float(frame_metrics["max_pair_mad"])
        gates["animation_discontinuity"] = {
            "status": "PASS" if max_m <= max_discontinuity_mad else "FAIL",
            "measured_max_mad": max_m,
            "threshold": max_discontinuity_mad,
        }

    # 3. repeated_motion
    if not continuity:
        gates["repeated_motion"] = {"status": "HOLD", "reason": "continuity_plan_missing"}
    else:
        reps = 0
        for i in range(1, len(continuity)):
            if continuity[i].get("motion_type") == continuity[i - 1].get("motion_type"):
                reps += 1
        gates["repeated_motion"] = {
            "status": "PASS" if reps == 0 else "FAIL",
            "consecutive_repeats": reps,
        }

    # 4. unjustified_asset_reuse
    if not continuity:
        gates["unjustified_asset_reuse"] = {"status": "HOLD", "reason": "continuity_plan_missing"}
    else:
        bad_reuse = [c.get("beat_id") for c in continuity if c.get("asset_reuse_warning")]
        gates["unjustified_asset_reuse"] = {
            "status": "PASS" if not bad_reuse else "FAIL",
            "flagged_beats": bad_reuse,
        }

    # 5. unsupported_actions
    if not actions:
        gates["unsupported_actions"] = {"status": "HOLD", "reason": "actions_missing"}
    else:
        unsupported: list[dict[str, Any]] = []
        for act in actions:
            bid = str(act.get("beat_id") or "")
            beat = beat_map.get(bid)
            if beat is None:
                # Validate directly from action params if beat dict not supplied
                synth = {"quantity": act.get("params", {}).get("quantity"), "metadata": act.get("params", {})}
                ok, reason = validate_visual_action(str(act.get("action_type")), synth)
            else:
                ok, reason = validate_visual_action(str(act.get("action_type")), beat)
            if not ok:
                unsupported.append({"beat_id": bid, "action": act.get("action_type"), "reason": reason})
        gates["unsupported_actions"] = {
            "status": "PASS" if not unsupported else "FAIL",
            "unsupported": unsupported,
        }

    # 6. missing_evidence_labels
    if not actions:
        gates["missing_evidence_labels"] = {"status": "HOLD", "reason": "actions_missing"}
    else:
        missing_lbl = [a.get("beat_id") for a in actions if not str(a.get("reconstruction_disclosure") or "").strip()]
        gates["missing_evidence_labels"] = {
            "status": "PASS" if not missing_lbl else "FAIL",
            "missing_beats": missing_lbl,
        }

    # 7. invalid_reconstruction_disclosure
    if not actions:
        gates["invalid_reconstruction_disclosure"] = {"status": "HOLD", "reason": "actions_missing"}
    else:
        bad_disc = []
        for a in actions:
            if a.get("is_reconstruction"):
                disc = str(a.get("reconstruction_disclosure") or "").lower()
                if "reconstruction" not in disc:
                    bad_disc.append(a.get("beat_id"))
        gates["invalid_reconstruction_disclosure"] = {
            "status": "PASS" if not bad_disc else "FAIL",
            "invalid_beats": bad_disc,
        }

    # 8. map_diagram_relationship_check
    if not actions:
        gates["map_diagram_relationship_check"] = {"status": "HOLD", "reason": "actions_missing"}
    else:
        rel_issues = []
        for a in actions:
            at = a.get("action_type")
            p = a.get("params") or {}
            if at == "map_route_animation":
                for wp in (p.get("waypoints") or []):
                    lat, lon = float(wp.get("lat", 999)), float(wp.get("lon", 999))
                    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                        rel_issues.append({"beat_id": a.get("beat_id"), "issue": "out_of_range_lat_lon"})
            elif at == "diagram_progressive_assembly":
                node_ids = {str(n.get("id")) for n in (p.get("nodes") or [])}
                for ed in (p.get("edges") or []):
                    if str(ed.get("from")) not in node_ids or str(ed.get("to")) not in node_ids:
                        rel_issues.append({"beat_id": a.get("beat_id"), "issue": "dangling_diagram_edge"})
        gates["map_diagram_relationship_check"] = {
            "status": "PASS" if not rel_issues else "FAIL",
            "issues": rel_issues,
        }

    # 9-12. text clipping, safe area, overlap, contrast, density
    if text_boxes is None:
        gates["text_clipping_and_overlap"] = {"status": "HOLD", "reason": "text_boxes_missing"}
        gates["text_safe_area"] = {"status": "HOLD", "reason": "text_boxes_missing"}
        gates["contrast_ratio"] = {"status": "HOLD", "reason": "text_boxes_missing"}
        gates["visual_density"] = {"status": "HOLD", "reason": "text_boxes_missing"}
    else:
        clip_issues = check_text_clipping(text_boxes, w, h)
        hard_clips = [c for c in clip_issues if c["issue"] == "clipped_outside_frame"]
        safe_issues = [c for c in clip_issues if c["issue"] == "outside_safe_area"]
        overlaps = check_text_collisions(text_boxes)
        gates["text_clipping_and_overlap"] = {
            "status": "PASS" if (not hard_clips and not overlaps) else "FAIL",
            "clips": hard_clips,
            "overlaps": overlaps,
        }
        gates["text_safe_area"] = {
            "status": "PASS" if not safe_issues else "FAIL",
            "violations": safe_issues,
        }
        low_contrast = []
        for tb in text_boxes:
            fg = tb.get("fg")
            if isinstance(fg, (tuple, list)) and len(fg) == 3:
                cr = contrast_ratio(tuple(fg), bg_rgb)
                if cr < min_contrast_ratio:
                    low_contrast.append({"text": tb.get("text", ""), "ratio": cr})
        gates["contrast_ratio"] = {
            "status": "PASS" if not low_contrast else "FAIL",
            "low_contrast": low_contrast,
            "min_required": min_contrast_ratio,
        }
        gates["visual_density"] = {
            "status": "PASS" if len(text_boxes) <= max_text_elements_per_shot else "FAIL",
            "element_count": len(text_boxes),
            "max_allowed": max_text_elements_per_shot,
        }

    statuses = [g["status"] for g in gates.values()]
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "HOLD" in statuses:
        overall = "HOLD"
    else:
        overall = "PASS"

    return {
        "schema": "phase310_semantic_visual_qa_v1",
        "overall_status": overall,
        "summary": {
            "pass": statuses.count("PASS"),
            "hold": statuses.count("HOLD"),
            "fail": statuses.count("FAIL"),
            "total": len(statuses),
        },
        "gates": gates,
    }
