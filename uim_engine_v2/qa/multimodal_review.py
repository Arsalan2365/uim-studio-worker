"""Phase 3.9.2 Optional Multimodal Narration-to-Visual Alignment Review.

Evaluates sampled rendered frames against corresponding narration segments using
only genuinely free-tier vision-capable models through the existing resilient
router policy. Never fakes PASS when API credentials, quota, or vision models
are unavailable — returns an honest HOLD with an explicit reason.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any
import urllib.error
import urllib.request

from ..routing.resilient_router import ResilientModelRouter
from ..routing.specialist_router import (
    FORBIDDEN_PAID_MODELS,
    GEMINI_API_BASE,
    MODEL_REGISTRY,
    USER_AGENT,
)

# Candidate free-tier multimodal models (filtered dynamically against registry & forbidden list)
VISION_CANDIDATE_MODELS: tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
)

REVIEW_CHECKS: tuple[str, ...] = (
    "irrelevant_visuals",
    "narration_visual_mismatch",
    "excessive_image_repetition",
    "unlabeled_reconstructions",
    "unsupported_visual_claims",
)


def _extract_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", text, flags=re.I).replace("```", "").strip()
    start = cleaned.find("{")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(cleaned)):
        if cleaned[i] == "{":
            depth += 1
        elif cleaned[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(cleaned[start : i + 1])
                    return obj if isinstance(obj, dict) else None
                except json.JSONDecodeError:
                    return None
    return None


def sample_frames_for_shots(
    video_path: Path,
    chapters: list[dict[str, Any]],
    out_dir: Path,
    *,
    max_samples: int = 8,
) -> list[dict[str, Any]]:
    """Sample representative JPEG frames paired with each chapter's narration text."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    samples: list[dict[str, Any]] = []

    cursor = 0.0
    for ch in chapters:
        if len(samples) >= max_samples:
            break
        dur = float(ch.get("actual_duration_sec") or ch.get("target_duration_sec") or 0.0)
        mid_ts = max(0.5, cursor + dur * 0.5)
        frame_p = out_dir / f"mm_{ch.get('chapter_id', 'ch')}.jpg"
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{mid_ts:.2f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", "scale=640:360", "-q:v", "6",
                str(frame_p),
            ],
            check=False,
        )
        if proc.returncode == 0 and frame_p.exists() and frame_p.stat().st_size > 0:
            samples.append({
                "chapter_id": ch.get("chapter_id"),
                "timestamp_sec": round(mid_ts, 2),
                "narration_excerpt": str(ch.get("narration") or "")[:400],
                "frame_path": str(frame_p),
            })
        cursor += dur
    return samples


def _eligible_vision_models() -> list[str]:
    eligible: list[str] = []
    for mid in VISION_CANDIDATE_MODELS:
        if mid in FORBIDDEN_PAID_MODELS:
            continue
        spec = MODEL_REGISTRY.get(mid)
        if spec and spec.free_tier_verified:
            eligible.append(mid)
    return eligible


def run_multimodal_alignment_review(
    *,
    video_path: Path,
    chapters: list[dict[str, Any]],
    out_dir: Path,
    enabled: bool = False,
    api_key: str | None = None,
    router: ResilientModelRouter | None = None,
    max_samples: int = 5,
    timeout_sec: int = 45,
) -> dict[str, Any]:
    """Run optional multimodal frame-to-narration alignment review with honest HOLD fallback."""
    if not enabled:
        return {
            "ok": False,
            "status": "HOLD",
            "reason": "multimodal_review_disabled_in_offline_stitch_job",
            "checks": list(REVIEW_CHECKS),
            "samples_evaluated": 0,
            "sampled_timestamps": [],
            "evidence_samples": [],
        }

    key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
    if not key:
        return {
            "ok": False,
            "status": "HOLD",
            "reason": "gemini_api_key_unavailable",
            "checks": list(REVIEW_CHECKS),
            "samples_evaluated": 0,
            "sampled_timestamps": [],
            "evidence_samples": [],
        }

    if router is not None and not router.allow_network_calls:
        return {
            "ok": False,
            "status": "HOLD",
            "reason": "router_network_calls_disabled",
            "checks": list(REVIEW_CHECKS),
            "samples_evaluated": 0,
            "sampled_timestamps": [],
            "evidence_samples": [],
        }

    models = _eligible_vision_models()
    if not models:
        return {
            "ok": False,
            "status": "HOLD",
            "reason": "no_free_tier_vision_model_verified",
            "checks": list(REVIEW_CHECKS),
            "samples_evaluated": 0,
            "sampled_timestamps": [],
            "evidence_samples": [],
        }

    samples = sample_frames_for_shots(Path(video_path), chapters, Path(out_dir) / "_mm_frames", max_samples=max_samples)
    if not samples:
        return {
            "ok": False,
            "status": "HOLD",
            "reason": "no_video_frames_extracted",
            "checks": list(REVIEW_CHECKS),
            "samples_evaluated": 0,
            "sampled_timestamps": [],
            "evidence_samples": [],
        }

    parts: list[dict[str, Any]] = [
        {
            "text": (
                "You are a strict documentary QA reviewer. Evaluate each frame against its "
                "paired narration excerpt. Check for: (1) irrelevant visuals, "
                "(2) narration/visual mismatch, (3) excessive image repetition, "
                "(4) unlabeled reconstructions, and (5) unsupported visual claims. "
                "Return ONLY valid JSON: "
                "{\"alignment_score\": 0.0-1.0, \"findings\": [{\"chapter_id\": \"...\", "
                "\"issue_type\": \"...\", \"severity\": \"low|medium|high\", \"detail\": \"...\"}], "
                "\"summary\": \"...\"}"
            )
        }
    ]
    for s in samples:
        raw_jpg = Path(s["frame_path"]).read_bytes()
        parts.append({"text": f"Chapter {s['chapter_id']} @ {s['timestamp_sec']}s narration: {s['narration_excerpt']}"})
        parts.append({
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(raw_jpg).decode("ascii"),
            }
        })

    payload = json.dumps({
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 1024},
    }).encode("utf-8")

    errors: list[str] = []
    for mid in models:
        url = f"{GEMINI_API_BASE}/models/{mid}:generateContent"
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
                "x-goog-api-key": key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            errors.append(f"{mid}:http_{exc.code}")
            continue
        except Exception as exc:
            errors.append(f"{mid}:{type(exc).__name__}")
            continue

        candidates = body.get("candidates") or []
        text = ""
        if candidates:
            c_parts = (candidates[0].get("content") or {}).get("parts") or []
            text = "\n".join(str(p.get("text", "")) for p in c_parts if p.get("text"))
        parsed = _extract_json(text)
        if not parsed or "alignment_score" not in parsed:
            errors.append(f"{mid}:invalid_json")
            continue

        try:
            score = max(0.0, min(1.0, float(parsed["alignment_score"])))
        except (TypeError, ValueError):
            errors.append(f"{mid}:invalid_score")
            continue

        findings = parsed.get("findings") if isinstance(parsed.get("findings"), list) else []
        return {
            "ok": True,
            "status": "PASS" if score >= 0.75 else "HOLD",
            "model_id": mid,
            "alignment_score": round(score, 3),
            "findings": findings,
            "summary": str(parsed.get("summary") or ""),
            "checks": list(REVIEW_CHECKS),
            "samples_evaluated": len(samples),
            "sampled_timestamps": [s["timestamp_sec"] for s in samples],
            "evidence_samples": [{"chapter_id": s["chapter_id"], "timestamp_sec": s["timestamp_sec"]} for s in samples],
        }

    return {
        "ok": False,
        "status": "HOLD",
        "reason": "all_vision_models_failed:" + ",".join(errors),
        "checks": list(REVIEW_CHECKS),
        "samples_evaluated": len(samples),
            "sampled_timestamps": [s["timestamp_sec"] for s in samples],
            "evidence_samples": [{"chapter_id": s["chapter_id"], "timestamp_sec": s["timestamp_sec"]} for s in samples],
    }
