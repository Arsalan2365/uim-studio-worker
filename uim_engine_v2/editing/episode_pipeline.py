"""Operational 6-chapter Episode Production Pipeline (Python beta compositor).

Connects:
  episodes/<episode>.json (uim.episode_spec.v1)
  -> strict schema validation
  -> Charon TTS synthesis via Gemini API (GEMINI_API_KEY) OR explicit chapter WAV overrides
  -> real ffprobe duration measurement (never fabricates duration to force 240s)
  -> plan_documentary() + persistent VisualMemoryLedger
  -> AssetRegistry + EvidenceGuard validation
  -> 6-chapter 1920x1080 24 FPS compositor (zero blank scenes)
  -> real mixed 48 kHz stereo audio (narration + ducked drone + SFX)
  -> FFmpeg H.264/AAC mux
  -> automated QA gate (ffprobe, blackdetect, freezedetect, silencedetect, ebur128, 3x3 contact sheet)
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

_THIS_DIR = Path(__file__).resolve()
_PKG_PARENT = _THIS_DIR.parents[2]
if str(_PKG_PARENT) not in sys.path:
    sys.path.insert(0, str(_PKG_PARENT))

from uim_engine_v2.acquisition import AssetRecord, AssetRegistry
from uim_engine_v2.editing.beat_planner import plan_documentary
from uim_engine_v2.editing.beta_qa import run_qa
from uim_engine_v2.editing.beta_renderer import (
    FPS,
    H,
    SR,
    W,
    _add_vignette_mask,
    _build_mixed_audio,
    _crop_ken_burns,
    _draw_animated_polyline,
    _draw_caption_bar,
    _draw_evidence_badge,
    _ease_in_out,
    _ease_out_cubic,
    _load_font,
    _load_serif,
    _measure_wav_sec,
    _project_point,
)
from uim_engine_v2.editing.gemini_tts import (
    DEFAULT_PRONUNCIATION_DICT,
    GEMINI_TTS_PRIMARY_MODEL,
    TTSConfig,
    synthesize_with_gemini_tts,
)
from uim_engine_v2.editing.niche_profiles import NICHE_PROFILES
from uim_engine_v2.editing.remotion_adapter import translate_beta_manifest_to_remotion
from uim_engine_v2.visual_memory import TreatmentSignature, VisualMemoryLedger
from uim_engine_v2.routing.specialist_router import (
    FORBIDDEN_PAID_MODELS,
    MODEL_REGISTRY,
    ROLE_POOLS,
    choose_transcription_backend,
)
from uim_engine_v2.visual_intelligence.world_blueprint import (
    UnifiedWorldLedger,
    VisualBudgetGuard,
    build_hierarchical_blueprint,
    compute_camera_transform,
    compute_kinetic_text_state,
    parse_hex_rgb,
)

EPISODE_SCHEMA = "uim.episode_spec.v1"
SUPPORTED_ARCHETYPES = frozenset(
    {
        "historical_environment",
        "kinetic_thesis",
        "geographic_theater",
        "architectural_cutaway",
        "archival_document",
        "scientific_diagram",
    }
)
GEMINI_TTS_MODEL = GEMINI_TTS_PRIMARY_MODEL


def load_episode_spec(episode_path: Path) -> dict[str, Any]:
    """Load and strictly validate a uim.episode_spec.v1 JSON file."""
    path = Path(episode_path)
    if not path.is_file():
        raise FileNotFoundError(f"Episode spec not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Episode spec root must be a JSON object.")
    if data.get("schema") != EPISODE_SCHEMA:
        raise ValueError(f"Invalid episode schema: {data.get('schema')!r} (expected {EPISODE_SCHEMA!r})")
    for req in ("episode_id", "title", "niche_id", "tts_voice"):
        if not isinstance(data.get(req), str) or not data[req].strip():
            raise ValueError(f"Missing or empty required field: '{req}'")
    if data["niche_id"] not in NICHE_PROFILES:
        raise ValueError(f"Unsupported niche_id: {data['niche_id']!r}")
    if data["tts_voice"] != "Charon":
        raise ValueError(f"Only permanent 'Charon' narration voice is supported, got {data['tts_voice']!r}")

    target_dur = float(data.get("target_duration_sec") or 0.0)
    if target_dur <= 0:
        raise ValueError(f"target_duration_sec must be > 0, got {target_dur}")

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Episode spec must contain a non-empty 'scenes' list.")

    seen_ids: set[str] = set()
    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            raise ValueError(f"Scene at index {idx} must be an object.")
        sid = str(sc.get("scene_id", "")).strip()
        if not sid:
            raise ValueError(f"Scene at index {idx} is missing scene_id.")
        if sid in seen_ids:
            raise ValueError(f"Duplicate scene_id '{sid}' in episode spec.")
        seen_ids.add(sid)
        arch = str(sc.get("archetype", "")).strip()
        if arch not in SUPPORTED_ARCHETYPES:
            raise ValueError(f"Scene '{sid}' has unsupported archetype '{arch}'.")
        badge = str(sc.get("badge", "")).strip()
        if not badge:
            raise ValueError(f"Scene '{sid}' is missing required disclosure badge.")
        text = str(sc.get("text", "")).strip()
        if not text:
            raise ValueError(f"Scene '{sid}' has empty narration text.")
        tdur = float(sc.get("target_duration_sec") or 0.0)
        if tdur <= 0:
            raise ValueError(f"Scene '{sid}' target_duration_sec must be > 0, got {tdur}")

    return data


def validate_wav_file(wav_path: Path) -> float:
    """Validate WAV exists, is non-empty, and return real ffprobe duration > 0."""
    if not wav_path.is_file() or wav_path.stat().st_size < 1024:
        raise ValueError(f"Invalid or empty TTS WAV file: {wav_path}")
    dur = _measure_wav_sec(wav_path)
    if dur <= 0.1:
        raise ValueError(f"WAV duration too short ({dur:.3f}s): {wav_path}")
    return dur


def synthesize_charon_tts(
    text: str,
    out_wav: Path,
    *,
    api_key: str,
    tts_config: TTSConfig | None = None,
    return_provenance: bool = False,
) -> float | tuple[float, dict[str, Any]]:
    """Synthesize real Charon narration using Gemini 3.8 TTS v1beta REST API."""
    cfg = tts_config or TTSConfig(
        primary_model=GEMINI_TTS_MODEL,
        voice_name="Charon",
        pronunciation_dict=dict(DEFAULT_PRONUNCIATION_DICT),
    )
    provenance = synthesize_with_gemini_tts(text, out_wav, api_key=api_key, config=cfg)
    if return_provenance:
        return float(provenance["duration_sec"]), provenance
    return float(provenance["duration_sec"])


def prepare_chapter_audio(
    episode: dict[str, Any],
    work_dir: Path,
    *,
    wav_overrides: dict[str, Path] | None = None,
    api_key: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Prepare and measure chapter-level narration WAVs strictly preserving order and honest duration."""
    work_dir.mkdir(parents=True, exist_ok=True)
    overrides = wav_overrides or {}
    key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "").strip()

    prepared_scenes: list[dict[str, Any]] = []
    timing_records: list[dict[str, Any]] = []
    total_actual = 0.0
    total_target = float(episode["target_duration_sec"])

    for sc in episode["scenes"]:
        sid = sc["scene_id"]
        wav_out = work_dir / f"{sid}_charon.wav"
        prov: dict[str, Any] = {}
        if sid in overrides:
            src_wav = Path(overrides[sid])
            actual_sec = validate_wav_file(src_wav)
            wav_path = src_wav
            source = "provided_wav_override"
        else:
            actual_sec, prov = synthesize_charon_tts(
                sc["text"], wav_out, api_key=key, return_provenance=True
            )
            wav_path = wav_out
            source = "gemini_charon_tts"

        total_actual += actual_sec
        prepared_scenes.append(
            {
                "scene_id": sid,
                "archetype": sc["archetype"],
                "badge": sc["badge"],
                "text": sc["text"],
                "duration_sec": actual_sec,
                "wav_path": wav_path,
            }
        )
        timing_records.append(
            {
                "scene_id": sid,
                "source": source,
                "word_count": len(sc["text"].split()),
                "target_duration_sec": float(sc["target_duration_sec"]),
                "actual_duration_sec": round(actual_sec, 3),
                "deviation_sec": round(actual_sec - float(sc["target_duration_sec"]), 3),
                **({"tts_provenance": prov} if source == "gemini_charon_tts" else {}),
            }
        )

    narration_meta = {
        "episode_id": episode["episode_id"],
        "tts_voice": episode["tts_voice"],
        "tts_model": GEMINI_TTS_MODEL,
        "chapter_count": len(timing_records),
        "target_duration_sec": round(total_target, 3),
        "actual_duration_sec": round(total_actual, 3),
        "deviation_from_target_sec": round(total_actual - total_target, 3),
        "chapters": timing_records,
    }
    return prepared_scenes, narration_meta


def _verify_and_register_plates(plates_dir: Path, storage_dir: Path, episode_id: str) -> tuple[dict[str, Image.Image], list[str], list[str]]:
    required = [
        ("plate_s01_aerial", "s01_a_aerial_dawn.jpg", "Aerial Dawn Reconstruction of Constantinople"),
        ("plate_s01_walls", "s01_b_walls_dawn.jpg", "Theodosian Walls at Dawn Reconstruction"),
        ("plate_s02_cutaway", "s02_walls_cutaway.jpg", "Theodosian Triple Wall Cutaway Illustration"),
        ("plate_s03_relief", "s03_bosphorus_relief.jpg", "Bosphorus & Golden Horn Relief Map Base"),
    ]
    missing = [fname for _, fname, _ in required if not (plates_dir / fname).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required visual plates in {plates_dir}: {missing}")

    registry = AssetRegistry(episode_id, storage_dir)
    loaded: dict[str, Image.Image] = {}
    asset_ids: list[str] = []
    for aid, fname, title in required:
        src = plates_dir / fname
        if aid not in registry._id_index:
            registry.register_bytes(
                AssetRecord(
                    asset_id=aid,
                    source_provider="uim_m23_local_plate",
                    source_url=f"https://github.com/Arsalan2365/uim-studio-worker/blob/v2/dev/v2_poc_m23/{fname}",
                    source_page_url="https://github.com/Arsalan2365/uim-studio-worker/tree/v2/dev",
                    retrieved_at_utc="2026-12-28T10:00:00Z",
                    asset_type="ai_reconstruction",
                    authenticity_class="ai_reconstruction",
                    license_status="proprietary_generated",
                    license_evidence="Project-generated M2.3 synthetic visual plate (non-archival).",
                    attribution_text=f"{title} — UniverseInMinute Studio (Synthetic Reconstruction)",
                    source_verification_status="unverified",
                    mime_type="image/jpeg",
                    disclosure_required=True,
                    disclosure_label="SYNTHETIC RECONSTRUCTION — NOT PRIMARY ARCHIVAL EVIDENCE",
                ),
                src.read_bytes(),
            )
        asset_ids.append(aid)
        with Image.open(src) as im:
            loaded[aid] = im.convert("RGB")
    registry.save_manifest()
    return loaded, asset_ids, registry.verify_integrity()


def run_episode_pipeline(
    episode_path: Path,
    plates_dir: Path,
    output_dir: Path,
    *,
    ledger_path: Path | None = None,
    wav_overrides: dict[str, Path] | None = None,
    api_key: str | None = None,
    strict_qa: bool = True,
) -> dict[str, Any]:
    """Execute the full 6-chapter production pipeline from JSON spec to QA-gated 1080p MP4."""
    episode = load_episode_spec(episode_path)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    work_dir = out / "_work"
    work_dir.mkdir(parents=True, exist_ok=True)
    storage_dir = out / "asset_storage"
    lp = ledger_path or (out / "visual_memory_ledger.json")

    loaded_plates, asset_ids, integrity_errors = _verify_and_register_plates(
        Path(plates_dir), storage_dir, episode["episode_id"]
    )
    if integrity_errors:
        raise RuntimeError(f"Asset integrity gate failed: {integrity_errors}")

    prepared_scenes, narration_meta = prepare_chapter_audio(
        episode, work_dir, wav_overrides=wav_overrides, api_key=api_key
    )
    narration_meta_path = out / "narration_metadata.json"
    narration_meta_path.write_text(json.dumps(narration_meta, indent=2), encoding="utf-8")

    ledger = VisualMemoryLedger(lp, history_window=15)
    manifest = plan_documentary(
        video_id=episode["episode_id"],
        title=episode["title"],
        niche_id=episode["niche_id"],
        scenes_input=prepared_scenes,
        ledger=ledger,
        asset_ids=asset_ids,
    )
    manifest_path = out / "beta_scene_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # Phase 3.6.1: Wire hierarchical visual blueprint, world ledger dedupe & specialist model manifest
    world_ledger = UnifiedWorldLedger(window_size=3, ledger_path=out / "phase36_world_ledger.json")
    world_dup_warnings: list[str] = []
    for plate_file in sorted(Path(plates_dir).glob("*")):
        if plate_file.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            ok_img, dup_reason = world_ledger.register_image(plate_file, scene_id=plate_file.stem)
            if not ok_img:
                world_dup_warnings.append(f"{plate_file.name}:{dup_reason}")
    visual_blueprint = build_hierarchical_blueprint(
        episode_id=episode["episode_id"],
        niche=episode["niche_id"],
        chapters=prepared_scenes,
        world_ledger=world_ledger,
        budget_guard=VisualBudgetGuard(max_blueprint_calls=4, total_visual_rpd=40),
        memory_ledger=ledger,
        provenance_label="phase36_episode_pipeline_bridge",
    )
    blueprint_path = out / "phase36_world_blueprint.json"
    blueprint_dict = visual_blueprint.to_dict()
    blueprint_dict["duplicate_plate_warnings"] = world_dup_warnings
    blueprint_path.write_text(json.dumps(blueprint_dict, indent=2), encoding="utf-8")
    world_ledger.save()

    total_planned_sec = sum(float(s.get("duration_sec", 0.0)) for s in prepared_scenes)
    tx_decision = choose_transcription_backend(audio_duration_sec=total_planned_sec, prefer_zero_quota=True)
    routing_manifest_path = out / "phase36_model_routing_manifest.json"
    routing_manifest = {
        "phase": "3.6.1",
        "episode_id": episode["episode_id"],
        "free_only_enforced": True,
        "paid_models_forbidden_count": len(FORBIDDEN_PAID_MODELS),
        "role_pools": {k: list(v) for k, v in ROLE_POOLS.items()},
        "verified_model_count": len(MODEL_REGISTRY),
        "transcription_backend": tx_decision.backend,
        "transcription_reason": tx_decision.reason,
        "distributed_quota_note": "Local atomic fcntl.flock ledger per runner; global cross-runner enforcement requires external KV/DB.",
    }
    routing_manifest_path.write_text(json.dumps(routing_manifest, indent=2), encoding="utf-8")

    # Save Remotion-translated spec for parity (without claiming ShotPlayer.tsx renders unsupported archetypes)
    remotion_spec = translate_beta_manifest_to_remotion(
        manifest, fps=FPS, aspect_ratio="16:9", audio_src="narration_mix.wav", strict_shot_player=False
    )
    (out / "remotion_scene_spec_preview.json").write_text(json.dumps(remotion_spec, indent=2), encoding="utf-8")

    scene_durs = [float(s["duration_sec"]) for s in prepared_scenes]
    mixed_wav = work_dir / "mixed_audio_48k.wav"
    total_dur = _build_mixed_audio([s["wav_path"] for s in prepared_scenes], scene_durs, mixed_wav, work_dir=work_dir)
    total_frames = int(round(total_dur * FPS))

    mp4_path = out / f"{episode['episode_id']}_1080p.mp4"
    sheet_path = out / f"{episode['episode_id']}_contact_sheet_3x3.jpg"
    qa_path = out / "qa_report.json"

    f_badge = _load_font(19, bold=True)
    f_cap = _load_font(31, bold=False)
    f_title = _load_serif(72, bold=True)
    f_title_sm = _load_serif(58, bold=True)
    f_sub = _load_font(25, bold=True)
    f_kpi = _load_serif(64, bold=True)
    f_small = _load_font(20, bold=True)
    f_tiny = _load_font(17, bold=False)
    vignette = _add_vignette_mask(0.48)

    p_aerial = loaded_plates["plate_s01_aerial"]
    p_walls = loaded_plates["plate_s01_walls"]
    p_cut = loaded_plates["plate_s02_cutaway"]
    p_relief = loaded_plates["plate_s03_relief"]

    bp_scenes_by_id: dict[str, dict[str, Any]] = {
        str(s.get("scene_id", "")): s for s in blueprint_dict.get("scenes", [])
    }
    all_beats = [b for sc in manifest["scenes"] for b in sc["beats"]]
    boundaries: list[tuple[float, float, dict[str, Any]]] = []
    cur = 0.0
    for sc_meta in manifest["scenes"]:
        d = float(sc_meta["duration_sec"])
        boundaries.append((cur, cur + d, sc_meta))
        cur += d

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(mixed_wav),
        "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart",
        str(mp4_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for fi in range(total_frames):
            t = fi / FPS
            overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)

            # Locate active chapter
            active_idx = len(boundaries) - 1
            for idx, (s0, s1, _) in enumerate(boundaries):
                if s0 <= t < s1:
                    active_idx = idx
                    break
            s0, s1, sc = boundaries[active_idx]
            lt = max(0.0, t - s0)
            dur = max(0.001, s1 - s0)
            frac = min(1.0, lt / dur)
            badge = sc["evidence_badge"]
            arch = sc["archetype"]
            sid = sc["scene_id"]
            bp_sc = bp_scenes_by_id.get(sid) or {}
            bp_colors = bp_sc.get("color_system") or {}
            bp_bundle = bp_sc.get("style_bundle") or {}
            bp_mood_rgb = parse_hex_rgb(bp_colors.get("mood_60"), (16, 15, 13))
            bp_hook_rgb = parse_hex_rgb(bp_colors.get("hook_10"), (212, 163, 89))
            bp_subj_rgb = parse_hex_rgb(bp_colors.get("subject_30"), (248, 243, 233))
            bp_zoom, bp_fx, bp_fy = compute_camera_transform(
                str(bp_bundle.get("camera_move", "slow_dolly_push")), frac
            )
            bp_alpha, bp_ox, bp_oy, bp_bar = compute_kinetic_text_state(
                str(bp_bundle.get("text_animation", "kinetic_mask_rise")), lt, dur
            )

            if active_idx == 0 or (arch == "historical_environment"):
                if frac < 0.52:
                    p = frac / 0.52
                    z0, fx0, fy0 = compute_camera_transform(str(bp_bundle.get("camera_move", "slow_dolly_push")), p)
                    base = _crop_ken_burns(p_aerial, zoom=z0, fx=fx0, fy=fy0)
                    a = bp_alpha
                    od.text((92 + bp_ox, 160 + bp_oy), "MAY 29, 1453", fill=(*bp_hook_rgb, int(245 * a)), font=f_sub)
                    od.line((92 + bp_ox, 200 + bp_oy, 92 + bp_ox + int(220 * bp_bar), 200 + bp_oy), fill=(*bp_hook_rgb, int(245 * a)), width=3)
                    od.text((92 + bp_ox, 218 + bp_oy), "CONSTANTINOPLE", fill=(*bp_subj_rgb, int(245 * a)), font=f_title)
                    od.text((96 + bp_ox, 306 + bp_oy), "1,000 YEARS OF ROMAN HISTORY  ·  FINAL DAWN", fill=(224, 216, 202, int(220 * a)), font=f_small)
                else:
                    p = (frac - 0.52) / 0.48
                    base = _crop_ken_burns(p_walls, zoom=1.03 + 0.15 * _ease_in_out(p), fx=0.52 - 0.04 * p, fy=0.50)
                    pa = int(225 * _ease_out_cubic(min(1.0, p / 0.18)))
                    od.rounded_rectangle((1240, 140, 1840, 390), radius=12, fill=(14, 14, 18, int(pa * 0.85)), outline=(212, 163, 89, pa), width=2)
                    od.text((1280, 168), f"{int(round(22 * _ease_out_cubic(min(1.0, p / 0.4))))}", fill=(212, 163, 89, pa), font=f_kpi)
                    od.text((1388, 198), "ARMIES BROKEN", fill=(235, 228, 214, pa), font=f_small)
                    od.line((1280, 260, 1800, 260), fill=(212, 163, 89, int(pa * 0.5)), width=1)
                    od.text((1280, 282), f"<{int(round(8000 * _ease_out_cubic(min(1.0, max(0.0, (p - 0.15) / 0.45))))):,}", fill=(244, 118, 92, pa), font=f_kpi)
                    od.text((1565, 312), "DEFENDERS", fill=(235, 228, 214, pa), font=f_small)

            elif arch == "kinetic_thesis":
                base = Image.new("RGB", (W, H), bp_mood_rgb)
                bd = ImageDraw.Draw(base)
                gx_shift = int((lt * 38) % 80)
                gy_shift = int((lt * 16) % 80)
                for gx in range(-80 + gx_shift, W + 80, 80):
                    bd.line((gx, 0, gx, H), fill=(44, 38, 31), width=1)
                for gy in range(-80 + gy_shift, H + 80, 80):
                    bd.line((0, gy, W, gy), fill=(36, 32, 26), width=1)
                sx = int(((lt * 220) % (W + 600)) - 300)
                od.polygon([(sx, 0), (sx + 260, 0), (sx + 60, H), (sx - 200, H)], fill=(*bp_hook_rgb, 24))
                day_num = min(53, max(1, int(round(1 + 52 * frac))))
                od.text((1490, 138), f"DAY {day_num:02d}", fill=(*bp_hook_rgb, int(235 * bp_alpha)), font=f_kpi)
                od.text((1496, 220), "OF 53-DAY SIEGE", fill=(*bp_subj_rgb, int(200 * bp_alpha)), font=f_small)
                od.text((120 + bp_ox, 150 + bp_oy), "53-DAY SIEGE THESIS", fill=(*bp_hook_rgb, int(255 * bp_alpha)), font=f_sub)
                od.text((120 + bp_ox, 208 + bp_oy), "GEOMETRY, BRONZE & NERVE", fill=(*bp_subj_rgb, int(255 * bp_alpha)), font=f_title_sm)
                tx0, tx1, ty = 140, 1780, 490
                od.line((tx0, ty, tx1, ty), fill=(95, 86, 74, 220), width=4)
                prog = _ease_in_out(min(1.0, frac / 0.88))
                hx = int(tx0 + (tx1 - tx0) * prog)
                od.line((tx0, ty, hx, ty), fill=(*bp_hook_rgb, 255), width=6)
                gr = 18 + int(10 * (0.5 + 0.5 * math.sin(lt * 5.0)))
                od.ellipse((hx - gr, ty - gr, hx + gr, ty + gr), outline=(244, 178, 92, 190), width=3)
                for nf, ndate, ntitle, nsub in [
                    (0.10, "DAY 1 · APR 6", "REJECTED DESIGNER", "Urban's bronze cannon"),
                    (0.45, "DAY 17 · APR 22", "OVERLAND FLEET", "Ships hauled uphill"),
                    (0.84, "DAY 53 · MAY 29", "SINGLE BREACH", "Trade map rewired"),
                ]:
                    nx = int(tx0 + (tx1 - tx0) * nf)
                    act = prog >= nf - 0.04
                    col = (212, 163, 89, 255) if act else (110, 102, 92, 180)
                    od.ellipse((nx - 14, ty - 14, nx + 14, ty + 14), fill=col, outline=(17, 16, 14, 255), width=3)
                    od.text((nx - 105, ty - 56), ndate, fill=col, font=f_small)
                    od.text((nx - 115, ty + 34), ntitle, fill=(248, 244, 236, 245 if act else 120), font=f_sub)
                    od.text((nx - 105, ty + 72), nsub, fill=(195, 188, 175, 220 if act else 100), font=f_tiny)

            elif arch == "geographic_theater" and "fleet" not in sid:
                zoom_m, fx_m, fy_m = bp_zoom, bp_fx, bp_fy
                base = _crop_ken_burns(p_relief, zoom=zoom_m, fx=fx_m, fy=fy_m)
                proj = lambda pts: [_project_point(x, y, p_relief.size, zoom_m, fx_m, 0.50) for x, y in pts]
                water_col = (102, 214, 240, 220)
                _draw_animated_polyline(od, proj([(820, 325), (845, 395), (905, 455), (975, 488), (1055, 535), (1120, 565), (1185, 535), (1245, 485)]), min(1.0, lt / 3.5), water_col, width=5)
                _draw_animated_polyline(od, proj([(1660, 40), (1615, 130), (1565, 225), (1530, 310), (1460, 385), (1380, 435), (1300, 495), (1245, 575), (1225, 675), (1195, 795)]), min(1.0, lt / 4.2), water_col, width=5)
                _draw_animated_polyline(od, proj([(590, 945), (720, 885), (860, 825), (1020, 820), (1180, 825), (1330, 875), (1440, 955)]), min(1.0, lt / 4.0), water_col, width=5)
                gx_l, gy_l = _project_point(920, 405, p_relief.size, zoom_m, fx_m, 0.50)
                bx_l, by_l = _project_point(1390, 355, p_relief.size, zoom_m, fx_m, 0.50)
                mx_l, my_l = _project_point(865, 868, p_relief.size, zoom_m, fx_m, 0.50)
                od.text((gx_l, gy_l), "GOLDEN HORN", fill=(186, 236, 248, 235), font=f_small)
                od.text((bx_l, by_l), "BOSPHORUS", fill=(214, 236, 244, 235), font=f_small)
                od.text((mx_l, my_l), "SEA OF MARMARA", fill=(186, 236, 248, 235), font=f_small)
                if frac > 0.45:
                    fp = proj([(735, 785), (735, 695), (755, 605), (815, 515)])
                    _draw_animated_polyline(od, fp, min(1.0, (frac - 0.45) / 0.18), (244, 118, 92, 245), width=7)

            elif arch == "architectural_cutaway":
                zoom_c, fx_c, fy_c = bp_zoom, bp_fx, bp_fy
                base = _crop_ken_burns(p_cut, zoom=zoom_c, fx=fx_c, fy=fy_c)
                for pf, (cpx, cpy), (lx, ly), ltitle, lsub in [
                    (0.05, (460, 870), (140, 420), "60-FT MOAT", "First water barrier"),
                    (0.22, (665, 715), (600, 260), "OUTER PARAPET", "Layered stone wall"),
                    (0.42, (1595, 340), (1080, 145), "40-FT INNER TOWERS", "Final defensive line"),
                ]:
                    if frac >= pf:
                        px, py = _project_point(cpx, cpy, p_cut.size, zoom_c, 0.50, fy_c)
                        od.line((px, py, lx + 150, ly + 74), fill=(212, 163, 89, 240), width=3)
                        od.ellipse((px - 11, py - 11, px + 11, py + 11), fill=(244, 118, 92, 245), outline=(255, 255, 255, 245), width=2)
                        od.rounded_rectangle((lx, ly, lx + 310, ly + 74), radius=8, fill=(14, 14, 18, 225), outline=(212, 163, 89, 240), width=2)
                        od.text((lx + 16, ly + 12), ltitle, fill=(248, 244, 236, 245), font=f_small)
                        od.text((lx + 16, ly + 40), lsub, fill=(212, 163, 89, 240), font=f_tiny)
                # Artillery spec card in second half
                if frac > 0.52:
                    od.rounded_rectangle((1240, 620, 1840, 800), radius=12, fill=(14, 14, 18, 225), outline=(244, 118, 92, 230), width=2)
                    od.text((1272, 646), "URBAN'S GREAT BOMBARD", fill=(244, 118, 92, 250), font=f_small)
                    od.text((1272, 686), "27 FT BRONZE BARREL  ·  1,200 LB STONE", fill=(248, 244, 236, 240), font=f_tiny)
                    od.text((1272, 722), "Thermal cooling forced hours between shots", fill=(205, 196, 180, 220), font=f_tiny)

            elif arch == "geographic_theater" and "fleet" in sid:
                # Distinct overland-haul treatment driven by blueprint camera_move
                zoom_f, fx_f, fy_f = bp_zoom, bp_fx, bp_fy
                base = _crop_ken_burns(p_relief, zoom=zoom_f, fx=fx_f, fy=fy_f)
                proj = lambda pts: [_project_point(x, y, p_relief.size, zoom_f, fx_f, fy_f) for x, y in pts]
                chain_pts = proj([(1185, 535), (1260, 560)])
                od.line((chain_pts[0], chain_pts[1]), fill=(244, 196, 92, 245), width=8)
                od.text((chain_pts[1][0] + 16, chain_pts[1][1] - 14), "IRON BOOM CHAIN", fill=(244, 196, 92, 245), font=f_small)
                haul_pts = proj([(1380, 415), (1290, 345), (1180, 360), (1095, 425), (1025, 495)])
                _draw_animated_polyline(od, haul_pts, min(1.0, frac / 0.78), (*bp_hook_rgb, 245), width=6)
                idx_p = min(len(haul_pts) - 1, int(frac * len(haul_pts)))
                hx, hy = haul_pts[idx_p]
                od.ellipse((hx - 12, hy - 12, hx + 12, hy + 12), fill=(255, 255, 255, 255), outline=(244, 118, 92, 255), width=3)
                od.rounded_rectangle((100 + bp_ox, 150 + bp_oy, 620 + bp_ox, 270 + bp_oy), radius=10, fill=(*bp_mood_rgb, 225), outline=(*bp_hook_rgb, 235), width=2)
                od.text((126, 174), "GALATA OVERLAND HAUL (~70 SHIPS)", fill=(244, 118, 92, 250), font=f_small)
                od.text((126, 212), "Bypassed Golden Horn chain intact", fill=(244, 238, 226, 235), font=f_tiny)

            else:
                # Archival / Editorial aftermath summary card (zero blank scene)
                base = Image.new("RGB", (W, H), bp_mood_rgb)
                bd = ImageDraw.Draw(base)
                shift = int((lt * 26) % 90)
                for gx in range(-90 + shift, W + 90, 90):
                    bd.line((gx, 0, gx, H), fill=(36, 33, 28), width=1)
                od.text((120 + bp_ox, 170 + bp_oy), "POST-1453 GLOBAL TRADE SHIFT", fill=(*bp_hook_rgb, int(250 * bp_alpha)), font=f_sub)
                od.text((120 + bp_ox, 224 + bp_oy), "ONE BREACH. NEW OCEAN ROUTES.", fill=(*bp_subj_rgb, int(255 * bp_alpha)), font=f_title_sm)
                cards = [
                    (0.05, 120, "EASTERN CORRIDORS", "Higher tolls for Venetian & Genoese traders"),
                    (0.30, 700, "IBERIAN PIVOT", "Open-ocean routes sought around Africa"),
                    (0.55, 1280, "NEW ERA", "Gunpowder & logistics reshaped borders"),
                ]
                for pf, cx, ct, cs in cards:
                    if frac >= pf:
                        ca = int(245 * _ease_out_cubic(min(1.0, (frac - pf) / 0.16)))
                        od.rounded_rectangle((cx, 410, cx + 520, 620), radius=12, fill=(*bp_mood_rgb, int(ca * 0.92)), outline=(*bp_hook_rgb, ca), width=2)
                        od.text((cx + 28, 452), ct, fill=(*bp_hook_rgb, ca), font=f_sub)
                        od.text((cx + 28, 512), cs, fill=(*bp_subj_rgb, ca), font=f_tiny)

            od.line((0, H - 4, int(W * frac), H - 4), fill=(*bp_hook_rgb, 210), width=4)
            frame_rgba = Image.alpha_composite(base.convert("RGBA"), vignette)
            _draw_evidence_badge(od, badge, f_badge)
            _draw_caption_bar(od, all_beats, t, f_cap)
            final_rgb = Image.alpha_composite(frame_rgba, overlay).convert("RGB")
            proc.stdin.write(final_rgb.tobytes())
    finally:
        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg encode failed with exit code {ret}")

    used_sigs = [TreatmentSignature.from_dict(sc["treatment"]) for sc in manifest["scenes"]]
    ledger.record_completed_video(
        video_id=manifest["video_id"],
        niche=manifest["niche"],
        title=manifest["title"],
        treatments=used_sigs,
        asset_ids=asset_ids,
        audio_patterns=["warm_archival_drone", "ducked_narration_48k", "transition_boom_sfx"],
    )

    qa_report = run_qa(
        mp4_path,
        manifest,
        expected_duration_sec=total_dur,
        contact_sheet_path=sheet_path,
        asset_integrity_errors=integrity_errors,
    )
    qa_report["narration_metadata"] = narration_meta
    qa_report["phase36_world_blueprint"] = {
        "path": str(blueprint_path),
        "stage_count": visual_blueprint.stage_count,
        "scene_count": len(visual_blueprint.scenes),
        "anti_template_passed": visual_blueprint.anti_template_passed,
        "duplicate_plate_warnings": world_dup_warnings,
    }
    qa_report["phase36_model_routing_manifest"] = str(routing_manifest_path)
    qa_path.write_text(json.dumps(qa_report, indent=2), encoding="utf-8")

    if strict_qa and qa_report["verdict"] == "FAIL":
        raise RuntimeError(f"QA gate FAILED and blocked artifact approval: {qa_report['blockers']}")

    return {
        "mp4_path": str(mp4_path),
        "sheet_path": str(sheet_path),
        "qa_path": str(qa_path),
        "narration_meta_path": str(narration_meta_path),
        "blueprint_path": str(blueprint_path),
        "world_ledger_path": str(out / "phase36_world_ledger.json"),
        "routing_manifest_path": str(routing_manifest_path),
        "qa": qa_report,
    }


def _cli() -> None:
    parser = argparse.ArgumentParser(description="Run UIM V2 6-chapter documentary pipeline")
    parser.add_argument("--episode", type=Path, required=True)
    parser.add_argument("--plates-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, default=None)
    parser.add_argument("--strict-qa", action="store_true")
    args = parser.parse_args()
    res = run_episode_pipeline(
        args.episode,
        args.plates_dir,
        args.output_dir,
        ledger_path=args.ledger,
        strict_qa=args.strict_qa,
    )
    print(json.dumps(res["qa"], indent=2))


if __name__ == "__main__":
    _cli()
