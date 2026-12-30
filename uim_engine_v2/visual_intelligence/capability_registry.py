"""Phase 5 Capability-Aware Rendering Registry & Gap Resolver (`uim.capability_registry.v1`).

Honest, environment-aware registry describing what rendering capabilities
actually exist and work in this CPU-only production environment (zero NASA APIs,
zero paid APIs, zero assumed GPU/external generation access).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import importlib.util
from pathlib import Path
import shutil
from typing import Any


@dataclass(frozen=True)
class CapabilitySpec:
    capability_id: str
    description: str
    input_requirements: tuple[str, ...]
    supported_operations: tuple[str, ...]
    output_format: str
    resource_requirements: str
    accuracy_limitations: str
    dependencies: tuple[str, ...]
    available: bool
    tested: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _has_module(mod_name: str) -> bool:
    return importlib.util.find_spec(mod_name) is not None


def _has_offline_geo_cache(geo_cache_dir: Path | None = None) -> bool:
    if geo_cache_dir is not None and Path(geo_cache_dir).exists():
        return any(Path(geo_cache_dir).rglob("*"))
    default_cache = Path("/working_dir/c_2d0580df2d6397be/uim_studio_recovery/geo_cache")
    if default_cache.exists():
        return any(default_cache.rglob("*"))
    return False


class CapabilityRegistry:
    """Live-probed registry of executable rendering capabilities."""

    SCHEMA = "uim.capability_registry.v1"

    def __init__(self, geo_cache_dir: Path | None = None) -> None:
        self.geo_cache_dir = geo_cache_dir
        self._caps = self._probe()

    def _probe(self) -> dict[str, CapabilitySpec]:
        has_pil = _has_module("PIL")
        has_np = _has_module("numpy")
        has_ffmpeg = shutil.which("ffmpeg") is not None
        has_geo_cache = _has_offline_geo_cache(self.geo_cache_dir)

        specs = [
            CapabilitySpec(
                capability_id="procedural_2d_graphics",
                description="Layered vector, diagram, card, callout, and editorial 2D compositing via Pillow/NumPy.",
                input_requirements=("visual_brief", "dimensions", "progress"),
                supported_operations=("vector_shapes", "leader_lines", "callouts", "cutaway_layers", "alpha_composite"),
                output_format="PIL.Image RGB / rawvideo rgb24",
                resource_requirements="CPU-only, <150 MB RAM, 1080p24 capable",
                accuracy_limitations="Schematic/illustrative diagrams; not photorealistic CGI.",
                dependencies=("Pillow", "numpy"),
                available=has_pil and has_np,
                tested=True,
            ),
            CapabilitySpec(
                capability_id="procedural_3d_geometry",
                description="CPU-shaded procedural 3D scenes (gears, planets, hybrid cinematic scenes).",
                input_requirements=("scene_category", "dimensions", "progress", "seed"),
                supported_operations=("ray_shading", "orbital_camera", "gear_mesh", "depth_shading"),
                output_format="PIL.Image RGB",
                resource_requirements="CPU-only, internal_3d_scale recommended (0.5x) for speed",
                accuracy_limitations="Stylized procedural geometry; no arbitrary CAD/Blender import.",
                dependencies=("Pillow", "numpy"),
                available=has_pil and has_np,
                tested=True,
            ),
            CapabilitySpec(
                capability_id="scientific_wave_simulation",
                description="Procedural wave-field and oscillation simulation on CPU.",
                input_requirements=("dimensions", "progress", "seed"),
                supported_operations=("wave_interference", "field_sweep", "depth_contour"),
                output_format="PIL.Image RGB",
                resource_requirements="CPU-only, <250 MB RAM",
                accuracy_limitations="Qualitative wave visualization; not a numerical PDE/CFD solver.",
                dependencies=("Pillow", "numpy"),
                available=has_pil and has_np,
                tested=True,
            ),
            CapabilitySpec(
                capability_id="mechanical_structural_viz",
                description="Animated interlocking gears, astronomical cycle rings, molecular strands, orbital L2, and stratified cutaway primitives.",
                input_requirements=("visual_motif", "callout_nodes", "progress"),
                supported_operations=("rotating_gears", "molecular_translation", "orbital_geometry", "stratified_cutaway", "cycle_rings"),
                output_format="PIL.Image RGB",
                resource_requirements="CPU-only, <120 MB RAM",
                accuracy_limitations="Illustrative structural models; not engineering CAD blueprints.",
                dependencies=("Pillow", "numpy"),
                available=has_pil and has_np,
                tested=True,
            ),
            CapabilitySpec(
                capability_id="geographic_cartography",
                description="Offline Natural Earth GeoJSON boundaries + cached public-domain Blue Marble imagery with real coordinate projection.",
                input_requirements=("narration_excerpt", "topic", "cache_dir", "camera_framing_variant"),
                supported_operations=("coastline_projection", "route_animation", "location_pins", "regional_crop_zoom"),
                output_format="PIL.Image RGB",
                resource_requirements="CPU-only, offline cache required when network disabled",
                accuracy_limitations="No live NASA API calls; relies strictly on cached local geographic assets.",
                dependencies=("Pillow", "numpy", "offline_geo_cache"),
                available=has_pil and has_np and has_geo_cache,
                tested=has_geo_cache,
            ),
            CapabilitySpec(
                capability_id="data_metric_visualization",
                description="Animated bar charts, proportional scale comparisons, and comparative split graphics.",
                input_requirements=("key_metrics", "callout_nodes", "progress"),
                supported_operations=("bar_chart", "proportional_rings", "comparative_split"),
                output_format="PIL.Image RGB",
                resource_requirements="CPU-only, <100 MB RAM",
                accuracy_limitations="Requires extracted/verified numeric metrics for quantitative accuracy.",
                dependencies=("Pillow", "numpy"),
                available=has_pil and has_np,
                tested=True,
            ),
            CapabilitySpec(
                capability_id="kinetic_typography",
                description="Word-safe editorial headers, semantic clause cards, word-highlighted statements, and subtitle safe-zone layout.",
                input_requirements=("headline_text", "callout_nodes", "narration_excerpt", "progress"),
                supported_operations=("editorial_header", "content_fitted_cards", "kinetic_highlight", "safe_zone_enforcement"),
                output_format="PIL.Image RGB",
                resource_requirements="CPU-only, DejaVu TrueType fonts",
                accuracy_limitations="Latin script layout; non-Latin scripts require additional font coverage.",
                dependencies=("Pillow", "DejaVu fonts"),
                available=has_pil,
                tested=True,
            ),
            CapabilitySpec(
                capability_id="compositing_lighting_camera",
                description="Multi-layer compositing, Ken Burns camera motion, vignette/grade lighting, and story-aware shot transitions.",
                input_requirements=("outgoing_frame", "incoming_frame", "transition_spec", "progress"),
                supported_operations=("match_cut", "cross_dissolve", "scale_bridge", "parallax_push", "focus_rack_dissolve", "dip_to_obsidian"),
                output_format="PIL.Image RGB / FFmpeg H.264 stream",
                resource_requirements="CPU-only, <360 MB peak RSS at 1080p24",
                accuracy_limitations="2.5D parallax and 2D optical transitions; no volumetric ray-traced lighting.",
                dependencies=("Pillow", "numpy", "ffmpeg"),
                available=has_pil and has_np and has_ffmpeg,
                tested=has_ffmpeg,
            ),
            CapabilitySpec(
                capability_id="archival_plate_presentation",
                description="SHA-256 verified local archival photograph/document framing with restrained motion and provenance tagging.",
                input_requirements=("verified_local_image", "metadata", "progress"),
                supported_operations=("ken_burns_plate", "evidence_framing", "annotation_card"),
                output_format="PIL.Image RGB",
                resource_requirements="CPU-only, verified local assets required",
                accuracy_limitations="Never fabricates historical photographs; fails closed when plate is missing under strict mode.",
                dependencies=("Pillow", "local_verified_assets"),
                available=has_pil,
                tested=True,
            ),
            CapabilitySpec(
                capability_id="audio_sync_captions",
                description="FFmpeg AAC 48kHz stereo encoding, atomic chapter MP4 writes, concatenation, and SRT subtitle alignment.",
                input_requirements=("narration_wav", "rawvideo_stream", "shot_timings"),
                supported_operations=("h264_encode", "aac_mux", "atomic_part_write", "chapter_concat", "srt_generation"),
                output_format="MP4 (H.264/AAC) + SRT",
                resource_requirements="CPU-only, ~2 cores, <400 MB RAM",
                accuracy_limitations="Requires pre-generated narration WAV when live TTS quota is disabled.",
                dependencies=("ffmpeg", "ffprobe"),
                available=has_ffmpeg,
                tested=has_ffmpeg,
            ),
            CapabilitySpec(
                capability_id="external_ai_image_video_gen",
                description="External AI image/video generation services.",
                input_requirements=("verified_free_api_access", "quota"),
                supported_operations=("image_generation", "video_generation"),
                output_format="PNG / MP4",
                resource_requirements="External free-tier quota only (zero paid fallback)",
                accuracy_limitations="Unavailable in offline/no-credential CI environment; never assumed available.",
                dependencies=("external_verified_free_quota",),
                available=False,
                tested=False,
            ),
            CapabilitySpec(
                capability_id="photorealistic_3d_blender_cgi",
                description="Full photorealistic path-traced 3D CGI / CAD rendering (Blender/Unreal).",
                input_requirements=("gpu_or_blender_binary", "3d_assets"),
                supported_operations=("path_tracing", "fluid_cfd", "rigged_character_animation"),
                output_format="EXR / MP4",
                resource_requirements="Not supported on 2-core CPU / 7.8 GiB RAM worker",
                accuracy_limitations="Not installed or budgeted on this CPU-only environment.",
                dependencies=("blender", "gpu"),
                available=False,
                tested=False,
            ),
        ]
        return {s.capability_id: s for s in specs}

    def get(self, capability_id: str) -> CapabilitySpec | None:
        return self._caps.get(capability_id)

    def is_available(self, capability_id: str) -> bool:
        spec = self._caps.get(capability_id)
        return bool(spec and spec.available)

    def available_ids(self) -> list[str]:
        return sorted(k for k, v in self._caps.items() if v.available)

    def unavailable_ids(self) -> list[str]:
        return sorted(k for k, v in self._caps.items() if not v.available)

    def to_manifest(self) -> dict[str, Any]:
        return {
            "schema": self.SCHEMA,
            "available": self.available_ids(),
            "unavailable": self.unavailable_ids(),
            "capabilities": {k: v.to_dict() for k, v in self._caps.items()},
        }

    def resolve_capability_gap(
        self,
        *,
        required_capabilities: list[str],
        narrative_mode: str,
        has_verified_asset: bool = False,
        requires_process_motion: bool = False,
    ) -> dict[str, Any]:
        """6-step honest capability-gap resolver (NEVER automatic pan-and-zoom slideshow)."""
        missing = [c for c in required_capabilities if not self.is_available(c)]
        if not missing:
            return {
                "gap_detected": False,
                "missing_capabilities": [],
                "resolution_step": "existing_renderer",
                "resolved_capabilities": list(required_capabilities),
                "slideshow_fallback_used": False,
                "limitation_note": "",
            }

        # Step 2: Compose available capabilities when feasible
        composed: list[str] = []
        for req in required_capabilities:
            if self.is_available(req):
                composed.append(req)
            elif req in ("external_ai_image_video_gen", "photorealistic_3d_blender_cgi"):
                if narrative_mode in ("mechanism_reveal", "cause_and_effect", "cosmic_scale"):
                    composed.extend(["mechanical_structural_viz", "procedural_2d_graphics", "kinetic_typography"])
                elif narrative_mode == "geographic_context" and self.is_available("geographic_cartography"):
                    composed.extend(["geographic_cartography", "kinetic_typography"])
                elif narrative_mode in ("quantitative_scale", "comparative_contrast"):
                    composed.extend(["data_metric_visualization", "kinetic_typography"])
                elif has_verified_asset and not requires_process_motion:
                    composed.extend(["archival_plate_presentation", "kinetic_typography"])
                else:
                    composed.extend(["procedural_2d_graphics", "kinetic_typography"])
            elif req == "geographic_cartography" and has_verified_asset and not requires_process_motion:
                composed.extend(["archival_plate_presentation", "kinetic_typography"])
            else:
                composed.extend(["procedural_2d_graphics", "kinetic_typography"])

        # Deduplicate preserving order
        dedup_composed = list(dict.fromkeys(c for c in composed if self.is_available(c)))
        if dedup_composed:
            step = "composed_procedural_solution" if not (has_verified_asset and not requires_process_motion) else "verified_archival_evidence"
            note = (
                f"Unavailable capability {missing}; resolved via {step} using {dedup_composed}. "
                "Zero fabricated evidence and zero generic slideshow fallback."
            )
            return {
                "gap_detected": True,
                "missing_capabilities": missing,
                "resolution_step": step,
                "resolved_capabilities": dedup_composed,
                "slideshow_fallback_used": False,
                "limitation_note": note,
            }

        return {
            "gap_detected": True,
            "missing_capabilities": missing,
            "resolution_step": "documented_limitation",
            "resolved_capabilities": [],
            "slideshow_fallback_used": False,
            "limitation_note": f"No available capability can satisfy {missing}. Documented limitation escalated.",
        }
