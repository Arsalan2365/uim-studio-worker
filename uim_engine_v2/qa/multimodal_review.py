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

# Candidate free-tier multimodal models (filtered dynamically against live model-list, registry & forbidden list)
VISION_CANDIDATE_MODELS: tuple[str, ...] = (
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3-flash-preview",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-helium",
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
    max_samples: int | None = None,
    start_offset_sec: float = 0.0,
) -> list[dict[str, Any]]:
    """Sample rendered frames at shot midpoints and pair each with its own narration.

    Samples are selected deterministically across the full episode. Each sample carries
    the exact shot id, shot-local narration excerpt, planned visual subject and intent.
    This avoids the former chapter-midpoint/whole-chapter pairing, which could miss a
    wrong visual occupying only one shot.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates: list[dict[str, Any]] = []
    chapter_cursor = max(0.0, float(start_offset_sec))

    for ch in chapters:
        chapter_id = str(ch.get("chapter_id") or "chapter")
        chapter_duration = float(ch.get("actual_duration_sec") or ch.get("target_duration_sec") or 0.0)
        shots = list(ch.get("shots") or [])
        if shots:
            raw_durations = [max(0.1, float(sh.get("duration_sec") or 0.0)) for sh in shots]
            raw_total = sum(raw_durations)
            # Scale shot timing to the measured chapter duration when available.
            scale = chapter_duration / raw_total if chapter_duration > 0 and raw_total > 0 else 1.0
            shot_cursor = chapter_cursor
            for idx, (shot, raw_dur) in enumerate(zip(shots, raw_durations)):
                dur = raw_dur * scale
                vb = shot.get("visual_brief") or {}
                nu = vb.get("narrative_understanding") or (shot.get("scene_spec") or {}).get("narrative_understanding") or {}
                excerpt = str(vb.get("narration_excerpt") or nu.get("narration_excerpt") or shot.get("description") or "").strip()
                candidates.append({
                    "chapter_id": chapter_id,
                    "shot_id": str(shot.get("shot_id") or f"{chapter_id}_s{idx + 1:02d}"),
                    "timestamp_sec": round(shot_cursor + max(0.05, dur * 0.5), 2),
                    "narration_excerpt": excerpt[:700],
                    "narration_available": bool(excerpt),
                    "expected_subject": str(vb.get("primary_subject") or nu.get("subject") or ""),
                    "expected_entities": list(vb.get("secondary_entities") or nu.get("entities") or [])[:8],
                    "visual_intent": str(vb.get("visual_intent") or nu.get("narrative_purpose") or ""),
                    "visual_treatment": str(vb.get("visual_treatment") or shot.get("treatment") or ""),
                })
                shot_cursor += dur
        else:
            excerpt = str(ch.get("narration") or "").strip()
            if excerpt:
                candidates.append({
                    "chapter_id": chapter_id,
                    "shot_id": f"{chapter_id}_chapter_sample",
                    "timestamp_sec": round(chapter_cursor + max(0.5, chapter_duration * 0.5), 2),
                    "narration_excerpt": excerpt[:700],
                    "narration_available": bool(excerpt),
                    "expected_subject": str(ch.get("title") or ""),
                    "expected_entities": [],
                    "visual_intent": "chapter_level_fallback",
                    "visual_treatment": "unknown",
                })
        chapter_cursor += max(0.0, chapter_duration)

    if not candidates:
        return []
    total_candidate_shots = len(candidates)
    if max_samples is not None and max_samples > 0 and len(candidates) > max_samples:
        # Evenly distribute samples across the episode rather than biasing early shots.
        indexes = [round(i * (len(candidates) - 1) / max(1, max_samples - 1)) for i in range(max_samples)]
        candidates = [candidates[i] for i in indexes]

    samples: list[dict[str, Any]] = []
    for idx, item in enumerate(candidates):
        frame_p = out_dir / f"mm_{idx + 1:03d}_{item['shot_id']}.jpg"
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{item['timestamp_sec']:.2f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", "scale=640:360", "-q:v", "6",
                str(frame_p),
            ],
            check=False,
        )
        if proc.returncode == 0 and frame_p.exists() and frame_p.stat().st_size > 0:
            samples.append({
                **item,
                "frame_path": str(frame_p),
                "total_candidate_shots": total_candidate_shots,
                "sampled_candidate_count": len(candidates),
            })
    return samples


_NON_VISION_TOKENS: tuple[str, ...] = (
    "tts", "embedding", "imagen", "veo", "aqa", "robotics", "gemma", "learnlm", "lyria", "chirp",
)


def discover_live_vision_models(api_key: str, *, timeout_sec: int = 15) -> list[str]:
    """Query the live Gemini model-list endpoint and return generateContent-capable multimodal models."""
    key = (api_key or "").strip()
    if not key or os.environ.get("UIM_OFFLINE_MODE", "").strip() == "1":
        return []
    url = f"{GEMINI_API_BASE}/models?pageSize=100"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "x-goog-api-key": key},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []
    discovered: list[str] = []
    for item in data.get("models") or []:
        if not isinstance(item, dict):
            continue
        methods = item.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        raw_name = str(item.get("name") or "")
        mid = raw_name.split("/")[-1].strip()
        if not mid or mid in FORBIDDEN_PAID_MODELS:
            continue
        low = mid.lower()
        if not low.startswith("gemini"):
            continue
        if any(tok in low for tok in _NON_VISION_TOKENS):
            continue
        discovered.append(mid)
    # Deterministic preference: curated candidates first (if live), then flash-lite/flash models, then others
    def _rank(m: str) -> tuple[int, int, str]:
        if m in VISION_CANDIDATE_MODELS:
            return (0, VISION_CANDIDATE_MODELS.index(m), m)
        low = m.lower()
        if "flash" in low and "exp" not in low:
            return (1, 0 if "lite" not in low else 1, m)
        if "flash" in low:
            return (2, 0, m)
        return (3, 0, m)
    return sorted(dict.fromkeys(discovered), key=_rank)


def _eligible_vision_models(api_key: str | None = None, *, timeout_sec: int = 15) -> list[str]:
    if api_key:
        live = discover_live_vision_models(api_key, timeout_sec=timeout_sec)
        if live:
            return live[:6]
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
    max_samples: int | None = None,
    timeout_sec: int = 45,
    batch_size: int = 6,
    start_offset_sec: float = 0.0,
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

    models = _eligible_vision_models(key)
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

    samples = sample_frames_for_shots(
        Path(video_path), chapters, Path(out_dir) / "_mm_frames",
        max_samples=max_samples, start_offset_sec=start_offset_sec,
    )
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

    all_shot_results: list[dict[str, Any]] = []
    all_findings: list[dict[str, Any]] = []
    batch_scores: list[float] = []
    errors: list[str] = []
    last_model_used: str | None = None
    last_http_status: int | None = None
    batch_failures: list[str] = []
    batch_size = max(1, min(8, int(batch_size)))

    for batch_index in range(0, len(samples), batch_size):
        batch = samples[batch_index : batch_index + batch_size]
        parts: list[dict[str, Any]] = [{
            "text": (
                "You are a strict documentary visual-evidence auditor. For EVERY supplied shot, "
                "compare the image itself with that shot's narration excerpt and expected subject. "
                "Do not reward matching text overlays if the underlying image is unrelated. "
                "Check irrelevant visuals, narration/image mismatch, wrong entity or location, "
                "generic fallback imagery, repeated imagery, unlabeled reconstruction, and "
                "unsupported visual claims. Return one result for every shot_id. "
                "Return ONLY valid JSON: {\"alignment_score\":0.0-1.0, "
                "\"shot_results\":[{\"shot_id\":\"...\",\"status\":\"PASS|FAIL\", "
                "\"relevance_score\":0.0-1.0,\"findings\":[{\"issue_type\":\"...\", "
                "\"severity\":\"low|medium|high\",\"detail\":\"...\"}]}], "
                "\"summary\":\"...\"}"
            )
        }]
        for sample in batch:
            raw_jpg = Path(sample["frame_path"]).read_bytes()
            parts.append({"text": (
                f"SHOT_ID={sample['shot_id']} | CHAPTER={sample['chapter_id']} | TIME={sample['timestamp_sec']}s\n"
                f"NARRATION={sample['narration_excerpt']}\n"
                f"EXPECTED_SUBJECT={sample.get('expected_subject') or 'not specified'}\n"
                f"EXPECTED_ENTITIES={', '.join(str(x) for x in (sample.get('expected_entities') or []))}\n"
                f"VISUAL_INTENT={sample.get('visual_intent') or 'not specified'}\n"
                f"PLANNED_TREATMENT={sample.get('visual_treatment') or 'not specified'}"
            )})
            parts.append({"inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(raw_jpg).decode("ascii"),
            }})

        payload = json.dumps({
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
        }).encode("utf-8")

        batch_ok = False
        expected_ids = {str(sample["shot_id"]) for sample in batch}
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
                    last_http_status = int(getattr(resp, 'status', 200) or 200)
                    body = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                errors.append(f"batch{batch_index // batch_size + 1}:{mid}:http_{exc.code}")
                continue
            except Exception as exc:
                errors.append(f"batch{batch_index // batch_size + 1}:{mid}:{type(exc).__name__}")
                continue

            response_candidates = body.get("candidates") or []
            response_text = ""
            if response_candidates:
                c_parts = (response_candidates[0].get("content") or {}).get("parts") or []
                response_text = "\n".join(str(part.get("text", "")) for part in c_parts if part.get("text"))
            parsed = _extract_json(response_text)
            if not parsed or "alignment_score" not in parsed:
                errors.append(f"batch{batch_index // batch_size + 1}:{mid}:invalid_json")
                continue
            try:
                score = max(0.0, min(1.0, float(parsed["alignment_score"])))
            except (TypeError, ValueError):
                errors.append(f"batch{batch_index // batch_size + 1}:{mid}:invalid_score")
                continue

            shot_results = parsed.get("shot_results") if isinstance(parsed.get("shot_results"), list) else []
            returned_ids = {str(result.get("shot_id")) for result in shot_results if isinstance(result, dict)}
            if expected_ids - returned_ids:
                errors.append(f"batch{batch_index // batch_size + 1}:{mid}:missing_shot_results")
                continue
            batch_scores.append(score)
            all_shot_results.extend(result for result in shot_results if isinstance(result, dict))
            all_findings.extend(parsed.get("findings") if isinstance(parsed.get("findings"), list) else [])
            all_findings.extend(
                {"shot_id": result.get("shot_id"), **finding}
                for result in shot_results if isinstance(result, dict)
                for finding in (result.get("findings") or []) if isinstance(finding, dict)
            )
            last_model_used = mid
            batch_ok = True
            break

        if not batch_ok:
            batch_failures.append(f"batch_{batch_index // batch_size + 1}_not_verified")
            break

    total_candidate_shots = max((int(sample.get("total_candidate_shots") or len(samples)) for sample in samples), default=len(samples))
    coverage_complete = len(samples) == total_candidate_shots and len(all_shot_results) == len(samples) and not batch_failures
    narration_complete = all(bool(sample.get("narration_available", True)) for sample in samples)
    high_findings = [
        finding for finding in all_findings
        if isinstance(finding, dict) and str(finding.get("severity") or "").lower() == "high"
    ]
    score = sum(batch_scores) / len(batch_scores) if batch_scores else 0.0
    all_passed = all(str(result.get("status") or "").upper() == "PASS" for result in all_shot_results)
    passed = bool(batch_scores) and score >= 0.75 and coverage_complete and narration_complete and not high_findings and all_passed
    return {
        "ok": bool(batch_scores),
        "status": "PASS" if passed else "HOLD",
        "model_ids": models,
        "model_used": last_model_used,
        "provider_http_status": last_http_status,
        "alignment_score": round(score, 3),
        "findings": all_findings,
        "shot_results": all_shot_results,
        "high_severity_findings": high_findings,
        "total_candidate_shots": total_candidate_shots,
        "coverage_complete": coverage_complete,
        "narration_complete": narration_complete,
        "batch_count": (len(samples) + batch_size - 1) // batch_size,
        "verified_batch_count": len(batch_scores),
        "batch_failures": batch_failures,
        "errors": errors,
        "checks": list(REVIEW_CHECKS),
        "samples_evaluated": len(samples),
        "sampled_shot_ids": [sample["shot_id"] for sample in samples],
        "sampled_timestamps": [sample["timestamp_sec"] for sample in samples],
        "evidence_samples": [{"chapter_id": sample["chapter_id"], "shot_id": sample["shot_id"], "timestamp_sec": sample["timestamp_sec"]} for sample in samples],
    }

