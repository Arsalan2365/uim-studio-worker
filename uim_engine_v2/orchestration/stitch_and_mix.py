"""Phase 3.9.2 Stitch, Procedural Ambient Audio Mix, Contact Sheet & Strict QA.

Assembles all independently rendered chapter MP4 artifacts:
1. Verifies every chapter artifact SHA-256 against its `chapter_<id>_qa.json`.
2. Concatenates chapters cleanly into a single CFR master video.
3. Synthesizes a procedural mood-mapped ambient music bed (₹0, zero copyright risk)
   and mixes it under narration using FFmpeg `sidechaincompress` ducking, 2-pass
   `loudnorm` into PCM, and an AAC-aware true-peak correction loop verified via
   independent decoded EBU R128 (`ebur128=peak=true`) measurement.
4. Runs `freeze_analyzer`, A/V drift verification, `viewer_experience` 10-question
   evaluation (including universal repetition auditing and optional multimodal
   narration-to-visual alignment review), builds a 4x3 visual contact sheet,
   and enforces `--strict-qa`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from PIL import Image, ImageDraw

from ..audio.audio_pipeline import generate_ambient_bed_wav, mix_narration_and_music
from ..qa.freeze_analyzer import measure_motion_and_freezes
from ..qa.multimodal_review import run_multimodal_alignment_review
from ..qa.viewer_experience import audit_visual_repetition, evaluate_viewer_experience


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _probe_streams(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,duration",
            "-of", "json", str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    res: dict[str, Any] = {"has_video": False, "has_audio": False}
    for s in data.get("streams") or []:
        if s.get("codec_type") == "video":
            res["has_video"] = True
            res["video_codec"] = s.get("codec_name")
            res["width"] = s.get("width")
            res["height"] = s.get("height")
            res["fps"] = s.get("r_frame_rate")
            res["video_dur"] = float(s.get("duration") or 0.0)
        elif s.get("codec_type") == "audio":
            res["has_audio"] = True
            res["audio_codec"] = s.get("codec_name")
            res["audio_dur"] = float(s.get("duration") or 0.0)
    if res.get("has_video") and res.get("has_audio"):
        res["av_drift_sec"] = round(abs(res["video_dur"] - res["audio_dur"]), 4)
    return res


def _build_contact_sheet(video_path: Path, out_jpg: Path, duration_sec: float, *, cols: int = 4, rows: int = 3) -> Path:
    n = cols * rows
    tile_w, tile_h = 480, 270
    sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (8, 11, 16))
    draw = ImageDraw.Draw(sheet)
    tmp_dir = out_jpg.parent / "_sheet_frames"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        ts = max(0.2, min(duration_sec - 0.3, (i + 0.5) * (duration_sec / n)))
        frame_p = tmp_dir / f"f_{i:02d}.jpg"
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{ts:.2f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", f"scale={tile_w}:{tile_h}", str(frame_p),
            ],
            check=False,
        )
        if frame_p.exists():
            with Image.open(frame_p) as im:
                x = (i % cols) * tile_w
                y = (i // cols) * tile_h
                sheet.paste(im.convert("RGB"), (x, y))
                draw.rectangle([x + 6, y + 6, x + 82, y + 26], fill=(0, 0, 0))
                draw.text((x + 12, y + 9), f"{ts:5.1f}s", fill=(245, 198, 92))
            frame_p.unlink(missing_ok=True)
    try:
        tmp_dir.rmdir()
    except OSError:
        pass
    sheet.save(out_jpg, quality=92)
    return out_jpg


def stitch_mix_and_qa(
    *,
    plan_dir: Path,
    chapters_dir: Path,
    out_dir: Path,
    strict_qa: bool = False,
    enable_multimodal_review: bool = False,
) -> dict[str, Any]:
    plan_dir = Path(plan_dir)
    chapters_dir = Path(chapters_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    plan = json.loads((plan_dir / "canonical_episode_plan.json").read_text(encoding="utf-8"))
    chapters = plan["chapters"]

    concat_lines: list[str] = []
    chapter_moods: list[tuple[float, float, str]] = []
    cursor = 0.0
    chapter_verifications: list[dict[str, Any]] = []

    for ch in chapters:
        cid = ch["chapter_id"]
        mp4 = chapters_dir / f"{cid}.mp4"
        qa_p = chapters_dir / f"{cid}_qa.json"
        if not mp4.exists():
            raise FileNotFoundError(f"Missing rendered chapter MP4: {mp4}")
        if not qa_p.exists():
            raise FileNotFoundError(f"Missing chapter QA receipt: {qa_p}")
        ch_qa = json.loads(qa_p.read_text(encoding="utf-8"))
        actual_sha = _sha256_file(mp4)
        if ch_qa.get("mp4_sha256") != actual_sha:
            raise RuntimeError(f"Chapter {cid} SHA-256 mismatch!")
        dur = float((ch_qa.get("streams") or {}).get("video_dur") or ch.get("actual_duration_sec") or 0.0)
        chapter_moods.append((cursor, cursor + dur, str(ch.get("mood", "investigation"))))
        cursor += dur
        concat_lines.append(f"file '{mp4.resolve()}'")
        chapter_verifications.append({"chapter_id": cid, "sha256": actual_sha, "dur": dur, "verified": True})

    concat_txt = out_dir / "concat_list.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    stitched_raw = out_dir / "_stitched_narration_only.mp4"
    mkv_tmp = stitched_raw.with_suffix(".mkv")
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:v", "copy",
            "-af", "aresample=async=1:first_pts=0",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
            str(mkv_tmp),
        ],
        check=True,
    )
    mkv_info = _probe_streams(mkv_tmp)
    common_end = min(float(mkv_info.get("video_dur") or cursor), float(mkv_info.get("audio_dur") or cursor))
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(mkv_tmp),
            "-t", f"{common_end:.3f}",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(stitched_raw),
        ],
        check=True,
    )
    mkv_tmp.unlink(missing_ok=True)

    stitched_info = _probe_streams(stitched_raw)
    total_dur = float(stitched_info.get("video_dur") or cursor)

    # Procedural ambient music bed + sidechain ducking + AAC-aware loudnorm loop
    music_wav = out_dir / "ambient_score.wav"
    generate_ambient_bed_wav(music_wav, duration_sec=total_dur + 2.0, chapter_moods=chapter_moods)

    master_mp4 = out_dir / "master_1080p_24fps.mp4"
    audio_qa = mix_narration_and_music(
        video_in=stitched_raw,
        music_wav=music_wav,
        video_out=master_mp4,
    )
    stitched_raw.unlink(missing_ok=True)

    master_info = _probe_streams(master_mp4)
    freeze_report = measure_motion_and_freezes(master_mp4, sample_fps=2.0)

    # Flatten all shots from canonical plan for Viewer Experience QA & repetition audit
    all_shots = [s for ch in chapters for s in (ch.get("shots") or [])]
    repetition_report = audit_visual_repetition(all_shots)

    mm_review = run_multimodal_alignment_review(
        video_path=master_mp4,
        chapters=chapters,
        out_dir=out_dir,
        enabled=enable_multimodal_review,
    )

    vx_report = evaluate_viewer_experience(
        plan_shots=all_shots,
        asset_isolation_report=plan.get("asset_isolation"),
        freeze_report=freeze_report,
        truncation_findings=[],
        evidence_count=int(plan.get("evidence_count", 0)),
        multimodal_review=mm_review,
        repetition_report=repetition_report,
    )

    contact_jpg = _build_contact_sheet(master_mp4, out_dir / "contact_sheet_4x3.jpg", float(master_info.get("video_dur") or total_dur))

    av_drift = float(master_info.get("av_drift_sec", 99.0))
    target_dur = float(plan.get("target_duration_sec", total_dur))
    actual_dur = float(master_info.get("video_dur") or total_dur)
    dur_drift_pct = round(((actual_dur - target_dur) / max(1.0, target_dur)) * 100.0, 2)

    critical_failures: list[str] = []
    if not (master_info.get("has_video") and master_info.get("has_audio")):
        critical_failures.append("missing_video_or_audio_stream")
    if av_drift >= 0.05:
        critical_failures.append(f"av_drift_exceeds_0.05s:{av_drift}")
    if int(freeze_report.get("true_freeze_segments", 0)) > 0:
        critical_failures.append(f"true_freeze_segments:{freeze_report.get('true_freeze_segments')}")
    if not bool((plan.get("asset_isolation") or {}).get("isolated", False)):
        critical_failures.append("asset_isolation_violation")
    if not bool(audio_qa.get("final_audio_pass", False)):
        critical_failures.append("audio_loudness_out_of_spec")

    final_qa = {
        "schema_version": "phase3.9.2.final_qa.v1",
        "topic": plan["topic"],
        "category": plan["category"],
        "master_mp4": master_mp4.name,
        "master_bytes": master_mp4.stat().st_size,
        "master_sha256": _sha256_file(master_mp4),
        "streams": master_info,
        "duration_accuracy": {
            "target_sec": target_dur,
            "actual_sec": round(actual_dur, 3),
            "drift_pct": dur_drift_pct,
            "within_preferred_5pct": abs(dur_drift_pct) <= 5.0,
            "within_max_10pct": abs(dur_drift_pct) <= 10.0,
        },
        "chapter_verifications": chapter_verifications,
        "audio_qa": audio_qa,
        "freeze_report": freeze_report,
        "multimodal_review": mm_review,
        "repetition_audit": repetition_report,
        "viewer_experience": vx_report,
        "contact_sheet": contact_jpg.name,
        "critical_failures": critical_failures,
        "overall_status": "FAIL" if critical_failures else ("HOLD" if vx_report["counts"]["HOLD"] > 0 else "PASS"),
    }

    (out_dir / "final_qa_report.json").write_text(json.dumps(final_qa, indent=2), encoding="utf-8")
    manifest_lines = [
        f"{_sha256_file(p)}  {p.name}"
        for p in sorted(out_dir.iterdir())
        if p.is_file() and p.name != "sha256_manifest.txt"
    ]
    (out_dir / "sha256_manifest.txt").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")

    if strict_qa and critical_failures:
        print(f"STRICT QA FAILED: {critical_failures}", file=sys.stderr)
    return final_qa


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phase 3.9.2 stitch, mix, and strict QA orchestrator.")
    ap.add_argument("--plan-dir", required=True)
    ap.add_argument("--chapters-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--strict-qa", action="store_true")
    ap.add_argument("--enable-multimodal-review", action="store_true")
    args = ap.parse_args(argv)

    qa = stitch_mix_and_qa(
        plan_dir=Path(args.plan_dir),
        chapters_dir=Path(args.chapters_dir),
        out_dir=Path(args.out_dir),
        strict_qa=args.strict_qa,
        enable_multimodal_review=args.enable_multimodal_review,
    )
    aq = qa["audio_qa"]
    print(json.dumps({
        "overall_status": qa["overall_status"],
        "critical_failures": qa["critical_failures"],
        "av_drift_sec": qa["streams"].get("av_drift_sec"),
        "measured_integrated_lufs": aq.get("measured_integrated_lufs"),
        "measured_true_peak_dbtp": aq.get("measured_true_peak_dbtp"),
        "pre_encode_true_peak_dbtp": aq.get("pre_encode_true_peak_dbtp"),
        "delivery_true_peak_limit_dbtp": aq.get("delivery_true_peak_limit_dbtp"),
        "final_audio_pass": aq.get("final_audio_pass"),
        "true_freeze_segments": qa["freeze_report"].get("true_freeze_segments"),
        "viewer_experience_counts": qa["viewer_experience"]["counts"],
    }, indent=2))
    if args.strict_qa and qa["critical_failures"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
