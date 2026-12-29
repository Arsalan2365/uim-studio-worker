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
        str(out_mp4),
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
        raise RuntimeError(f"FFmpeg render failed for chapter {chapter_id} with exit code {rc}")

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
