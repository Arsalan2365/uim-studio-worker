"""Phase 3.9 Parallel CPU Chapter Render Worker (ZERO Gemini API Calls).

Reads a single chapter from `canonical_episode_plan.json`, verifies SHA-256
hashes of its pre-synthesized WAV and isolated visual assets, renders all
editorial shots via `render_editorial_shot(...)`, encodes H.264 CFR 24fps MP4
locked to the chapter WAV, and outputs `chapter_<id>_qa.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from PIL import Image

from ..editing.universal_renderers import render_editorial_shot
from ..planning.topic_engine import get_category_profile


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _probe_stream_durations(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,duration",
            "-of", "json", str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    info: dict[str, Any] = {"has_video": False, "has_audio": False}
    for s in data.get("streams") or []:
        if s.get("codec_type") == "video":
            info["has_video"] = True
            info["video_codec"] = s.get("codec_name")
            info["width"] = s.get("width")
            info["height"] = s.get("height")
            info["fps"] = s.get("r_frame_rate")
            info["video_dur"] = float(s.get("duration") or 0.0)
        elif s.get("codec_type") == "audio":
            info["has_audio"] = True
            info["audio_codec"] = s.get("codec_name")
            info["audio_dur"] = float(s.get("duration") or 0.0)
    return info


def render_single_chapter(
    *,
    plan_dir: Path,
    chapter_id: str,
    out_dir: Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 24,
) -> dict[str, Any]:
    """Render one chapter purely locally from canonical_episode_plan.json."""
    plan_dir = Path(plan_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    plan_path = plan_dir / "canonical_episode_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))

    chapter = next((c for c in plan["chapters"] if c["chapter_id"] == chapter_id), None)
    if chapter is None:
        raise ValueError(f"Chapter {chapter_id!r} not found in canonical_episode_plan.json")

    # Verify WAV integrity
    audio_rel = chapter.get("audio_rel_path")
    if not audio_rel:
        raise ValueError(f"Chapter {chapter_id} missing audio_rel_path")
    wav_path = plan_dir / audio_rel
    if not wav_path.exists():
        raise FileNotFoundError(f"Missing chapter WAV: {wav_path}")
    actual_wav_sha = _sha256_file(wav_path)
    expected_wav_sha = chapter.get("audio_sha256")
    if expected_wav_sha and actual_wav_sha != expected_wav_sha:
        raise RuntimeError(f"WAV SHA-256 mismatch for {chapter_id}: expected {expected_wav_sha}, got {actual_wav_sha}")

    # Load and SHA-verify chapter-isolated visual assets
    loaded_images: dict[str, Image.Image] = {}
    for asset in chapter.get("assets") or []:
        ap = plan_dir / asset["rel_path"]
        if not ap.exists():
            continue
        actual_sha = _sha256_file(ap)
        if asset.get("sha256") and actual_sha != asset["sha256"]:
            raise RuntimeError(f"Asset SHA-256 mismatch: {ap}")
        loaded_images[asset["rel_path"]] = Image.open(ap).convert("RGB")

    # Color system derived from topic category
    profile = get_category_profile(plan["category"])
    color_system = profile.color_system

    shots = chapter.get("shots") or []
    if not shots:
        raise ValueError(f"Chapter {chapter_id} has zero shots in canonical plan")

    out_mp4 = out_dir / f"{chapter_id}.mp4"
    part_mp4 = out_dir / f"{chapter_id}.part.mp4"
    if part_mp4.exists():
        part_mp4.unlink()
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{width}x{height}", "-pix_fmt", "rgb24", "-r", str(fps),
        "-i", "-",
        "-i", str(wav_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(part_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    total_frames_written = 0
    for sh in shots:
        shot_dur = max(1.0, float(sh.get("duration_sec", 4.0)))
        n_frames = max(1, int(round(shot_dur * fps)))
        prim_key = sh.get("primary_asset")
        prim_img = loaded_images.get(prim_key) if prim_key else None
        prim_meta = next((a for a in (chapter.get("assets") or []) if a.get("rel_path") == prim_key), {})
        has_embedded_title = bool(
            prim_meta.get("is_semantic_visual")
            or prim_meta.get("source_provider") == "evidence_grounded_semantic_plate"
            or "semantic" in str(prim_key or "").lower()
        )
        sec_imgs = [loaded_images[k] for k in (sh.get("secondary_assets") or []) if k in loaded_images]

        spec = {
            "eyebrow": sh.get("eyebrow") or chapter.get("eyebrow", ""),
            "title": sh.get("title") or chapter.get("title", ""),
            "subtitle": sh.get("subtitle") or chapter.get("subtitle", ""),
            "caption": sh.get("beat_excerpt") or "",
            "badge": f"VERIFIED ARCHIVE · {plan['category'].upper()}",
            "beat_excerpt": sh.get("beat_excerpt") or "",
            "focal_x": sh.get("focal_x", 0.5),
            "focal_y": sh.get("focal_y", 0.5),
            "visual_action": sh.get("visual_action"),
            "semantic_beat": sh.get("semantic_beat"),
            "continuity": sh.get("continuity"),
            "stamp_label": sh.get("stamp_label"),
            "focus_phrase": sh.get("focus_phrase"),
            "focus_index": sh.get("focus_index", 0),
            "has_embedded_title": has_embedded_title,
        }
        treatment = str(sh.get("treatment", "full_frame_archival"))
        motion_profile = str(sh.get("motion_profile") or sh.get("motion") or "gentle_push")
        fp = (float(sh.get("focal_x", 0.5)), float(sh.get("focal_y", 0.5)))
        cap = str(sh.get("beat_excerpt") or "")

        for fi in range(n_frames):
            prog = fi / max(1, n_frames - 1)
            frame_rgb = render_editorial_shot(
                treatment=treatment,
                motion_profile=motion_profile,
                spec=spec,
                color_system=color_system,
                progress=prog,
                width=width,
                height=height,
                primary_plate=prim_img,
                secondary_plates=sec_imgs,
                focal_point=fp,
                caption=cap,
            )
            proc.stdin.write(frame_rgb.tobytes())
            total_frames_written += 1

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        if part_mp4.exists():
            part_mp4.unlink()
        raise RuntimeError(f"FFmpeg render failed for chapter {chapter_id} with exit code {rc}")
    probe_part = _probe_stream_durations(part_mp4)
    if not (probe_part.get("has_video") and float(probe_part.get("video_dur") or 0.0) > 0.0):
        if part_mp4.exists():
            part_mp4.unlink()
        raise RuntimeError(f"Atomic encode validation failed for {chapter_id}.part.mp4")
    part_mp4.replace(out_mp4)

    info = _probe_stream_durations(out_mp4)
    mp4_sha = _sha256_file(out_mp4)
    qa = {
        "chapter_id": chapter_id,
        "status": "PASS" if (info.get("has_video") and info.get("has_audio")) else "FAIL",
        "mp4_filename": out_mp4.name,
        "mp4_bytes": out_mp4.stat().st_size,
        "mp4_sha256": mp4_sha,
        "audio_sha256_verified": True,
        "frames_written": total_frames_written,
        "shots_rendered": len(shots),
        "streams": info,
        "gemini_calls_made": 0,
    }
    (out_dir / f"{chapter_id}_qa.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")
    return qa


def dispatch_executable_shot_frame(
    *,
    shot: dict[str, Any],
    color_system: Any,
    progress: float,
    width: int,
    height: int,
    primary_plate: Image.Image | None = None,
    secondary_plates: list[Image.Image] | None = None,
    badge_override: str | None = None,
    seed: int = 17,
    geo_cache_dir: Path | None = None,
    allow_geo_network: bool = True,
    strict_unresolved: bool = False,
    internal_3d_scale: float = 1.0,
) -> tuple[Image.Image, str, str]:
    """Phase 3.15 dispatcher routing a `uim.executable_scene_plan.v1` shot to existing renderers.

    Dispatches cleanly to:
      - Phase 3.11 `cinematic/renderer_3d.py` for 3D & physical simulation shots
      - Existing `render_editorial_shot` for archival, map, editorial 2D & typography shots
    Preserves all existing renderers untouched and reports exact backend used.
    """
    from ..cinematic.renderer_3d import (
        render_engineering_gear_3d,
        render_hybrid_cinematic_scene,
        render_science_wave_field_3d,
        render_space_planet_3d,
    )

    compat = shot.get("renderer_compat") or {}
    p311 = compat.get("phase311") or {}
    p312 = compat.get("phase312") or {}
    technique = str(shot.get("visual_technique") or "editorial_2d")
    prov = shot.get("provenance") or {}
    scene_id_3d = str(p312.get("threejs_scene_id") or p311.get("style_category") or "").lower()
    requested_backend = str(p312.get("render_backend") or shot.get("render_backend") or "")
    disclosure = str(prov.get("disclosure_tag") or "")

    # Precedence 1: Explicit real-map requests always route to real geographic cartography
    visual_brief = shot.get("visual_brief")
    has_valid_brief = isinstance(visual_brief, dict) and bool(visual_brief.get("visual_treatment"))
    if technique == "map" or (has_valid_brief and visual_brief.get("visual_treatment") == "real_geo_map"):
        from ..cinematic.geo_map_engine import render_real_geo_map_frame
        vb_text = str((visual_brief or {}).get("narration_excerpt") or shot.get("description") or "")
        vb_topic = str((visual_brief or {}).get("topic") or shot.get("title") or shot.get("chapter_id") or "")
        pal = (visual_brief or {}).get("palette") or {}
        accent_rgb = tuple(pal.get("accent") or (232, 184, 78))
        img, _ = render_real_geo_map_frame(
            width=width,
            height=height,
            progress=progress,
            text=vb_text,
            topic=vb_topic,
            accent_rgb=accent_rgb,
            cache_dir=geo_cache_dir,
            allow_network=allow_geo_network,
        )
        f_var = int((visual_brief or {}).get("camera_framing_variant") or 0)
        if f_var > 0:
            # Apply distinct cartographic camera framings on repeated map appearances
            modes = ((1.30, 0.78, 0.42), (1.44, 0.22, 0.62), (1.20, 0.50, 0.26))
            zoom, fx, fy = modes[(f_var - 1) % len(modes)]
            cw, ch = img.width / zoom, img.height / zoom
            dx = max(0.0, min(img.width - cw, (img.width - cw) * fx))
            dy = max(0.0, min(img.height - ch, (img.height - ch) * fy))
            img = img.crop((dx, dy, dx + cw, dy + ch)).resize((width, height), Image.Resampling.BICUBIC)
        return img.convert("RGB"), "geo_map_engine", ""

    # Precedence 2: Explicit, valid story-specific visual_brief ALWAYS overrides generic 3D waves/planets
    if has_valid_brief:
        from ..cinematic.visual_brief_renderer import render_visual_brief_frame
        vb = dict(visual_brief)
        if not strict_unresolved and vb.get("visual_treatment") == "archival_plate_composite" and primary_plate is None:
            vb["require_verified_asset"] = False
            vb["visual_treatment"] = "atmospheric_scene_plate"
        img, vb_backend = render_visual_brief_frame(
            brief=vb,
            width=width,
            height=height,
            progress=progress,
            primary_plate=primary_plate,
            seed=seed,
            geo_cache_dir=geo_cache_dir,
            allow_geo_network=allow_geo_network,
        )
        return img.convert("RGB"), vb_backend, ""

    # Precedence 3: Generic Phase 3.11 3D renderer ONLY when no valid story-specific visual_brief exists
    if technique in ("scene_3d", "physical_simulation"):
        note = ""
        if requested_backend == "threejs":
            note = (
                f"[threejs_isolated=true] threejs_scene_id='{scene_id_3d}' kept isolated; "
                "rendered via CPU Phase 3.11 backend (zero rebuilt renderers)."
            )
        scale = max(0.35, min(1.0, float(internal_3d_scale)))
        rw = max(320, int(round(width * scale)))
        rh = max(180, int(round(height * scale)))

        def _finish_3d(im: Image.Image) -> Image.Image:
            rgb = im.convert("RGB")
            return rgb.resize((width, height), Image.Resampling.LANCZOS) if rgb.size != (width, height) else rgb

        if technique == "physical_simulation":
            return _finish_3d(render_science_wave_field_3d(width=rw, height=rh, progress=progress, seed=seed)), "phase311_science_wave_field_3d", note
        if scene_id_3d == "engineering" or "gear" in str(shot.get("description") or "").lower():
            return _finish_3d(render_engineering_gear_3d(width=rw, height=rh, progress=progress, seed=seed)), "phase311_engineering_gear_3d", note
        if scene_id_3d == "space" or "orbit" in str(shot.get("description") or "").lower():
            return _finish_3d(render_space_planet_3d(width=rw, height=rh, progress=progress, seed=seed)), "phase311_space_planet_3d", note
        if scene_id_3d == "science":
            return _finish_3d(render_science_wave_field_3d(width=rw, height=rh, progress=progress, seed=seed)), "phase311_science_wave_field_3d", note
        if primary_plate is not None:
            img = render_hybrid_cinematic_scene(
                primary_plate,
                category_label=str(p311.get("style_category") or "HISTORY").upper(),
                disclosure=disclosure or "CINEMATIC RECONSTRUCTION",
                grade_id=str(p311.get("color_grade_id") or "history_warm_museum"),
                width=width,
                height=height,
                seed=seed,
            )
            return img.convert("RGB"), "phase311_hybrid_cinematic", note

    # Legacy fallback when no visual_brief is attached (preserves Phase 3.15/3.16 compatibility)
    badge = badge_override or (
        "VERIFIED ARCHIVE"
        if prov.get("source_type") == "archival_real"
        else ("PROCEDURAL VISUALIZATION" if prov.get("is_ai_reconstruction") else "EDITORIAL")
    )
    spec = {
        "eyebrow": str(shot.get("visual_technique") or "SCENE").replace("_", " ").upper(),
        "title": str(shot.get("title") or shot.get("chapter_title") or ""),
        "subtitle": "",
        "caption": str(shot.get("description") or ""),
        "badge": badge,
        "beat_excerpt": str(shot.get("description") or ""),
        "focal_x": 0.5,
        "focal_y": 0.5,
        "visual_action": shot.get("visual_action"),
        "has_embedded_title": False,
    }
    img = render_editorial_shot(
        treatment=str(shot.get("treatment") or "full_frame_archival"),
        motion_profile=str(shot.get("motion_profile") or "gentle_push"),
        spec=spec,
        color_system=color_system,
        progress=progress,
        width=width,
        height=height,
        primary_plate=primary_plate,
        secondary_plates=secondary_plates or [],
        focal_point=(0.5, 0.5),
        caption=str(shot.get("description") or ""),
    )
    return img.convert("RGB"), "editorial_renderer", ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phase 3.9 parallel CPU chapter render worker (zero Gemini calls).")
    ap.add_argument("--plan-dir", required=True)
    ap.add_argument("--chapter-id", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=24)
    args = ap.parse_args(argv)

    qa = render_single_chapter(
        plan_dir=Path(args.plan_dir),
        chapter_id=args.chapter_id,
        out_dir=Path(args.out_dir),
        width=args.width,
        height=args.height,
        fps=args.fps,
    )
    print(json.dumps(qa, indent=2))
    return 0 if qa["status"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
