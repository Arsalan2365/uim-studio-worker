"""Three-tier honest QA evaluator for UniverseInMinute Studio V2.

Keeps three statuses strictly independent:
  1. technical_render_status
  2. editorial_quality_status
  3. human_publish_approval  (NEVER auto-approved by render success)

When an external vision/editorial QA model is unavailable, records status as
``unavailable`` and score as ``None`` — never fabricates a score or pass.
"""

from __future__ import annotations

from typing import Any

from . import V2_QA_REPORT_SCHEMA
from .scene_graph import validate_scene_graph


def evaluate_technical_qa(*, requested_sec: float, measured_narration_sec: float | None, rendered_video_sec: float | None, frozen_count: int | None = None, black_count: int | None = None, silence_count: int | None = None, pass_tol_sec: float = 30.0, warn_tol_sec: float = 60.0, av_drift_tol_sec: float = 1.0) -> dict[str, Any]:
    issues: list[str] = []
    if rendered_video_sec is None or measured_narration_sec is None:
        return {"status": "unavailable", "issues": ["missing_measured_media_duration"], "deviation_sec": None, "av_drift_sec": None}
    dev = round(float(rendered_video_sec) - float(requested_sec), 2)
    drift = round(float(rendered_video_sec) - float(measured_narration_sec), 2)
    status = "pass"
    if abs(drift) > av_drift_tol_sec:
        status = "fail"
        issues.append(f"av_drift_exceeded:{drift}s")
    if abs(dev) > warn_tol_sec:
        status = "fail"
        issues.append(f"duration_deviation_exceeds_60s:{dev}s")
    elif abs(dev) > pass_tol_sec and status == "pass":
        status = "warn"
        issues.append(f"duration_deviation_30_to_60s:{dev}s")
    if (frozen_count or 0) > 0:
        status = "fail"
        issues.append(f"frozen_segments:{frozen_count}")
    if (black_count or 0) > 0:
        status = "fail"
        issues.append(f"black_segments:{black_count}")
    if (silence_count or 0) > 0:
        status = "fail"
        issues.append(f"unintended_silence:{silence_count}")
    return {"status": status, "deviation_sec": dev, "av_drift_sec": drift, "frozen_count": frozen_count, "black_count": black_count, "silence_count": silence_count, "issues": issues}


def evaluate_editorial_qa(scene_graph: dict[str, Any], *, vision_model_available: bool = False, vision_score: float | None = None, vision_notes: list[str] | None = None) -> dict[str, Any]:
    sg_check = validate_scene_graph(scene_graph)
    scenes = scene_graph.get("scenes") or []
    archetypes = [s.get("visual_archetype") for s in scenes]
    unique_arch = len(set(archetypes))
    repetition_ratio = round(1.0 - (unique_arch / len(scenes)), 3) if scenes else 1.0
    sourced_scenes = sum(1 for s in scenes if (s.get("evidence_refs") or []))
    evidence_coverage = round(sourced_scenes / len(scenes), 3) if scenes else 0.0
    if not vision_model_available or vision_score is None:
        return {
            "status": "unavailable" if sg_check["ok"] else "fail",
            "visual_score": None, "vision_model_available": False,
            "scene_graph_valid": sg_check["ok"], "scene_graph_errors": sg_check["errors"],
            "scene_graph_warnings": sg_check["warnings"], "unique_archetypes": unique_arch,
            "scene_count": len(scenes), "repetition_ratio": repetition_ratio,
            "evidence_coverage": evidence_coverage, "notes": ["vision_qa_model_unavailable_score_not_fabricated"],
        }
    status = "pass" if (sg_check["ok"] and vision_score >= 7.5) else "needs_review"
    if not sg_check["ok"]:
        status = "fail"
    return {
        "status": status, "visual_score": round(float(vision_score), 1), "vision_model_available": True,
        "scene_graph_valid": sg_check["ok"], "scene_graph_errors": sg_check["errors"],
        "scene_graph_warnings": sg_check["warnings"], "unique_archetypes": unique_arch,
        "scene_count": len(scenes), "repetition_ratio": repetition_ratio,
        "evidence_coverage": evidence_coverage, "notes": list(vision_notes or []),
    }


def build_three_tier_qa_report(*, project_id: str, technical: dict[str, Any], editorial: dict[str, Any], human_publish_approval: str = "pending_human_review") -> dict[str, Any]:
    if human_publish_approval not in ("pending_human_review", "approved", "rejected"):
        raise ValueError(f"Invalid human_publish_approval: {human_publish_approval}")
    return {
        "schema": V2_QA_REPORT_SCHEMA, "project_id": project_id,
        "technical_render_status": technical["status"],
        "editorial_quality_status": editorial["status"],
        "human_publish_approval": human_publish_approval,
        "publish_ready": (technical["status"] == "pass" and editorial["status"] == "pass" and human_publish_approval == "approved"),
        "technical": technical, "editorial": editorial,
    }
