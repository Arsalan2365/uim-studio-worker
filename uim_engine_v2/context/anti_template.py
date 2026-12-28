"""Anti-Template Visual Intelligence & Content-Driven Composition Selector (Phase 3.1).

Evaluates scene-level composition diversity, camera variety, lighting/palette contrast,
and renderer repetition across neighbouring scenes and chapters. Prevents the studio
from defaulting into a fixed animation template while keeping continuity intentional.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .contracts import RendererType, SceneContext

# Composition families per renderer so repeated renderers never reuse identical layouts.
COMPOSITION_VARIANTS: dict[RendererType, tuple[str, ...]] = {
    RendererType.GEO_TERRAIN_MAP: (
        "wide_establishing_terrain_sweep",
        "harbor_corridor_oblique_push",
        "strait_northbound_tracking_glide",
    ),
    RendererType.HISTORICAL_ENVIRONMENT: (
        "aerial_parallax_reveal",
        "rampart_eye_level_drift",
        "split_horizon_atmosphere",
    ),
    RendererType.DATA_KINETIC_TYPOGRAPHY: (
        "thesis_statement_editorial",
        "comparative_numeral_timeline",
        "marginalia_quote_emphasis",
    ),
    RendererType.MECHANICAL_CUTAWAY: (
        "lateral_exploded_inspection",
        "ballistic_force_vector_diagram",
        "thermal_stress_profile",
    ),
    RendererType.SCIENTIFIC_DIAGRAM: (
        "elevation_slope_mechanics",
        "orbital_epoch_comparison",
        "causal_flow_schematic",
    ),
    RendererType.ARCHIVAL_EVIDENCE: (
        "folio_plate_macro_drift",
        "trade_realignment_ledger",
        "annotated_chronicle_spread",
    ),
    RendererType.SPACE_COSMIC: (
        "protoplanetary_disk_dolly",
        "heliocentric_orbital_overview",
        "deep_space_parallax_drift",
    ),
}

CAMERA_CLASSES: dict[str, tuple[str, ...]] = {
    "wide": ("slow_aerial_glide", "gentle_pull_back", "horizon_drift"),
    "medium": ("oblique_push_in", "lateral_track", "diagonal_pan"),
    "detail": ("macro_inspection_pan", "controlled_zoom_in", "rack_focus_creep"),
}

PALETTE_BY_RENDERER: dict[RendererType, str] = {
    RendererType.GEO_TERRAIN_MAP: "golden_hour_anatolian_terrain",
    RendererType.HISTORICAL_ENVIRONMENT: "dawn_ember_stone",
    RendererType.DATA_KINETIC_TYPOGRAPHY: "obsidian_ivory_editorial",
    RendererType.MECHANICAL_CUTAWAY: "oxidized_bronze_blueprint",
    RendererType.SCIENTIFIC_DIAGRAM: "slate_chalk_engineering",
    RendererType.ARCHIVAL_EVIDENCE: "warm_vellum_museum_folio",
    RendererType.SPACE_COSMIC: "deep_nebula_amber_void",
}


@dataclass(frozen=True)
class CompositionDecision:
    scene_id: str
    renderer_type: RendererType
    composition_variant: str
    camera_class: str
    palette_mood: str
    transition_in: str
    framing_scale: str
    continuity_reason: str | None
    repetition_warnings: tuple[str, ...] = ()
    anti_template_passed: bool = True

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["renderer_type"] = self.renderer_type.value
        d["repetition_warnings"] = list(self.repetition_warnings)
        return d


@dataclass
class DiversityAuditReport:
    total_scenes: int
    unique_renderers: int
    unique_compositions: int
    unique_camera_classes: int
    unique_palettes: int
    adjacent_same_renderer_count: int
    adjacent_same_composition_count: int
    adjacent_same_camera_count: int
    warnings: list[str] = field(default_factory=list)
    passed: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AntiTemplateDirector:
    """Tracks visual motifs across scenes and selects non-repetitive, meaning-driven compositions."""

    def __init__(self) -> None:
        self._history: list[CompositionDecision] = []

    @property
    def history(self) -> list[CompositionDecision]:
        return list(self._history)

    def choose_composition(
        self,
        scene_id: str,
        renderer: RendererType,
        context: SceneContext,
        *,
        scene_index: int,
        emotional_purpose: str = "explain",
        continuity_reason: str | None = None,
    ) -> CompositionDecision:
        prev = self._history[-1] if self._history else None
        used_comps = {h.composition_variant for h in self._history}
        used_cams = {h.camera_class for h in self._history[-2:]} if self._history else set()
        warnings: list[str] = []

        # 1. Select composition variant avoiding recent reuse
        variants = COMPOSITION_VARIANTS.get(renderer, ("default_bespoke",))
        comp = next((v for v in variants if v not in used_comps), variants[scene_index % len(variants)])

        # 2. Choose framing scale from storytelling beat & emotional purpose
        if emotional_purpose in ("hook", "establish", "scale"):
            scale = "wide"
        elif emotional_purpose in ("mechanism", "evidence", "detail", "precision"):
            scale = "detail"
        else:
            scale = "medium"

        # 3. Choose camera movement avoiding adjacent repetition
        cam_pool = CAMERA_CLASSES[scale]
        cam = next((c for c in cam_pool if c not in used_cams), cam_pool[scene_index % len(cam_pool)])

        # 4. Palette follows subject/renderer mood (never one flat template)
        palette = PALETTE_BY_RENDERER.get(renderer, "neutral_documentary")

        # 5. Transition varies organically by context boundary
        if prev is None:
            trans = "soft_fade_from_black"
        elif prev.palette_mood != palette:
            trans = "dissolve_palette_bridge"
        elif prev.renderer_type == renderer:
            trans = "continuous_camera_handoff"
        else:
            trans = "editorial_cut_subtle_fade"

        # 6. Flag genuine repetition unless justified by narrative continuity
        passed = True
        if prev is not None:
            if prev.renderer_type == renderer and not continuity_reason:
                warnings.append(
                    f"Adjacent scenes '{prev.scene_id}' and '{scene_id}' share renderer '{renderer.value}' without continuity_reason."
                )
            if prev.composition_variant == comp and not continuity_reason:
                warnings.append(
                    f"Repeated composition '{comp}' between '{prev.scene_id}' and '{scene_id}'."
                )
                passed = False
            if prev.camera_class == cam:
                warnings.append(
                    f"Repeated camera movement '{cam}' between '{prev.scene_id}' and '{scene_id}'."
                )

        decision = CompositionDecision(
            scene_id=scene_id,
            renderer_type=renderer,
            composition_variant=comp,
            camera_class=cam,
            palette_mood=palette,
            transition_in=trans,
            framing_scale=scale,
            continuity_reason=continuity_reason,
            repetition_warnings=tuple(warnings),
            anti_template_passed=passed,
        )
        self._history.append(decision)
        return decision

    def audit(self) -> DiversityAuditReport:
        n = len(self._history)
        adj_ren = sum(
            1 for i in range(1, n)
            if self._history[i].renderer_type == self._history[i - 1].renderer_type
            and not self._history[i].continuity_reason
        )
        adj_comp = sum(
            1 for i in range(1, n)
            if self._history[i].composition_variant == self._history[i - 1].composition_variant
            and not self._history[i].continuity_reason
        )
        adj_cam = sum(
            1 for i in range(1, n)
            if self._history[i].camera_class == self._history[i - 1].camera_class
        )
        all_warnings = [w for h in self._history for w in h.repetition_warnings]
        passed = (adj_comp == 0) and (adj_cam == 0) and (n <= 1 or len({h.composition_variant for h in self._history}) >= min(n, 3))
        return DiversityAuditReport(
            total_scenes=n,
            unique_renderers=len({h.renderer_type for h in self._history}),
            unique_compositions=len({h.composition_variant for h in self._history}),
            unique_camera_classes=len({h.camera_class for h in self._history}),
            unique_palettes=len({h.palette_mood for h in self._history}),
            adjacent_same_renderer_count=adj_ren,
            adjacent_same_composition_count=adj_comp,
            adjacent_same_camera_count=adj_cam,
            warnings=all_warnings,
            passed=passed,
        )
