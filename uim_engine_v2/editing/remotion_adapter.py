"""Strict translator from beta_scene_manifest.json (v1) to ShotPlayer.tsx (uim_scene_graph_v2).

Resolves the exact schema mismatch identified during direct inspection of ShotPlayer.tsx:
  - Beta manifest uses schema='uim.beta_scene_manifest.v1' with compact archetypes
    ('historical_environment', 'architectural_cutaway', 'scientific_diagram', etc.).
  - ShotPlayer.tsx requires schema='uim_scene_graph_v2' with its 11-value VisualArchetype
    union, VisualDNAStyle, camera/transition objects, evidence_refs, and continuity anchors.
"""

from __future__ import annotations

from typing import Any

SHOT_PLAYER_SCHEMA = "uim_scene_graph_v2"

ARCHETYPE_TO_REMOTION: dict[str, tuple[str, str]] = {
    "historical_environment": ("historical_environment_reconstruction", "cinematic_environment"),
    "kinetic_thesis": ("kinetic_thesis", "editorial_documentary"),
    "geographic_theater": ("geographic_theater", "bespoke_motion_graphics"),
    "architectural_cutaway": ("mechanical_cutaway", "bespoke_motion_graphics"),
    "archival_document": ("archival_hero_image", "editorial_documentary"),
    "scientific_diagram": ("scientific_simulation", "bespoke_motion_graphics"),
}

# Exact archetypes currently rendered by ShotPlayer.tsx (all others would render blank frames).
SUPPORTED_SHOT_PLAYER_ARCHETYPES = frozenset(
    {
        "historical_environment_reconstruction",
        "kinetic_thesis",
        "geographic_theater",
    }
)

UNSUPPORTED_SHOT_PLAYER_ARCHETYPES = frozenset(
    {
        "archival_hero_image",
        "mechanical_cutaway",
        "data_visualization",
        "tactical_flow",
        "evidence_comparison",
        "animated_timeline",
        "cinematic_montage",
        "scientific_simulation",
    }
)

VALID_REMOTION_ARCHETYPES = frozenset(
    {
        "historical_environment_reconstruction",
        "kinetic_thesis",
        "geographic_theater",
        "archival_hero_image",
        "mechanical_cutaway",
        "data_visualization",
        "tactical_flow",
        "evidence_comparison",
        "animated_timeline",
        "cinematic_montage",
        "scientific_simulation",
    }
)


def translate_beta_manifest_to_remotion(
    beta_manifest: dict[str, Any],
    *,
    fps: int = 24,
    aspect_ratio: str = "16:9",
    asset_url_map: dict[str, list[dict[str, Any]]] | None = None,
    require_assets: bool = False,
    audio_src: str | None = None,
    strict_shot_player: bool = False,
) -> dict[str, Any]:
    """Translate a beta_scene_manifest.v1 dict into ShotPlayer.tsx's exact V2SceneGraphSpec."""
    if beta_manifest.get("schema") != "uim.beta_scene_manifest.v1":
        raise ValueError(f"Unsupported beta manifest schema: {beta_manifest.get('schema')!r}")
    if aspect_ratio not in ("16:9", "9:16"):
        raise ValueError(f"Invalid aspect_ratio: {aspect_ratio!r}")
    if fps <= 0:
        raise ValueError(f"fps must be positive, got {fps}")

    palette = beta_manifest.get("palette", {})
    accent = str(palette.get("accent", "#D4A359"))
    asset_lookup = asset_url_map or {}

    remotion_scenes: list[dict[str, Any]] = []
    for idx, sc in enumerate(beta_manifest.get("scenes", [])):
        sid = str(sc["scene_id"])
        raw_arch = str(sc.get("archetype", "historical_environment"))
        if raw_arch in ARCHETYPE_TO_REMOTION:
            rem_arch, rem_dna = ARCHETYPE_TO_REMOTION[raw_arch]
        elif raw_arch in VALID_REMOTION_ARCHETYPES:
            rem_arch, rem_dna = raw_arch, "editorial_documentary"
        else:
            raise ValueError(f"Unmapped archetype '{raw_arch}' in scene '{sid}'")

        assets = asset_lookup.get(sid, [])
        if strict_shot_player and rem_arch not in SUPPORTED_SHOT_PLAYER_ARCHETYPES:
            raise ValueError(
                f"Scene '{sid}' archetype '{rem_arch}' is not implemented in ShotPlayer.tsx; "
                "refusing to emit a blank scene."
            )
        if require_assets and not assets:
            raise ValueError(f"Missing Remotion asset references for scene '{sid}'")

        tr = sc.get("treatment", {})
        badge = str(sc.get("evidence_badge", "")).strip()
        if not badge:
            raise ValueError(f"Scene '{sid}' is missing required evidence_badge")

        start_sec = float(sc["start_sec"])
        end_sec = float(sc["end_sec"])
        dur_sec = float(sc["duration_sec"])
        if dur_sec <= 0:
            raise ValueError(f"Scene '{sid}' duration_sec must be > 0, got {dur_sec}")

        remotion_scenes.append(
            {
                "scene_id": sid,
                "narrative_position": idx,
                "narration_segment": str(sc.get("narration_text", "")),
                "start_sec": round(start_sec, 3),
                "end_sec": round(end_sec, 3),
                "estimated_duration_sec": round(dur_sec, 3),
                "duration_in_frames": int(round(dur_sec * fps)),
                "narrative_purpose": raw_arch,
                "visual_concept": f"{tr.get('layout', 'default')} / {tr.get('graphic_treatment', 'default')}",
                "visual_archetype": rem_arch,
                "visual_dna": rem_dna,
                "asset_requirements": assets
                or [
                    {
                        "kind": "plate_or_graphic",
                        "query": sid,
                        "is_synthetic": "SYNTHETIC" in badge.upper() or "PROCEDURAL" in badge.upper(),
                        "presented_as_authentic_archival": False,
                        "source_label": badge,
                    }
                ],
                "camera": {
                    "movement": str(tr.get("camera_move", "slow_dolly_in_parallax")),
                    "framing": str(tr.get("layout", "full_bleed_widescreen")),
                    "fps": fps,
                },
                "transition": {
                    "type": str(tr.get("transition", "soft_cross_dissolve")),
                    "duration_sec": 0.65,
                },
                "evidence_refs": [
                    {
                        "title": badge,
                        "source_type": "synthetic_disclosure"
                        if ("SYNTHETIC" in badge.upper() or "PROCEDURAL" in badge.upper())
                        else "archival_reference",
                    }
                ],
                "continuity": {
                    "palette_anchor": accent,
                    "audio_bed": str(tr.get("audio_cue", "warm_archival_drone")),
                },
                "captions": sc.get("beats", []),
            }
        )

    total_sec = float(beta_manifest.get("total_duration_sec", 0.0))
    return {
        "schema": SHOT_PLAYER_SCHEMA,
        "project_id": str(beta_manifest["video_id"]),
        "topic": str(beta_manifest["title"]),
        "niche": str(beta_manifest["niche"]),
        "aspect_ratio": aspect_ratio,
        "fps": fps,
        "total_duration_sec": round(total_sec, 3),
        "total_duration_in_frames": int(round(total_sec * fps)),
        "audio_src": audio_src,
        "scenes": remotion_scenes,
    }
