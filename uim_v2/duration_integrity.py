"""Read-only duration measurement and PASS/WARN/FAIL observability for VintageDossier PRO.

Phase 1 ONLY:
- Pure stdlib, zero external API calls, zero side effects on V1 generation.
- Measures actual pre-mux Charon WAV headers via Python's ``wave`` module.
- Measures rendered MP4 durations via ``ffprobe`` when available.
- Classifies documentary duration integrity using strict thresholds:
    * PASS: |deviation_sec| <= 30.0, all chapters present, |av_drift_sec| <= 1.0
    * WARN: 30.0 < |deviation_sec| <= 60.0, all chapters present, |av_drift_sec| <= 1.0
    * FAIL: |deviation_sec| > 60.0 OR missing chapter(s) OR |av_drift_sec| > 1.0
"""

from __future__ import annotations

import pathlib
import subprocess
import wave
from typing import Any

SCHEMA_VERSION = "uim_duration_report_v1"
PASS_TOLERANCE_SEC = 30.0
WARN_TOLERANCE_SEC = 60.0
AV_DRIFT_TOLERANCE_SEC = 1.0


def measure_wav_duration(wav_path: str | pathlib.Path) -> dict[str, Any]:
    """Read-only WAV header measurement returning exact PCM duration in seconds."""
    p = pathlib.Path(wav_path)
    if not p.exists() or not p.is_file():
        return {
            "ok": False,
            "path": str(p),
            "duration_sec": None,
            "sample_rate": None,
            "channels": None,
            "n_frames": None,
            "sampwidth": None,
            "source": "unavailable",
            "error": "file_not_found",
        }
    try:
        with wave.open(str(p), "rb") as wf:
            n_frames = int(wf.getnframes())
            sample_rate = int(wf.getframerate())
            channels = int(wf.getnchannels())
            sampwidth = int(wf.getsampwidth())
        if sample_rate <= 0:
            return {
                "ok": False,
                "path": str(p),
                "duration_sec": None,
                "sample_rate": sample_rate,
                "channels": channels,
                "n_frames": n_frames,
                "sampwidth": sampwidth,
                "source": "unavailable",
                "error": "invalid_sample_rate",
            }
        dur = round(n_frames / float(sample_rate), 3)
        return {
            "ok": True,
            "path": str(p),
            "duration_sec": dur,
            "sample_rate": sample_rate,
            "channels": channels,
            "n_frames": n_frames,
            "sampwidth": sampwidth,
            "source": "measured_wav",
            "error": "",
        }
    except Exception as exc:
        return {
            "ok": False,
            "path": str(p),
            "duration_sec": None,
            "sample_rate": None,
            "channels": None,
            "n_frames": None,
            "sampwidth": None,
            "source": "unavailable",
            "error": f"wav_read_error:{type(exc).__name__}",
        }


def probe_media_duration(media_path: str | pathlib.Path) -> dict[str, Any]:
    """Read-only ffprobe container duration measurement for MP4/media files."""
    p = pathlib.Path(media_path)
    if not p.exists() or not p.is_file():
        return {
            "ok": False,
            "path": str(p),
            "duration_sec": None,
            "source": "unavailable",
            "error": "file_not_found",
        }
    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(p),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        raw = (proc.stdout or "").strip()
        if proc.returncode != 0 or not raw:
            return {
                "ok": False,
                "path": str(p),
                "duration_sec": None,
                "source": "unavailable",
                "error": (proc.stderr or "ffprobe_empty").strip()[:120],
            }
        dur = round(float(raw), 3)
        return {
            "ok": True,
            "path": str(p),
            "duration_sec": dur,
            "source": "ffprobe_mp4",
            "error": "",
        }
    except Exception as exc:
        return {
            "ok": False,
            "path": str(p),
            "duration_sec": None,
            "source": "unavailable",
            "error": f"ffprobe_error:{type(exc).__name__}",
        }


def classify_duration(
    requested_sec: float,
    narration_sec: float | None,
    video_sec: float | None,
    expected_chapters: int,
    present_chapters: int,
    *,
    pass_tol_sec: float = PASS_TOLERANCE_SEC,
    warn_tol_sec: float = WARN_TOLERANCE_SEC,
    av_drift_tol_sec: float = AV_DRIFT_TOLERANCE_SEC,
) -> dict[str, Any]:
    """Classify duration integrity into distinct PASS / WARN / FAIL statuses.

    Precedence (strictest wins):
      1. Missing chapters -> FAIL
      2. A/V drift |video_sec - narration_sec| > av_drift_tol_sec -> FAIL
      3. |deviation_sec| > warn_tol_sec (60s) -> FAIL
      4. pass_tol_sec (30s) < |deviation_sec| <= warn_tol_sec (60s) -> WARN
      5. Otherwise -> PASS
    """
    req = round(float(requested_sec), 2)
    actual_primary = video_sec if video_sec is not None else narration_sec
    deviation_sec: float | None = None
    deviation_pct: float | None = None
    av_drift_sec: float | None = None
    reasons: list[str] = []

    if actual_primary is not None:
        deviation_sec = round(float(actual_primary) - req, 2)
        if req > 0:
            deviation_pct = round((deviation_sec / req) * 100.0, 2)
    else:
        reasons.append("missing_duration_measurement")

    if video_sec is not None and narration_sec is not None:
        av_drift_sec = round(float(video_sec) - float(narration_sec), 2)

    missing_chapters = max(0, int(expected_chapters) - int(present_chapters))
    is_fail = False
    is_warn = False

    if missing_chapters > 0:
        is_fail = True
        reasons.append(f"missing_chapters:{missing_chapters}")

    if actual_primary is None:
        is_fail = True
    else:
        abs_dev = abs(deviation_sec) if deviation_sec is not None else float("inf")
        if abs_dev > warn_tol_sec:
            is_fail = True
            reasons.append("deviation_exceeds_60s")
        elif abs_dev > pass_tol_sec:
            is_warn = True
            reasons.append("deviation_between_30s_and_60s")

    if av_drift_sec is not None and abs(av_drift_sec) > av_drift_tol_sec:
        is_fail = True
        reasons.append("av_drift_exceeds_1s")

    if is_fail:
        status = "FAIL"
    elif is_warn:
        status = "WARN"
    else:
        status = "PASS"

    return {
        "status": status,
        "requested_sec": req,
        "narration_sec": round(float(narration_sec), 2) if narration_sec is not None else None,
        "video_sec": round(float(video_sec), 2) if video_sec is not None else None,
        "deviation_sec": deviation_sec,
        "deviation_pct": deviation_pct,
        "av_drift_sec": av_drift_sec,
        "expected_chapters": int(expected_chapters),
        "present_chapters": int(present_chapters),
        "missing_chapters": missing_chapters,
        "reasons": reasons,
        "thresholds": {
            "pass_max_abs_sec": pass_tol_sec,
            "warn_max_abs_sec": warn_tol_sec,
            "av_drift_max_abs_sec": av_drift_tol_sec,
        },
    }


def build_chapter_duration_entry(
    *,
    ch_id: str,
    index: int,
    title: str = "",
    word_count: int | None = None,
    script_model: str = "",
    wav_duration_sec: float | None = None,
    clamped_duration_sec: float | None = None,
    total_frames: int | None = None,
    rendered_mp4_sec: float | None = None,
    wav_source: str = "unavailable",
) -> dict[str, Any]:
    """Build a single chapter observability record without mutating pipeline state."""
    wpm: float | None = None
    wpm_source = "unavailable"
    if word_count is not None and word_count > 0 and wav_duration_sec is not None and wav_duration_sec > 0:
        wpm = round(word_count / (wav_duration_sec / 60.0), 1)
        wpm_source = wav_source

    av_drift_sec: float | None = None
    if rendered_mp4_sec is not None and wav_duration_sec is not None:
        av_drift_sec = round(float(rendered_mp4_sec) - float(wav_duration_sec), 2)

    return {
        "id": str(ch_id),
        "index": int(index),
        "title": str(title),
        "word_count": int(word_count) if word_count is not None else None,
        "script_model": str(script_model or ""),
        "wav_duration_sec": round(float(wav_duration_sec), 3) if wav_duration_sec is not None else None,
        "wav_source": str(wav_source),
        "clamped_duration_sec": round(float(clamped_duration_sec), 2) if clamped_duration_sec is not None else None,
        "total_frames": int(total_frames) if total_frames is not None else None,
        "rendered_mp4_sec": round(float(rendered_mp4_sec), 3) if rendered_mp4_sec is not None else None,
        "av_drift_sec": av_drift_sec,
        "wpm": wpm,
        "wpm_source": wpm_source,
    }


def build_duration_report(
    *,
    requested_minutes: float,
    expected_chapters: int,
    chapter_entries: list[dict[str, Any]],
    final_video_sec: float | None = None,
    manifest_total_duration_sec: float | None = None,
    job_id: str = "",
) -> dict[str, Any]:
    """Aggregate chapter WAV measurements + final MP4 probe into duration_report."""
    requested_sec = round(float(requested_minutes) * 60.0, 2)
    measured_wavs = [
        float(c["wav_duration_sec"])
        for c in chapter_entries
        if c.get("wav_duration_sec") is not None and c.get("wav_source") == "measured_wav"
    ]
    all_wavs_measured = (
        len(chapter_entries) > 0 and len(measured_wavs) == len(chapter_entries)
    )
    narration_sec: float | None
    narration_source: str
    if all_wavs_measured:
        narration_sec = round(sum(measured_wavs), 2)
        narration_source = "measured_wav"
    elif measured_wavs:
        narration_sec = round(sum(measured_wavs), 2)
        narration_source = "partial_measured_wav"
    elif manifest_total_duration_sec is not None:
        narration_sec = round(float(manifest_total_duration_sec), 2)
        narration_source = "manifest_estimate"
    else:
        narration_sec = None
        narration_source = "unavailable"

    rendered_chs = [
        float(c["rendered_mp4_sec"])
        for c in chapter_entries
        if c.get("rendered_mp4_sec") is not None
    ]
    present_chapters = len(rendered_chs) if rendered_chs else len(chapter_entries)
    video_sec: float | None = None
    video_source = "unavailable"
    if final_video_sec is not None:
        video_sec = round(float(final_video_sec), 2)
        video_source = "ffprobe_final_mp4"
    elif len(rendered_chs) == expected_chapters and rendered_chs:
        video_sec = round(sum(rendered_chs), 2)
        video_source = "sum_chapter_mp4"

    cls = classify_duration(
        requested_sec=requested_sec,
        narration_sec=narration_sec,
        video_sec=video_sec,
        expected_chapters=expected_chapters,
        present_chapters=present_chapters,
    )

    total_words = sum(
        int(c["word_count"]) for c in chapter_entries if c.get("word_count") is not None
    )
    overall_wpm: float | None = None
    if total_words > 0 and narration_sec is not None and narration_sec > 0:
        overall_wpm = round(total_words / (narration_sec / 60.0), 1)

    return {
        "schema": SCHEMA_VERSION,
        "mode": "observe_only",
        "job_id": str(job_id or ""),
        "status": cls["status"],
        "requested_minutes": float(requested_minutes),
        "requested_sec": cls["requested_sec"],
        "narration_sec": cls["narration_sec"],
        "narration_source": narration_source,
        "is_measured_wav": all_wavs_measured,
        "video_sec": cls["video_sec"],
        "video_source": video_source,
        "manifest_total_duration_sec": (
            round(float(manifest_total_duration_sec), 2)
            if manifest_total_duration_sec is not None
            else None
        ),
        "deviation_sec": cls["deviation_sec"],
        "deviation_pct": cls["deviation_pct"],
        "av_drift_sec": cls["av_drift_sec"],
        "expected_chapters": cls["expected_chapters"],
        "present_chapters": cls["present_chapters"],
        "missing_chapters": cls["missing_chapters"],
        "total_words": total_words if total_words > 0 else None,
        "overall_wpm": overall_wpm,
        "wpm_source": narration_source if overall_wpm is not None else "unavailable",
        "reasons": cls["reasons"],
        "thresholds": cls["thresholds"],
        "chapters": chapter_entries,
    }


def format_duration_log_line(report: dict[str, Any]) -> str:
    """Single-line human-readable telemetry summary for Actions logs."""
    req = report.get("requested_sec")
    nar = report.get("narration_sec")
    vid = report.get("video_sec")
    dev = report.get("deviation_sec")
    drift = report.get("av_drift_sec")
    st = report.get("status", "UNKNOWN")
    src = report.get("narration_source", "unavailable")
    reasons = ",".join(report.get("reasons") or []) or "none"
    return (
        f"[duration_integrity] status={st} req={req}s nar={nar}s({src}) "
        f"vid={vid}s dev={dev}s drift={drift}s "
        f"ch={report.get('present_chapters')}/{report.get('expected_chapters')} "
        f"reasons={reasons}"
    )
