#!/usr/bin/env python3
"""
vintage_bridge.py
-----------------
Clean bridge sitting our ₹0 APIs directly on top of the untouched VintageDossier PRO engine:
  - Script: Gemini Flash pool (60 RPD) reading .claude/skills/dossier-script/SKILL.md rules
  - Theme / anti-repeat rotation: rotates 8 themes & openers using vintage_dossier/02-videos/_ledger.md
  - Scene spec: builds spec.json + timeline.json (typed labels, paper drops, stamps, pins, strings, rolls)
  - Voiceover: Charon TTS (06_tts_captions_stitch.py) -> pure-code mix_studio.py (-14 LUFS, zero ElevenLabs!)
  - Render chunking: emits parallel 30-60s frame ranges for 20 GitHub Actions public runners
  - Packaging & Drive: Cloudflare Flux A/B thumbs + flash-lite SEO + Google Drive upload
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent
ENGINE = ROOT / "vintage_dossier" / "00-setup" / "engine"
VD_ROOT = ROOT / "vintage_dossier"
THEMES_ORDER = [
    "rajTeak",
    "noirSteel",
    "navalNavy",
    "coldWarGrey",
    "desertKhaki",
    "bloodLeather",
    "ashDisaster",
    "classicSepia",
]


def _load(name: str, rel: str):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def pick_fresh_theme(niche: str, ledger_path: pathlib.Path) -> str:
    last_used = ""
    if ledger_path.exists():
        txt = ledger_path.read_text(encoding="utf-8", errors="replace").lower()
        for t in THEMES_ORDER:
            if t.lower() in txt:
                last_used = t
    niche_pref = {
        "ancient": ["rajTeak", "desertKhaki", "classicSepia"],
        "history": ["classicSepia", "coldWarGrey", "rajTeak"],
        "mystery": ["noirSteel", "bloodLeather", "coldWarGrey"],
        "ocean": ["navalNavy", "ashDisaster", "noirSteel"],
        "universe": ["noirSteel", "navalNavy", "coldWarGrey"],
        "inventions": ["coldWarGrey", "rajTeak", "ashDisaster"],
        "facts": ["desertKhaki", "classicSepia", "coldWarGrey"],
    }.get((niche or "history").lower(), THEMES_ORDER)
    for t in niche_pref:
        if t != last_used:
            return t
    return THEMES_ORDER[0]


def generate_script_and_cards(router, topic: str, niche: str, target_minutes: int) -> tuple[str, list[dict[str, Any]]]:
    words_target = max(130, min(9000, int(target_minutes * 145)))
    card_count = max(3, min(18, int(round(target_minutes * 2.5)) if target_minutes <= 4 else int(round(target_minutes * 1.4))))
    prompt = (
        f"You are writing a calm, mature documentary script & evidence cards for a USA/UK male 30-45 audience.\n"
        f"Topic: {topic} | Niche: {niche} | Target length: ~{words_target} words.\n"
        "STYLE RULES: Simple everyday English, short grounded sentences, concrete dates/numbers/places, "
        "NO AI filler words (delve, tapestry, testament, unravel, shrouded in mystery, buckle up), strong meaningful ending.\n"
        f"Also create EXACTLY {card_count} visual evidence cards matching the narration in order.\n"
        "Each card MUST have keys: label (2-4 uppercase words), headline (4-8 uppercase words), "
        "stat_to (integer or 0 if no number), stat_unit (1-2 uppercase words or empty), stamp (1 uppercase word like VERIFIED/DISPUTED/CRITICAL/FINAL or empty).\n"
        'Return strict JSON ONLY: {"narration": "...", "subtitle": "4-6 UPPERCASE WORDS", "cards": [...]}'
    )
    import time
    for role_try, wait_s in [("script_director", 4), ("script_director", 6), ("workhorse", 0)]:
        parsed, used_m = router.generate_json(prompt, role=role_try, temperature=0.45, timeout=60, allow_lite_fallback=(role_try == "workhorse"))
        if isinstance(parsed, dict) and parsed.get("narration") and isinstance(parsed.get("cards"), list) and parsed["cards"]:
            print(f"[vintage_bridge] script+cards OK role={role_try} model={used_m} cards={len(parsed['cards'])}")
            return str(parsed["narration"]).strip(), parsed["cards"][:card_count]
        if wait_s:
            time.sleep(wait_s)
    # Last-resort raw text call across script_director
    raw_txt, raw_m = router.generate_raw_text(prompt, role="script_director", max_output_tokens=4096, timeout=60, retries=1)
    if raw_txt and "{" in raw_txt and "}" in raw_txt:
        sub = raw_txt[raw_txt.find("{"):raw_txt.rfind("}") + 1]
        parsed = json.loads(sub)
        if isinstance(parsed, dict) and parsed.get("narration") and isinstance(parsed.get("cards"), list) and parsed["cards"]:
            print(f"[vintage_bridge] script+cards OK raw model={raw_m} cards={len(parsed['cards'])}")
            return str(parsed["narration"]).strip(), parsed["cards"][:card_count]
    raise RuntimeError(f"script_director + workhorse failed to return valid JSON (last_raw_model={raw_m!r})")


def build_spec_and_timeline(topic: str, niche: str, theme: str, duration: float, cards_raw: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    dur = max(12.0, round(float(duration), 2))
    opener_dur = min(3.8, max(2.6, dur * 0.08))
    rem = max(8.0, dur - opener_dur - 1.5)
    n_cards = max(1, len(cards_raw))
    per_card = rem / n_cards

    cards: list[dict[str, Any]] = []
    pins: list[dict[str, int]] = []
    strings: list[dict[str, Any]] = []
    burns: list[float] = [round(opener_dur - 0.15, 2)]
    cam: list[dict[str, Any]] = [
        {"t": 0.0, "x": 0, "y": 24, "z": 1.04, "tilt": 26, "roll": -2.0},
        {"t": round(opener_dur - 0.35, 2), "x": 0, "y": 0, "z": 1.18, "tilt": 19, "roll": -0.6, "e": "soft"},
    ]
    ev: dict[str, Any] = {
        "L_open": {"kind": "type", "t": 0.35, "cps": 30, "text": f"ARCHIVE · {niche.upper()}"},
    }
    sfx: list[dict[str, Any]] = [
        {"name": "paper", "t": 0.08, "gain": 0.55},
    ]

    prev_pin: list[int] | None = None
    for i, raw in enumerate(cards_raw):
        cx = 1280 + i * 1180
        cy = 0 if i % 2 == 0 else (-110 if i % 4 == 1 else 110)
        t0 = round(opener_dur + i * per_card, 2)
        rot = round((-1.9 if i % 2 == 0 else 1.7) + (i % 3) * 0.25, 2)
        stat_to = 0
        try:
            stat_to = int(float(str(raw.get("stat_to") or 0).replace(",", "")))
        except Exception:
            stat_to = 0
        card = {
            "id": f"c{i+1}",
            "x": cx,
            "y": cy,
            "w": 920,
            "h": 540,
            "rot": rot,
            "t0": t0,
            "label": str(raw.get("label") or f"EVIDENCE {i+1:02d}").upper()[:36],
            "headline": str(raw.get("headline") or topic).upper()[:58],
            "stat_from": 0,
            "stat_to": stat_to if stat_to > 0 else 0,
            "stat_unit": str(raw.get("stat_unit") or "").upper()[:14],
            "stamp": str(raw.get("stamp") or "").upper()[:14],
            "red_tape": (i % 2 == 1),
        }
        cards.append(card)
        pin_xy = [cx, cy - 236]
        pins.append({"x": pin_xy[0], "y": pin_xy[1]})
        if prev_pin is not None:
            strings.append({"a": prev_pin, "b": pin_xy, "t": round(t0 + 0.15, 2), "dur": 0.75})
            sfx.append({"name": "string", "t": round(t0 + 0.18, 2), "gain": 0.45})
        prev_pin = pin_xy

        # SFX synced strictly to visible animations (zero camera whooshes!)
        sfx.append({"name": "paper", "t": round(t0 + 0.05, 2), "gain": 0.55})
        sfx.append({"name": "pin", "t": round(t0 + 0.28, 2), "gain": 0.42})
        sfx.append({"name": "pen", "t": round(t0 + 1.4, 2), "gain": 0.48})
        ev[f"L_c{i+1}"] = {"kind": "type", "t": round(t0 + 0.35, 2), "cps": 30, "text": card["label"]}
        if card["stamp"]:
            sfx.append({"name": "stamp", "t": round(t0 + 1.9, 2), "gain": 0.62})

        cam.append({"t": round(t0 + 0.65, 2), "x": cx, "y": cy, "z": 0.96, "tilt": 11 if i % 2 == 0 else 8, "roll": 0.8 if i % 2 == 0 else -0.8, "e": "io"})
        cam.append({"t": round(min(dur - 1.6, t0 + per_card - 0.35), 2), "x": cx, "y": cy, "z": 1.07, "tilt": 6, "roll": 0.0, "e": "soft"})

    mid_x = int(sum(c["x"] for c in cards) / len(cards)) if cards else 600
    cam.append({"t": dur, "x": mid_x // 2, "y": 0, "z": max(0.32, round(0.72 / math.sqrt(max(1, n_cards)), 2)), "tilt": 16, "roll": -0.4, "e": "io"})

    spec = {
        "title": topic.upper()[:56],
        "niche": niche,
        "theme": theme,
        "duration": dur,
        "opener": f"FILE · {datetime.now(timezone.utc).strftime('%Y/%m')}",
        "subtitle": f"{niche.upper()} INVESTIGATION",
        "cards": cards,
        "pins": pins,
        "strings": strings,
        "burns": burns,
        "cam": cam,
    }
    timeline = {"duration": dur, "ev": ev, "sfx": sfx, "flips": {"ff": {"t0": 0.0, "t1": 0.0}}}
    return spec, timeline


def cmd_plan(args: argparse.Namespace) -> int:
    wd = pathlib.Path(args.work_dir)
    wd.mkdir(parents=True, exist_ok=True)
    mr = _load("vb_mr", "uim_v2/00_model_router.py")
    st = _load("vb_st", "uim_v2/06_tts_captions_stitch.py")
    router = mr.ModelRouter()

    ledger_path = VD_ROOT / "02-videos" / "_ledger.md"
    theme = pick_fresh_theme(args.niche, ledger_path)
    narration, cards_raw = generate_script_and_cards(router, args.topic, args.niche, args.target_minutes)

    (wd / "script.txt").write_text(narration, encoding="utf-8")
    vo_wav = wd / "voice.wav"
    tts_res = st.synthesize_charon_tts(narration, vo_wav, voice_name="Charon")
    if not tts_res.get("ok") or not vo_wav.exists():
        raise RuntimeError(f"Charon TTS failed: {tts_res}")
    dur = max(12.0, round(float(st.get_wav_duration_sec(vo_wav)), 2))
    print(f"[vintage_bridge] TTS OK model={tts_res.get('model')} dur={dur:.2f}s")

    spec, timeline = build_spec_and_timeline(args.topic, args.niche, theme, dur, cards_raw)
    (wd / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    (wd / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")

    # Generate pure-code procedural textures & SFX + studio mix (-14 LUFS)
    sfx_dir = wd / "sfx"
    mix_dir = wd / "mix_out"
    seed = int(datetime.now(timezone.utc).timestamp()) % 9999
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/make_textures.py"), str(ENGINE / "public"), "--seed", str(seed)], check=True)
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/make_textures_pro.py"), str(ENGINE / "public"), "--seed", str(seed)], check=True)
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/make_sfx_studio.py"), str(sfx_dir)], check=True)
    subprocess.run(["python3", str(VD_ROOT / "00-setup/tools/mix_studio.py"), str(wd / "timeline.json"), str(vo_wav), str(sfx_dir), str(mix_dir)], check=True)

    # Split total frames (30 FPS) across up to 20 parallel chunks (min 30s/chunk)
    fps = 30
    total_frames = max(150, int(round(dur * fps)))
    chunk_frames = max(900, math.ceil(total_frames / 20))
    chunks = []
    s = 0
    idx = 0
    while s < total_frames:
        e = min(total_frames - 1, s + chunk_frames - 1)
        chunks.append({"id": f"p{idx:02d}", "start": s, "end": e})
        s = e + 1
        idx += 1

    meta = {
        "topic": args.topic,
        "niche": args.niche,
        "theme": theme,
        "duration": dur,
        "total_frames": total_frames,
        "chunks": chunks,
        "tts_model": tts_res.get("model"),
        "seed": seed,
    }
    (wd / "plan_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (wd / "chunks_json.txt").write_text(json.dumps(chunks), encoding="utf-8")
    # Also copy spec.json into Remotion source tree so bundler sees it cleanly
    (ENGINE / "src/videos/dynamic/spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    print(f"[vintage_bridge] PLAN OK theme={theme} dur={dur:.2f}s frames={total_frames} chunks={len(chunks)}")
    return 0


def cmd_stitch(args: argparse.Namespace) -> int:
    wd = pathlib.Path(args.work_dir)
    meta = json.loads((wd / "plan_meta.json").read_text(encoding="utf-8"))
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chunks_dir = pathlib.Path(args.chunks_in)
    list_txt = out_dir / "concat.txt"
    lines = []
    for ch in meta["chunks"]:
        f = chunks_dir / f"chunk_{ch['id']}.mp4"
        if not f.exists():
            raise FileNotFoundError(f"Missing rendered chunk: {f}")
        lines.append(f"file '{f.resolve()}'")
    list_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    final_mp4 = out_dir / "vintage_final.mp4"
    mix_wav = wd / "mix_out" / "mix.wav"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_txt),
        "-i", str(mix_wav),
        "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest",
        "-movflags", "+faststart", str(final_mp4),
    ], check=True)

    # Cloudflare Flux A/B thumbnails + flash-lite SEO
    ck = _load("vb_ck", "uim_v2/14_color_kit_and_blueprint.py")
    th = _load("vb_th", "uim_v2/18_thumbnails_and_seo_pack.py")
    color_sys = ck.get_niche_color_system(meta["niche"])
    seo = th.build_ab_thumbnails_and_seo(meta["topic"], meta["niche"], color_sys, out_dir, dry_run=False)

    # Upload MP4 + thumbnails + JSON to Google Drive
    orch = _load("vb_orch", "uim_v2/16_orchestrator_60min.py")
    drive_mp4 = orch.upload_to_drive_if_configured(final_mp4, meta["topic"])
    drive_thumbs = {}
    for tk in ("thumb_a", "thumb_b"):
        tp = pathlib.Path(seo["thumbnails"][tk]["path"])
        if tp.exists():
            drive_thumbs[tk] = orch.upload_to_drive_if_configured(tp, meta["topic"])

    report = {
        "schema": "uim_vintage_publish_pack_1.0",
        "meta": meta,
        "final_mp4": str(final_mp4),
        "bytes": final_mp4.stat().st_size,
        "seo_and_thumbnails": seo,
        "drive_mp4_upload": drive_mp4,
        "drive_thumbs_upload": drive_thumbs,
    }
    (out_dir / "publish_pack.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[vintage_bridge] STITCH OK bytes={final_mp4.stat().st_size} drive_mp4={drive_mp4.get('uploaded')} thumbs={ {k:v.get('source') for k,v in seo['thumbnails'].items()} }")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["plan", "stitch"], required=True)
    ap.add_argument("--work-dir", default="/tmp/uim_vintage_work")
    ap.add_argument("--topic", default="How the Romans made 200-ton columns")
    ap.add_argument("--niche", default="ancient")
    ap.add_argument("--target-minutes", type=int, default=1)
    ap.add_argument("--chunks-in", default="/tmp/uim_vintage_work/chunks_in")
    ap.add_argument("--out-dir", default="/tmp/uim_vintage_work/final_out")
    args = ap.parse_args()
    if args.mode == "plan":
        return cmd_plan(args)
    return cmd_stitch(args)


if __name__ == "__main__":
    raise SystemExit(main())
