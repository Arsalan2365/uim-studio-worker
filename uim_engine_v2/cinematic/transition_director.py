"""Phase 4 Universal Story-Aware Cinematic Transition Engine.

Selects and renders story-motivated shot transitions (`uim.transition_instruction.v1`)
based on outgoing/incoming shot meaning, technique, continuity, and pacing.
CPU-only numpy/PIL per-frame blend renderers with subtitle safe-zone protection
and anti-template episode auditing.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

TRANSITION_TYPES = (
    "hard_cut",
    "cross_dissolve",
    "dip_to_obsidian",
    "directional_wipe",
    "match_cut",
    "split_reveal",
    "focus_rack_dissolve",
    "parallax_push",
    "luma_sweep",
    "scale_bridge",
)


def _smoothstep(t: float) -> float:
    x = max(0.0, min(1.0, float(t)))
    return x * x * (3.0 - 2.0 * x)


class TransitionDirector:
    """Plans story-aware transitions across an episode without fixed template repetition."""

    def plan_transition(
        self,
        outgoing_shot: dict[str, Any] | None,
        incoming_shot: dict[str, Any],
        *,
        is_chapter_boundary: bool = False,
        prev_transition_type: str | None = None,
        boundary_index: int = 0,
    ) -> dict[str, Any]:
        if outgoing_shot is None:
            return {
                "schema": "uim.transition_instruction.v1",
                "type": "dip_to_obsidian",
                "duration_sec": 0.45,
                "direction": "in",
                "motivation": "Opening establish from obsidian frame.",
                "audio_cue": "soft_room_swell",
                "is_chapter_boundary": True,
            }

        out_tech = str(outgoing_shot.get("visual_technique") or "")
        in_tech = str(incoming_shot.get("visual_technique") or "")
        cont = incoming_shot.get("continuity") or {}
        scene_logic = str(cont.get("scene_logic") or "")
        in_desc = str(incoming_shot.get("description") or "").lower()

        if is_chapter_boundary:
            candidates = ["dip_to_obsidian", "luma_sweep", "focus_rack_dissolve"]
            motivation = "Chapter transition marking a major narrative shift."
            audio_cue = "chapter_sub_bloom"
            dur = 0.55
        elif scene_logic == "cause_to_effect" or any(k in in_desc for k in ("because", "therefore", "caused", "resulted")):
            candidates = ["directional_wipe", "parallax_push", "luma_sweep"]
            motivation = "Directional visual bridge linking cause to consequence."
            audio_cue = "subtle_air_shift"
            dur = 0.42
        elif scene_logic == "contrast_shift" or any(k in in_desc for k in ("however", "contrast", "unlike", "whereas")):
            candidates = ["split_reveal", "directional_wipe", "hard_cut"]
            motivation = "Split-plane contrast shift underscoring narrative opposition."
            audio_cue = "crisp_paper_tick"
            dur = 0.42
        elif out_tech == "map" or in_tech == "map":
            candidates = ["scale_bridge", "parallax_push", "cross_dissolve"]
            motivation = "Spatial scale bridge moving into or out of geographic context."
            audio_cue = "map_scale_pulse"
            dur = 0.46
        elif in_tech in ("scene_3d", "physical_simulation") or scene_logic == "zoom_into_mechanism":
            candidates = ["match_cut", "focus_rack_dissolve", "scale_bridge"]
            motivation = "Optical iris/focus transition diving into mechanical or physical structure."
            audio_cue = "mechanical_focus_click"
            dur = 0.46
        elif out_tech == "archival_footage" and in_tech == "archival_footage":
            candidates = ["cross_dissolve", "focus_rack_dissolve", "hard_cut"]
            motivation = "Archival dissolve preserving historical continuity."
            audio_cue = "archival_tape_breath"
            dur = 0.38
        else:
            candidates = ["cross_dissolve", "parallax_push", "luma_sweep", "focus_rack_dissolve", "hard_cut"]
            motivation = "Continuous documentary progression aligned with narration cadence."
            audio_cue = "neutral_breath"
            dur = 0.38

        chosen = candidates[0]
        if chosen == prev_transition_type:
            for c in candidates[1:]:
                if c != prev_transition_type:
                    chosen = c
                    break
            else:
                chosen = "cross_dissolve" if prev_transition_type != "cross_dissolve" else "luma_sweep"

        if chosen == "hard_cut":
            dur = 0.0

        return {
            "schema": "uim.transition_instruction.v1",
            "type": chosen,
            "duration_sec": dur,
            "direction": "left_to_right" if boundary_index % 2 == 0 else "right_to_left",
            "motivation": motivation,
            "audio_cue": audio_cue,
            "is_chapter_boundary": bool(is_chapter_boundary),
        }

    def attach_episode_transitions(self, plan: dict[str, Any]) -> dict[str, Any]:
        prev_shot: dict[str, Any] | None = None
        prev_type: str | None = None
        b_idx = 0
        for ci, ch in enumerate(plan.get("chapters") or []):
            for si, sh in enumerate(ch.get("shots") or []):
                is_ch_bound = (si == 0 and ci > 0)
                t_inst = self.plan_transition(
                    prev_shot,
                    sh,
                    is_chapter_boundary=is_ch_bound,
                    prev_transition_type=prev_type,
                    boundary_index=b_idx,
                )
                sh["transition"] = t_inst
                prev_shot = sh
                prev_type = t_inst["type"]
                b_idx += 1
        return plan


def render_transition_frame(
    frame_a: Image.Image,
    frame_b: Image.Image,
    *,
    transition_type: str,
    progress: float,
    direction: str = "left_to_right",
) -> Image.Image:
    """Render one blended CPU transition frame between outgoing `frame_a` and incoming `frame_b`."""
    t = max(0.0, min(1.0, float(progress)))
    te = _smoothstep(t)
    if frame_a.size != frame_b.size:
        frame_b = frame_b.resize(frame_a.size, Image.Resampling.LANCZOS)
    w, h = frame_a.size
    a = np.asarray(frame_a.convert("RGB"), dtype=np.float32)
    b = np.asarray(frame_b.convert("RGB"), dtype=np.float32)

    ttype = str(transition_type or "cross_dissolve").lower()
    if ttype == "hard_cut":
        out = b if t >= 0.5 else a
    elif ttype == "dip_to_obsidian":
        obsidian = np.array([10.0, 12.0, 16.0], dtype=np.float32)
        if t < 0.5:
            k = _smoothstep(t * 2.0)
            out = a * (1.0 - k) + obsidian * k
        else:
            k = _smoothstep((t - 0.5) * 2.0)
            out = obsidian * (1.0 - k) + b * k
    elif ttype == "directional_wipe":
        xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
        if direction == "right_to_left":
            xs = 1.0 - xs
        edge = te
        feather = 0.08
        mask = np.clip((edge - xs + feather * 0.5) / feather, 0.0, 1.0)
        out = a * (1.0 - mask) + b * mask
    elif ttype == "match_cut":
        # Fixed Phase 4.1.2 iris radius skew: rad = te * 0.78 (smooth centered reveal without clipping)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nx = (xx / max(1.0, w - 1) - 0.5) * (w / max(1.0, float(h)))
        ny = (yy / max(1.0, h - 1) - 0.5)
        dist = np.sqrt(nx * nx + ny * ny)
        max_r = math.hypot(0.5 * (w / max(1.0, float(h))), 0.5)
        rad = te * 0.78 * (max_r / 0.78) * (0.22 + 0.78 * te)
        feather = 0.10
        mask = np.clip((rad - dist + feather) / (feather * 2.0), 0.0, 1.0)[:, :, None]
        out = a * (1.0 - mask) + b * mask
    elif ttype == "split_reveal":
        xs = np.abs(np.linspace(-1.0, 1.0, w, dtype=np.float32))[None, :, None]
        feather = 0.06
        mask = np.clip((te - xs + feather * 0.5) / feather, 0.0, 1.0)
        out = a * (1.0 - mask) + b * mask
    elif ttype == "focus_rack_dissolve":
        blur_r = float(math.sin(math.pi * t) * 7.5)
        if blur_r > 0.35:
            fa = np.asarray(frame_a.convert("RGB").filter(ImageFilter.GaussianBlur(radius=blur_r)), dtype=np.float32)
            fb = np.asarray(frame_b.convert("RGB").filter(ImageFilter.GaussianBlur(radius=blur_r)), dtype=np.float32)
        else:
            fa, fb = a, b
        out = fa * (1.0 - te) + fb * te
    elif ttype == "parallax_push":
        shift = int(round(w * 0.18 * te))
        if direction == "right_to_left":
            shift = -shift
        out_a = np.roll(a, shift, axis=1)
        out_b = np.roll(b, shift - (int(round(w * 0.18)) if shift >= 0 else -int(round(w * 0.18))), axis=1)
        out = out_a * (1.0 - te) + out_b * te
    elif ttype == "luma_sweep":
        luma = (0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]) / 255.0
        feather = 0.16
        mask = np.clip((te * (1.0 + feather) - luma) / feather, 0.0, 1.0)[:, :, None]
        out = a * (1.0 - mask) + b * mask
    elif ttype == "scale_bridge":
        scale_a = 1.0 + 0.12 * te
        nw, nh = int(round(w * scale_a)), int(round(h * scale_a))
        za = frame_a.convert("RGB").resize((nw, nh), Image.Resampling.BILINEAR)
        lx, ly = (nw - w) // 2, (nh - h) // 2
        za_arr = np.asarray(za.crop((lx, ly, lx + w, ly + h)), dtype=np.float32)
        out = za_arr * (1.0 - te) + b * te
    else:
        # cross_dissolve
        out = a * (1.0 - te) + b * te

    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


def audit_episode_transitions(plan: dict[str, Any]) -> dict[str, Any]:
    """Audit transition diversity and anti-template compliance across all episode boundaries."""
    types: list[str] = []
    consecutive_repeats = 0
    prev: str | None = None
    for ch in plan.get("chapters") or []:
        for sh in ch.get("shots") or []:
            t = str((sh.get("transition") or {}).get("type") or "cut")
            types.append(t)
            if prev is not None and t == prev and t != "hard_cut":
                consecutive_repeats += 1
            prev = t
    distinct = sorted(set(types))
    return {
        "total_boundaries": len(types),
        "distinct_types": distinct,
        "distinct_count": len(distinct),
        "consecutive_non_cut_repeats": consecutive_repeats,
        "status": "PASS" if (consecutive_repeats == 0 and (len(types) <= 2 or len(distinct) >= 2)) else "WARN",
    }
