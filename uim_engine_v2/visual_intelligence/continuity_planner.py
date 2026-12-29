"""Phase 3.10 Shot-Level Visual Continuity Planner.

Tracks across consecutive shots:
  - visual_motif (repeated ONLY when narratively justified)
  - camera_direction (avoids jarring consecutive whips)
  - subject_position (balanced rule-of-thirds / continuity)
  - palette (respects 60/30/10 harmony)
  - depth_layer
  - transition_type
  - asset_id reuse
  - motion_type repetition
  - scene-to-scene visual logic

Never resolves repetition by randomly rotating assets.
"""

from __future__ import annotations

from typing import Any

_OPPOSITE_DIR = {
    "left_to_right": "right_to_left",
    "right_to_left": "left_to_right",
    "push_in": "pull_out",
    "pull_out": "push_in",
}

_ALT_MOTION_BY_ACTION = {
    "map_route_animation": ["path_follow", "spotlight_track"],
    "boundary_transition": ["masked_reveal", "split_divider"],
    "mechanical_cutaway_motion": ["gear_mesh_rotation", "focus_rack"],
    "trajectory_path_animation": ["path_follow", "depth_parallax"],
    "diagram_progressive_assembly": ["node_progression", "progressive_line"],
    "archival_examine_reconstruct": ["spotlight_track", "masked_reveal"],
    "split_before_after_compare": ["split_divider", "masked_reveal"],
    "data_counter_scale": ["scale_transition", "progressive_line"],
    "timeline_event_build": ["progressive_line", "node_progression"],
    "contextual_parallax_examine": ["depth_parallax", "spotlight_track"],
}


def plan_shot_continuity(
    actions: list[dict[str, Any]],
    *,
    beats: list[dict[str, Any]] | None = None,
    palette_id: str = "obsidian_gold",
) -> list[dict[str, Any]]:
    """Build deterministic shot-level continuity records for a sequence of actions."""
    beat_map = {str(b.get("beat_id")): b for b in (beats or [])}
    out: list[dict[str, Any]] = []

    prev_motion: str | None = None
    prev_dir: str | None = None
    prev_asset: str | None = None
    asset_counts: dict[str, int] = {}
    motif_counts: dict[str, int] = {}

    for idx, act in enumerate(actions):
        bid = str(act.get("beat_id") or f"b{idx + 1:02d}")
        beat = beat_map.get(bid) or {}
        meta = dict(beat.get("metadata") or {})
        action_type = str(act.get("action_type") or "contextual_parallax_examine")
        motion = str(act.get("motion_type") or "depth_parallax")

        # Diversify identical consecutive motion WITHOUT changing the asset randomly
        motion_adjusted = False
        if motion == prev_motion:
            cands = _ALT_MOTION_BY_ACTION.get(action_type, ["depth_parallax", "spotlight_track"])
            for c in cands:
                if c != prev_motion:
                    motion = c
                    motion_adjusted = True
                    break

        # Camera direction continuity (avoid instant opposite whip)
        cam_dir = "left_to_right" if idx % 2 == 0 else "push_in"
        if action_type == "map_route_animation":
            cam_dir = "left_to_right"
        elif action_type == "mechanical_cutaway_motion":
            cam_dir = "steady_center"
        elif action_type == "data_counter_scale":
            cam_dir = "steady_left"
        if prev_dir and _OPPOSITE_DIR.get(cam_dir) == prev_dir:
            cam_dir = "steady_center"

        # Subject position (alternates cleanly on context shifts)
        subj_pos = "center" if action_type in {"mechanical_cutaway_motion", "map_route_animation"} else (
            "left_third" if idx % 2 == 0 else "right_third"
        )

        # Motif tracking
        motif = str(meta.get("visual_motif") or act.get("params", {}).get("subject") or "")
        is_recurring = bool(meta.get("is_recurring_motif"))
        just = str(meta.get("narrative_justification") or "")
        if motif:
            motif_counts[motif] = motif_counts.get(motif, 0) + 1
        motif_justified = (not motif) or (motif_counts.get(motif, 0) <= 1) or (is_recurring and bool(just))

        # Asset reuse tracking (never silently rotates to an unrelated asset)
        asset_id = str(meta.get("asset_id") or "")
        asset_reuse_warning = False
        if asset_id:
            asset_counts[asset_id] = asset_counts.get(asset_id, 0) + 1
            if asset_id == prev_asset and not (is_recurring and bool(just)):
                asset_reuse_warning = True

        # Scene-to-scene transition logic
        if idx == 0:
            transition = "fade_from_obsidian"
            scene_logic = "opening_establish"
        elif beat.get("cause_effect"):
            transition = "directional_wipe"
            scene_logic = "cause_to_effect"
        elif action_type == "split_before_after_compare":
            transition = "split_divider_reveal"
            scene_logic = "contrast_shift"
        elif action_type == "mechanical_cutaway_motion":
            transition = "focus_dissolve"
            scene_logic = "zoom_into_mechanism"
        elif action_type == "data_counter_scale":
            transition = "scale_bridge"
            scene_logic = "quantify_claim"
        else:
            transition = "match_cut" if idx % 2 == 1 else "focus_dissolve"
            scene_logic = "narrative_progression"

        out.append({
            "beat_id": bid,
            "shot_index": idx,
            "action_type": action_type,
            "motion_type": motion,
            "motion_adjusted": motion_adjusted,
            "camera_direction": cam_dir,
            "subject_position": subj_pos,
            "palette": palette_id,
            "depth_layer": "multi_plane" if action_type in {"contextual_parallax_examine", "mechanical_cutaway_motion"} else "graphic_stage",
            "transition_type": transition,
            "scene_logic": scene_logic,
            "visual_motif": motif or None,
            "is_recurring_motif": is_recurring,
            "narrative_justification": just,
            "motif_justified": motif_justified,
            "asset_id": asset_id or None,
            "asset_reuse_warning": asset_reuse_warning,
        })

        prev_motion = motion
        prev_dir = cam_dir
        prev_asset = asset_id or prev_asset

    return out
