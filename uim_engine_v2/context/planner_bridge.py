"""Bridge connecting Universal Temporal & Context Intelligence into the existing V2 beta beat_planner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..editing.beat_planner import extract_key_numbers, split_narration_into_beats
from ..editing.niche_profiles import get_niche_profile
from ..visual_memory import VisualMemoryLedger
from .contracts import RendererType, SceneContext, SpecialistRenderRequest
from .intelligence import IMPLEMENTED_RENDERERS, analyze_narration_context, select_renderer


def _build_disclosure_banner(context: SceneContext) -> str:
    on_screen = [u.note for u in context.uncertainty_disclosures if u.must_disclose_on_screen]
    if on_screen:
        return " | ".join(on_screen[:2])
    return f"Basis: {context.geo_basis.value} • Confidence: {context.confidence_label}"


def _build_camera_directive(renderer: RendererType, duration_sec: float) -> str:
    if renderer == RendererType.GEO_TERRAIN_MAP:
        return f"Continuous 2.5D terrain drift + gentle push-in over {duration_sec:.1f}s (zero static holds)"
    if renderer == RendererType.SPACE_COSMIC:
        return f"Slow orbital dolly and parallax disk drift over {duration_sec:.1f}s"
    if renderer == RendererType.MECHANICAL_CUTAWAY:
        return f"Lateral exploded-view sweep with keyed callout zoom over {duration_sec:.1f}s"
    if renderer == RendererType.ARCHIVAL_EVIDENCE:
        return f"Warm vignette Ken Burns creep + document highlight pan over {duration_sec:.1f}s"
    return f"Measured editorial reveal with subtle ambient motion over {duration_sec:.1f}s"


@dataclass
class UniversalPlannedScene:
    scene_id: str
    start_sec: float
    duration_sec: float
    narration_text: str
    beats: list[dict[str, Any]]
    key_numbers: list[str]
    request: SpecialistRenderRequest

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "start_sec": round(self.start_sec, 3),
            "duration_sec": round(self.duration_sec, 3),
            "end_sec": round(self.start_sec + self.duration_sec, 3),
            "narration_text": self.narration_text,
            "beats": self.beats,
            "key_numbers": self.key_numbers,
            "render_request": self.request.to_dict(),
        }


def plan_universal_documentary(
    scenes_input: list[dict[str, Any]],
    *,
    niche_id: str = "history",
    memory_ledger: VisualMemoryLedger | None = None,
) -> list[UniversalPlannedScene]:
    """Plan narration scenes using existing V2 beta beat splitting + new universal context intelligence."""
    # Validate niche through reused V2 beta profile registry
    _ = get_niche_profile(niche_id)
    _ = memory_ledger  # Accepted for seamless compatibility with existing V2 beta pipeline

    cursor = 0.0
    planned: list[UniversalPlannedScene] = []
    for idx, item in enumerate(scenes_input):
        sid = str(item.get("scene_id") or f"scene_{idx:02d}")
        text = str(item.get("narration_text") or "")
        dur = float(item.get("duration_sec") or 6.0)

        # Reuse existing V2 beta beat splitting and key-number extraction
        beats = split_narration_into_beats(text, cursor, dur)
        numbers = extract_key_numbers(text)

        # Run Universal Temporal & Context Intelligence
        ctx: SceneContext = analyze_narration_context(sid, text)
        renderer, fallback, notes = select_renderer(ctx)
        is_impl = renderer in IMPLEMENTED_RENDERERS

        # Word-proportional reveal cues tied directly to narration beats
        cues = tuple(
            {
                "beat_index": b["beat_index"],
                "t_rel": round((b["start_sec"] - cursor) / max(dur, 0.001), 4),
                "text": b["text"],
            }
            for b in beats
        )

        treatment = (
            "textured_terrain_relief_v1"
            if renderer == RendererType.GEO_TERRAIN_MAP
            else f"{renderer.value}_v1"
        )
        req = SpecialistRenderRequest(
            scene_id=sid,
            renderer_type=renderer,
            is_implemented=is_impl,
            scene_context=ctx,
            duration_sec=dur,
            visual_treatment=treatment,
            camera_directive=_build_camera_directive(renderer, dur),
            disclosure_banner=_build_disclosure_banner(ctx),
            sync_cues=cues,
            fallback_renderer=fallback,
            notes=notes,
        )
        planned.append(
            UniversalPlannedScene(
                scene_id=sid,
                start_sec=cursor,
                duration_sec=dur,
                narration_text=text,
                beats=beats,
                key_numbers=numbers,
                request=req,
            )
        )
        cursor += dur
    return planned
