"""Phase 3.11 Visual Style Intelligence & Narration-Driven Scene Director.

Ensures distinct visual identities across documentary categories:
  - Ancient history NEVER looks like modern engineering.
  - Space NEVER looks like historical reconstruction.
  - Science NEVER becomes a generic flat infographic.
  - Biography / mystery uses chiaroscuro noir archival mood.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class CinematicStyleProfile:
    category: str
    render_method: str  # hybrid_ai_composite | cpu_3d_ray_shaded | archival_hybrid
    environment_id: str
    light_rig_id: str
    color_grade_id: str
    primary_material: str
    accent_material: str
    focal_length_mm: float
    aperture_f: float
    camera_motion: str
    bloom_strength: float
    grain_strength: float
    disclosure_tag: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


STYLE_PROFILES: dict[str, CinematicStyleProfile] = {
    "history": CinematicStyleProfile(
        category="history",
        render_method="hybrid_ai_composite",
        environment_id="ancient_archaeological_chamber",
        light_rig_id="history_warm_museum",
        color_grade_id="history_warm_museum",
        primary_material="aged_bronze",
        accent_material="travertine_stone",
        focal_length_mm=35.0,
        aperture_f=2.8,
        camera_motion="slow_dolly_in",
        bloom_strength=0.26,
        grain_strength=0.022,
        disclosure_tag="HISTORICAL RECONSTRUCTION · ARCHAEOLOGICAL CONTEXT",
    ),
    "space": CinematicStyleProfile(
        category="space",
        render_method="cpu_3d_ray_shaded",
        environment_id="orbital_deep_space",
        light_rig_id="space_solar_terminator",
        color_grade_id="space_deep_cobalt",
        primary_material="planet_terran",
        accent_material="basalt_regolith",
        focal_length_mm=28.0,
        aperture_f=8.0,
        camera_motion="orbital_arc",
        bloom_strength=0.30,
        grain_strength=0.010,
        disclosure_tag="ORBITAL VISUALIZATION · PHYSICAL TERMINATOR SHADING",
    ),
    "engineering": CinematicStyleProfile(
        category="engineering",
        render_method="cpu_3d_ray_shaded",
        environment_id="anodized_macro_studio",
        light_rig_id="engineering_studio_rim",
        color_grade_id="engineering_cool_titanium",
        primary_material="anodized_brass",
        accent_material="machined_titanium",
        focal_length_mm=85.0,
        aperture_f=2.0,
        camera_motion="macro_orbit_push",
        bloom_strength=0.22,
        grain_strength=0.014,
        disclosure_tag="3D MECHANICAL RECONSTRUCTION · PBR-INSPIRED SHADING",
    ),
    "science": CinematicStyleProfile(
        category="science",
        render_method="cpu_3d_ray_shaded",
        environment_id="optical_wave_laboratory",
        light_rig_id="science_optical_lab",
        color_grade_id="science_optical_lab",
        primary_material="optical_glass",
        accent_material="dark_steel",
        focal_length_mm=50.0,
        aperture_f=2.4,
        camera_motion="crane_sweep",
        bloom_strength=0.34,
        grain_strength=0.012,
        disclosure_tag="PHYSICAL MODEL VISUALIZATION · WAVE INTERFERENCE FIELD",
    ),
    "mystery": CinematicStyleProfile(
        category="mystery",
        render_method="hybrid_ai_composite",
        environment_id="noir_investigation_desk",
        light_rig_id="mystery_noir_tungsten",
        color_grade_id="mystery_noir_tungsten",
        primary_material="archival_parchment",
        accent_material="dark_steel",
        focal_length_mm=45.0,
        aperture_f=1.8,
        camera_motion="rack_focus_drift",
        bloom_strength=0.22,
        grain_strength=0.028,
        disclosure_tag="DRAMATIC RECONSTRUCTION · ARCHIVAL EVIDENCE",
    ),
}


def select_cinematic_style(category: str, subject: str = "", action: str = "") -> CinematicStyleProfile:
    """Select a distinct cinematic style profile strictly from category and narration cues."""
    cat = (category or "").strip().lower()
    if any(k in cat for k in ("space", "astro", "cosmos", "planet", "orbit")):
        return STYLE_PROFILES["space"]
    if any(k in cat for k in ("eng", "mech", "tech", "machine", "hardware")):
        return STYLE_PROFILES["engineering"]
    if any(k in cat for k in ("sci", "phys", "chem", "bio", "opt", "quantum")):
        return STYLE_PROFILES["science"]
    if any(k in cat for k in ("myst", "biog", "crime", "invest", "noir", "profile")):
        return STYLE_PROFILES["mystery"]
    return STYLE_PROFILES["history"]
