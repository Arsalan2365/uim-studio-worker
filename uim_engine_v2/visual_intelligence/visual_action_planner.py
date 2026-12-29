"""Phase 3.10 Evidence-Grounded Visual Action Planner.

Maps SemanticBeat nodes into concrete, CPU-renderable VisualAction specs.
Enforces strict evidence gating:
  - Unsupported actions (e.g., map route without >= 2 verified waypoints,
    boundary transition without before/after polygons, numerical counter
    without numeric value + unit, timeline without >= 2 dated events)
    are REJECTED and downgraded safely with an explicit `rejection_reason`.
  - Every action carries `evidence_status` (`verified_evidence`,
    `schematic_reconstruction`, or `editorial_fallback`), `evidence_refs`,
    and `reconstruction_disclosure` when applicable.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SUPPORTED_ACTION_TYPES: tuple[str, ...] = (
    "map_route_animation",
    "boundary_transition",
    "mechanical_cutaway_motion",
    "trajectory_path_animation",
    "diagram_progressive_assembly",
    "archival_examine_reconstruct",
    "split_before_after_compare",
    "data_counter_scale",
    "timeline_event_build",
    "contextual_parallax_examine",
)


@dataclass
class VisualAction:
    beat_id: str
    chapter_id: str
    action_type: str
    requested_action_type: str
    duration_sec: float
    evidence_status: str  # verified_evidence | schematic_reconstruction | editorial_fallback
    evidence_refs: list[str] = field(default_factory=list)
    is_reconstruction: bool = False
    reconstruction_disclosure: str = ""
    rejection_reason: str | None = None
    motion_type: str = "depth_parallax"
    treatment: str = "layered_parallax"
    typography_mode: str = "mask_reveal"
    params: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_visual_action(action_type: str, beat: dict[str, Any]) -> tuple[bool, str | None]:
    """Verify that the semantic beat has sufficient evidence to execute `action_type`."""
    meta = dict(beat.get("metadata") or {})
    if action_type not in SUPPORTED_ACTION_TYPES:
        return False, f"unknown_action_type:{action_type}"

    if action_type == "map_route_animation":
        wps = meta.get("waypoints") or []
        if not isinstance(wps, list) or len(wps) < 2:
            return False, "missing_verified_waypoints_min_2"
        for wp in wps:
            if not isinstance(wp, dict) or "lat" not in wp or "lon" not in wp:
                return False, "invalid_waypoint_coordinates"
        return True, None

    if action_type == "boundary_transition":
        before = meta.get("before_polygon") or []
        after = meta.get("after_polygon") or []
        if len(before) < 3 or len(after) < 3:
            return False, "missing_verified_before_after_polygons"
        return True, None

    if action_type == "mechanical_cutaway_motion":
        comps = meta.get("components") or []
        if not isinstance(comps, list) or len(comps) < 2:
            return False, "missing_mechanical_components_min_2"
        return True, None

    if action_type == "trajectory_path_animation":
        wps = meta.get("waypoints") or []
        if not isinstance(wps, list) or len(wps) < 2:
            return False, "missing_trajectory_points_min_2"
        return True, None

    if action_type == "diagram_progressive_assembly":
        nodes = meta.get("nodes") or []
        if not isinstance(nodes, list) or len(nodes) < 2:
            return False, "missing_diagram_nodes_min_2"
        return True, None

    if action_type == "split_before_after_compare":
        items = meta.get("compare_items") or []
        if not isinstance(items, list) or len(items) < 2:
            return False, "missing_comparison_items_min_2"
        return True, None

    if action_type == "data_counter_scale":
        q = beat.get("quantity")
        scale_items = meta.get("scale_items") or []
        if isinstance(q, dict) and q.get("value") is not None and q.get("unit"):
            return True, None
        if isinstance(scale_items, list) and len(scale_items) >= 2:
            return True, None
        return False, "missing_numeric_value_and_unit"

    if action_type == "timeline_event_build":
        events = meta.get("timeline_events") or []
        if not isinstance(events, list) or len(events) < 2:
            return False, "missing_dated_timeline_events_min_2"
        return True, None

    return True, None


def _requested_action_for_category(cat: str) -> str:
    return {
        "movement": "map_route_animation",
        "border_change": "boundary_transition",
        "mechanism": "mechanical_cutaway_motion",
        "trajectory": "trajectory_path_animation",
        "process": "diagram_progressive_assembly",
        "discovery": "archival_examine_reconstruct",
        "comparison": "split_before_after_compare",
        "numerical": "data_counter_scale",
        "chronology": "timeline_event_build",
        "narrative": "contextual_parallax_examine",
    }.get(cat, "contextual_parallax_examine")


def plan_visual_action(beat: dict[str, Any]) -> VisualAction:
    """Select an evidence-grounded VisualAction for a single SemanticBeat."""
    cat = str(beat.get("action_category") or "narrative")
    requested = _requested_action_for_category(cat)
    ok, reason = validate_visual_action(requested, beat)
    meta = dict(beat.get("metadata") or {})
    refs = list(beat.get("evidence_refs") or [])
    dur = max(1.5, float(beat.get("duration_sec") or 4.0))

    if ok:
        action_type = requested
        rejection_reason = None
    else:
        # Honest downgrade — never fake map routes, polygons, or numbers!
        action_type = "archival_examine_reconstruct" if refs else "contextual_parallax_examine"
        rejection_reason = reason

    is_recon = bool(
        beat.get("is_reconstruction")
        or action_type in {"mechanical_cutaway_motion", "trajectory_path_animation", "diagram_progressive_assembly"}
    )
    if action_type in {"contextual_parallax_examine"} and not refs:
        ev_status = "editorial_fallback"
    elif is_recon:
        ev_status = "schematic_reconstruction"
    elif refs:
        ev_status = "verified_evidence"
    else:
        ev_status = "editorial_fallback"

    disclosure = ""
    if is_recon:
        disclosure = "SCHEMATIC RECONSTRUCTION · BASED ON DOCUMENTED EVIDENCE"
    elif ev_status == "verified_evidence":
        disclosure = "VERIFIED EVIDENCE"
    else:
        disclosure = "EDITORIAL CONTEXT · LIMITED EVIDENCE"

    treatment_map = {
        "map_route_animation": ("map_route_overlay", "path_follow", "leader_callout"),
        "boundary_transition": ("map_route_overlay", "masked_reveal", "tracking_compress"),
        "mechanical_cutaway_motion": ("diagram_assembly", "gear_mesh_rotation", "leader_callout"),
        "trajectory_path_animation": ("map_route_overlay", "path_follow", "scale_impact_settle"),
        "diagram_progressive_assembly": ("diagram_assembly", "node_progression", "staggered_line"),
        "archival_examine_reconstruct": ("document_examination", "spotlight_track", "cutout_stamp"),
        "split_before_after_compare": ("split_screen_compare", "split_divider", "focus_word_dim"),
        "data_counter_scale": ("annotated_evidence", "scale_transition", "number_counter"),
        "timeline_event_build": ("timeline_construction", "progressive_line", "staggered_line"),
        "contextual_parallax_examine": ("layered_parallax", "depth_parallax", "mask_reveal"),
    }
    treatment, motion_type, typo_mode = treatment_map.get(
        action_type, ("layered_parallax", "depth_parallax", "mask_reveal")
    )

    params: dict[str, Any] = {
        "subject": beat.get("subject") or "",
        "action": beat.get("action") or "",
        "time_date": beat.get("time_date"),
        "quantity": beat.get("quantity"),
        "spatial_relation": beat.get("spatial_relation"),
    }
    for k in (
        "waypoints", "route_label", "map_bounds", "before_polygon", "after_polygon",
        "components", "nodes", "edges", "timeline_events", "compare_items", "scale_items",
        "focus_point",
    ):
        if k in meta:
            params[k] = meta[k]

    return VisualAction(
        beat_id=str(beat.get("beat_id") or "b01"),
        chapter_id=str(beat.get("chapter_id") or "c01"),
        action_type=action_type,
        requested_action_type=requested,
        duration_sec=dur,
        evidence_status=ev_status,
        evidence_refs=refs,
        is_reconstruction=is_recon,
        reconstruction_disclosure=disclosure,
        rejection_reason=rejection_reason,
        motion_type=motion_type,
        treatment=treatment,
        typography_mode=typo_mode,
        params=params,
    )


def plan_visual_actions_for_graph(beat_graph: dict[str, Any]) -> list[dict[str, Any]]:
    """Plan validated visual actions for every beat in a SemanticBeatGraph."""
    return [plan_visual_action(b).to_dict() for b in (beat_graph.get("beats") or [])]
