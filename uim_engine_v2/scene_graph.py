"""Narration-first V2 Scene Graph, universal duration/niche planner, and anti-template validator."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from . import V2_SCENE_GRAPH_SCHEMA

SUPPORTED_NICHES: tuple[str, ...] = (
    "universe", "history", "mystery", "ocean", "ancient", "inventions", "facts",
)
VISUAL_DNA_STYLES: tuple[str, ...] = (
    "cinematic_environment", "bespoke_motion_graphics", "editorial_documentary",
)
VISUAL_ARCHETYPES: tuple[str, ...] = (
    "historical_environment_reconstruction", "archival_hero_image", "geographic_theater",
    "mechanical_cutaway", "data_visualization", "tactical_flow", "evidence_comparison",
    "animated_timeline", "cinematic_montage", "kinetic_thesis", "scientific_simulation",
)
FORBIDDEN_MOTIFS: tuple[str, ...] = (
    "cream_paper_card", "coffee_cup_intro", "repeated_globe",
    "generic_red_route_map", "static_slideshow", "fake_archival_as_real",
)
INITIAL_CHARON_WPM_PRIOR = 156.0
DURATION_BANDS: tuple[dict[str, Any], ...] = (
    {"id": "short", "min_sec": 30, "max_sec": 60, "target_shot_sec": (2.5, 5.0), "suggested_acts": 1},
    {"id": "short_doc", "min_sec": 300, "max_sec": 600, "target_shot_sec": (6.0, 18.0), "suggested_acts": 4},
    {"id": "mid_doc", "min_sec": 601, "max_sec": 1200, "target_shot_sec": (7.0, 22.0), "suggested_acts": 5},
    {"id": "long_doc", "min_sec": 1201, "max_sec": 2400, "target_shot_sec": (8.0, 26.0), "suggested_acts": 7},
    {"id": "extended_doc", "min_sec": 2401, "max_sec": 3600, "target_shot_sec": (8.0, 30.0), "suggested_acts": 10},
)
REQUIRED_SCENE_KEYS: tuple[str, ...] = (
    "scene_id", "narrative_position", "narration_segment", "start_sec", "end_sec",
    "narrative_purpose", "visual_concept", "visual_archetype", "visual_dna",
    "asset_requirements", "camera", "transition", "evidence_refs", "continuity",
    "estimated_duration_sec", "qa_requirements",
)


def classify_duration_band(target_sec: float) -> dict[str, Any]:
    t = max(30.0, min(3600.0, float(target_sec)))
    for band in DURATION_BANDS:
        if band["min_sec"] <= t <= band["max_sec"]:
            return dict(band)
    return {"id": "mini_doc", "min_sec": 61, "max_sec": 299, "target_shot_sec": (4.0, 12.0), "suggested_acts": 2}


def compute_narration_budget(target_sec: float, *, wpm_estimate: float = INITIAL_CHARON_WPM_PRIOR, wpm_source: str = "run18_measured_wav_prior_estimate") -> dict[str, Any]:
    if target_sec <= 0 or wpm_estimate <= 0:
        raise ValueError("target_sec and wpm_estimate must be positive")
    band = classify_duration_band(target_sec)
    target_words = int(round((float(target_sec) / 60.0) * float(wpm_estimate)))
    acts = int(band["suggested_acts"])
    return {
        "target_sec": round(float(target_sec), 2), "band": band["id"],
        "wpm_estimate": round(float(wpm_estimate), 1), "wpm_source": wpm_source,
        "target_words": target_words, "suggested_acts": acts,
        "words_per_act_approx": int(math.ceil(target_words / max(1, acts))),
        "note": "Initial estimate only; actual measured Charon WAV duration is the primary source of truth.",
    }


def make_scene(*, scene_id: str, narrative_position: int, narration_segment: str, start_sec: float, end_sec: float, narrative_purpose: str, visual_concept: str, visual_archetype: str, visual_dna: str, asset_requirements: list[dict[str, Any]], camera: dict[str, Any], transition: dict[str, Any], evidence_refs: list[dict[str, str]], continuity: dict[str, Any], qa_requirements: list[str], motifs_used: list[str] | None = None, allow_same_archetype_continuation: bool = False) -> dict[str, Any]:
    dur = round(float(end_sec) - float(start_sec), 2)
    return {
        "scene_id": scene_id, "narrative_position": int(narrative_position),
        "narration_segment": narration_segment.strip(), "word_count": len(narration_segment.split()),
        "start_sec": round(float(start_sec), 2), "end_sec": round(float(end_sec), 2),
        "estimated_duration_sec": dur, "narrative_purpose": narrative_purpose,
        "visual_concept": visual_concept, "visual_archetype": visual_archetype, "visual_dna": visual_dna,
        "asset_requirements": asset_requirements, "camera": camera, "transition": transition,
        "evidence_refs": evidence_refs, "continuity": continuity, "qa_requirements": qa_requirements,
        "motifs_used": list(motifs_used or []), "allow_same_archetype_continuation": bool(allow_same_archetype_continuation),
    }


def build_scene_graph(*, project_id: str, topic: str, niche: str, target_sec: float, aspect_ratio: str, scenes: list[dict[str, Any]], wpm_estimate: float = INITIAL_CHARON_WPM_PRIOR, wpm_source: str = "run18_measured_wav_prior_estimate") -> dict[str, Any]:
    niche_norm = niche.strip().lower()
    if niche_norm not in SUPPORTED_NICHES:
        raise ValueError(f"Unsupported niche: {niche!r}. Expected one of {SUPPORTED_NICHES}")
    budget = compute_narration_budget(target_sec, wpm_estimate=wpm_estimate, wpm_source=wpm_source)
    total_words = sum(int(s.get("word_count", 0)) for s in scenes)
    total_est_sec = round(sum(float(s.get("estimated_duration_sec", 0.0)) for s in scenes), 2)
    dna_counts: dict[str, int] = {k: 0 for k in VISUAL_DNA_STYLES}
    archetype_counts: dict[str, int] = {}
    for s in scenes:
        d = s.get("visual_dna", "")
        if d in dna_counts:
            dna_counts[d] += 1
        a = s.get("visual_archetype", "")
        archetype_counts[a] = archetype_counts.get(a, 0) + 1
    return {
        "schema": V2_SCENE_GRAPH_SCHEMA, "project_id": project_id, "topic": topic, "niche": niche_norm,
        "aspect_ratio": aspect_ratio, "resolution": "1920x1080" if aspect_ratio == "16:9" else "1080x1920",
        "fps": 30, "duration_budget": budget,
        "summary": {
            "scene_count": len(scenes), "total_words": total_words, "total_estimated_sec": total_est_sec,
            "unique_archetypes": len(archetype_counts), "visual_dna_distribution": dna_counts, "archetype_counts": archetype_counts,
        },
        "status": {"technical_render_status": "pending", "editorial_quality_status": "pending", "human_publish_approval": "pending_human_review"},
        "scenes": scenes,
    }


def validate_scene_graph(graph: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if graph.get("schema") != V2_SCENE_GRAPH_SCHEMA:
        errors.append(f"invalid_schema:{graph.get('schema')}")
    if graph.get("niche") not in SUPPORTED_NICHES:
        errors.append(f"unsupported_niche:{graph.get('niche')}")
    status = graph.get("status") or {}
    if status.get("technical_render_status") == "pass" and status.get("human_publish_approval") == "approved":
        if status.get("editorial_quality_status") in ("pending", "unavailable", "fail"):
            errors.append("invalid_status_promotion:publish_approved_without_editorial_pass")
    scenes = graph.get("scenes") or []
    if not isinstance(scenes, list) or not scenes:
        errors.append("empty_scenes")
        return {"ok": False, "errors": errors, "warnings": warnings}
    seen_ids: set[str] = set()
    prev_end: float | None = None
    prev_arch: str | None = None
    prev_cam_move: str | None = None
    dna_used: set[str] = set()
    for idx, s in enumerate(scenes):
        sid = s.get("scene_id", f"idx_{idx}")
        for key in REQUIRED_SCENE_KEYS:
            if key not in s:
                errors.append(f"{sid}:missing_key:{key}")
        if sid in seen_ids:
            errors.append(f"{sid}:duplicate_scene_id")
        seen_ids.add(sid)
        arch = s.get("visual_archetype")
        if arch not in VISUAL_ARCHETYPES:
            errors.append(f"{sid}:invalid_archetype:{arch}")
        dna = s.get("visual_dna")
        if dna not in VISUAL_DNA_STYLES:
            errors.append(f"{sid}:invalid_visual_dna:{dna}")
        else:
            dna_used.add(dna)
        for motif in (s.get("motifs_used") or []):
            if motif in FORBIDDEN_MOTIFS:
                errors.append(f"{sid}:forbidden_motif:{motif}")
        start_s = float(s.get("start_sec", 0.0))
        end_s = float(s.get("end_sec", 0.0))
        dur = end_s - start_s
        if dur <= 0:
            errors.append(f"{sid}:non_positive_duration:{dur}")
        if prev_end is not None and abs(start_s - prev_end) > 0.5:
            warnings.append(f"{sid}:timeline_gap_or_overlap:{round(start_s - prev_end, 2)}s")
        prev_end = end_s
        if prev_arch is not None and arch == prev_arch and not s.get("allow_same_archetype_continuation"):
            errors.append(f"{sid}:consecutive_duplicate_archetype:{arch}")
        prev_arch = arch
        cam = s.get("camera") or {}
        cam_move = str(cam.get("movement", ""))
        if prev_cam_move is not None and cam_move and cam_move == prev_cam_move:
            warnings.append(f"{sid}:consecutive_identical_camera_move:{cam_move}")
        prev_cam_move = cam_move
        if dur > 10.0 and cam_move.lower() in ("", "static", "none"):
            errors.append(f"{sid}:static_shot_too_long:{dur:.1f}s")
        for asset in (s.get("asset_requirements") or []):
            if asset.get("is_synthetic") and asset.get("presented_as_authentic_archival"):
                errors.append(f"{sid}:fake_archival_as_real")
    if len(scenes) >= 6 and len(dna_used) < 3:
        warnings.append(f"limited_visual_dna_mix:used={sorted(dna_used)}")
    return {"ok": len(errors) == 0, "errors": errors, "warnings": warnings}
