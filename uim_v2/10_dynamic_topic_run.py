"""UniverseInMinute v2.3 — 100% Dynamic Zero-Hardcoding Documentary Runner.

Accepts ANY topic, ANY of the 7 niches, and ANY target duration:
1. Live YouTube Data API v3 Outlier Scan for the chosen niche (RSS-first quota shield).
2. Fresh AI Director script & dynamic beat blueprint via 00_model_router.py (NO hardcoded scenes!).
3. Live Charon TTS narration generated directly from the fresh script.
4. Per-beat real archival photo fetching (Wikimedia -> NASA -> LOC, white-chart & book-scan filtered).
5. Dynamic niche-matched color palette + varied kinetic FX per beat (zero fixed India map / red-green lines!).
6. Burned-in highlighted ASS captions + 6-frame probe sheet + live SEO/Thumbnail pack + 9:16 Short slice.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import time
from typing import Any

import numpy as np
from PIL import Image, ImageEnhance

HERE = pathlib.Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fit_cover(im: Image.Image, tw: int, th: int) -> Image.Image:
    iw, ih = im.size
    scale = max(tw / iw, th / ih)
    nw, nh = int(round(iw * scale)), int(round(ih * scale))
    res = im.resize((nw, nh), Image.BICUBIC)
    return res.crop(((nw - tw) // 2, (nh - th) // 2, (nw - tw) // 2 + tw, (nh - th) // 2 + th))


def _ken_burns(im: Image.Image, out_w: int, out_h: int, zoom: float, dx: float = 0.0, dy: float = 0.0) -> Image.Image:
    cw = max(16, int(round(out_w / zoom)))
    ch = max(16, int(round(out_h / zoom)))
    cx = im.width / 2 + dx * (im.width - cw) / 2
    cy = im.height / 2 + dy * (im.height - ch) / 2
    x0 = max(0, min(im.width - cw, int(round(cx - cw / 2))))
    y0 = max(0, min(im.height - ch, int(round(cy - ch / 2))))
    return im.crop((x0, y0, x0 + cw, y0 + ch)).resize((out_w, out_h), Image.BILINEAR)


def _textured_fallback(w: int, h: int, seed: int, accent_hex: str) -> Image.Image:
    rng = np.random.default_rng(1000 + seed)
    yy = np.linspace(0, 1, h)[:, None]
    xx = np.linspace(0, 1, w)[None, :]
    hx = accent_hex.lstrip("#")
    ar, ag, ab = (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)) if len(hx) == 6 else (79, 209, 255)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 8 + (ar * 0.14) * yy + 10 * np.sin(xx * 3.7 + seed)
    base[:, :, 1] = 12 + (ag * 0.14) * yy + 10 * np.cos(yy * 4.1 + seed)
    base[:, :, 2] = 20 + (ab * 0.18) * (1 - yy)
    base += rng.normal(0, 3.0, size=base.shape)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def _extract_number(text: str) -> tuple[float, str]:
    m = re.search(r"(\d[\d,\.]*)\s*(billion|million|thousand|km|miles|years|hours|days|%|au)?", text, re.I)
    if not m:
        return 0.0, ""
    try:
        val = float(m.group(1).replace(",", ""))
    except Exception:
        return 0.0, ""
    unit = (m.group(2) or "").upper()
    return val, (f" {unit}" if unit else "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--niche", default="universe")
    ap.add_argument("--duration", type=int, default=48)
    ap.add_argument("--out-dir", default="dynamic_out")
    args = ap.parse_args()

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    topic = args.topic.strip()
    niche = args.niche.strip().lower()
    target_dur = max(12, min(180, int(args.duration)))

    router_mod = _load("router", "00_model_router.py")
    outlier_mod = _load("outlier", "00_outlier_scanner.py")
    critic_mod = _load("critic", "01_script_critic.py")
    fetcher = _load("fetcher", "03_multi_source_fetcher.py")
    fx = _load("fx", "04_fx_layers.py")
    tts_mod = _load("tts", "06_tts_captions_stitch.py")
    pkg_mod = _load("pkg", "08_packaging_seo_shorts.py")
    audio_mod = _load("audio", "02_audio_spine_v2.py")

    router = router_mod.ModelRouter()
    yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()

    # 1. Live YouTube Outlier Scan for the chosen niche
    outliers: list[dict[str, Any]] = []
    outlier_meta: dict[str, Any] = {"ok": False, "source": "no_key", "count": 0}
    if yt_key:
        try:
            sc = outlier_mod.scan_niche_outliers(niche=niche, api_key=yt_key, target_sec=max(600, target_dur), top_n=5)
            outliers = sc.get("outliers") or []
            outlier_meta = {"ok": True, "source": sc.get("source"), "count": len(outliers), "top": outliers[:2]}
        except Exception as e:
            outlier_meta = {"ok": False, "source": f"err:{type(e).__name__}", "count": 0}
    print("OUTLIERS:", outlier_meta.get("ok"), outlier_meta.get("source"), outlier_meta.get("count"))

    # 2. Fresh AI Director script & dynamic beats for ANY topic/niche/duration
    bp = critic_mod.generate_director_blueprint(topic, niche, duration_sec=target_dur, outliers=outliers, router=router)
    beats = bp.get("beats") or []
    style = bp.get("visual_matrix") or {}
    accent = str(style.get("accent") or "#4FD1FF")
    print("DIRECTOR:", bp.get("model_used"), "| beats:", len(beats), "| accent:", accent)

    # 3. Build full narration from the freshly generated beats -> Live Charon TTS
    full_narration = " ".join(str(b.get("narration") or "").strip() for b in beats if b.get("narration")).strip()
    vo_wav = out_dir / "charon_vo.wav"
    tts_res = tts_mod.synthesize_charon_tts(full_narration, vo_wav)
    print("TTS:", tts_res.get("ok"), tts_res.get("model"), tts_res.get("voice"), tts_res.get("duration_sec"))

    if tts_res.get("ok") and float(tts_res.get("duration_sec") or 0) > 3.0:
        total_dur = float(tts_res["duration_sec"]) + 0.5
        audio_path = vo_wav
    else:
        total_dur = float(target_dur)
        audio_path = out_dir / "drone.wav"
        audio_mod.build_dynamic_audio([total_dur / max(1, len(beats))] * max(1, len(beats)), niche, str(audio_path))

    # Proportional beat durations locked strictly to actual audio duration
    raw_sum = sum(max(1.0, float(b.get("duration_sec") or 5.0)) for b in beats) or 1.0
    beat_bounds: list[tuple[float, float, dict[str, Any]]] = []
    cur = 0.0
    for b in beats:
        bd = total_dur * (max(1.0, float(b.get("duration_sec") or 5.0)) / raw_sum)
        beat_bounds.append((cur, cur + bd, b))
        cur += bd

    # 4. Fetch fresh real archival photo for EVERY beat's own AI-written query
    w, h, fps = 1280, 720, 24
    seen_md5: set[str] = set()
    plates: list[Image.Image] = []
    asset_logs: list[dict[str, Any]] = []
    for i, b in enumerate(beats):
        q = str(b.get("search_query") or topic).strip()
        dest = str(out_dir / f"beat_{i}.jpg")
        res = fetcher.fetch_archival_image(q, niche, dest, seen_md5)
        asset_logs.append({"beat": i, "query": q, "ok": res["ok"], "source": res["source"], "reason": res["reason"]})
        if res["ok"] and res["path"]:
            im = _fit_cover(Image.open(res["path"]).convert("RGB"), int(w * 1.15), int(h * 1.15))
            im = ImageEnhance.Brightness(ImageEnhance.Contrast(im).enhance(1.12)).enhance(0.68)
        else:
            im = _textured_fallback(int(w * 1.15), int(h * 1.15), i, accent)
        plates.append(im)
        print(f"BEAT_{i}: {res['ok']} | {res['source']} | q={q[:45]}")

    # 5. Highlighted SRT + ASS captions aligned to actual audio duration
    words = tts_mod.build_weighted_word_timestamps(full_narration, total_dur - 0.3)
    cap_res = tts_mod.export_captions_srt_ass(words, out_dir / "captions.srt", out_dir / "captions.ass", words_per_chunk=4, play_res=(w, h))

    # 6. Outlier-grounded SEO, CTR Titles & Non-Repeating A/B Thumbnails
    chapters_meta = [
        {"title": str(b.get("narration") or f"Part {i+1}")[:42].rstrip(".,;:"), "duration_sec": (e - s)}
        for i, (s, e, b) in enumerate(beat_bounds)
    ]
    pack = pkg_mod.build_packaging_pack(topic, niche, chapters_meta[:6], outliers=outliers, router=router)

    # 7. Render full dynamic MP4 via direct FFmpeg pipe (ZERO hardcoded India map!)
    raw_mp4 = out_dir / "dynamic_raw.mp4"
    final_mp4 = out_dir / "uim_dynamic.mp4"
    total_frames = int(round(total_dur * fps))
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-i", str(audio_path),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
        str(raw_mp4),
    ], stdin=subprocess.PIPE)

    t0 = time.time()
    prev_small = None
    still_run = max_still = 0
    probe_idx = {int(total_frames * f) for f in (0.08, 0.24, 0.42, 0.58, 0.74, 0.90)}
    probes: list[Image.Image] = []

    for fi in range(total_frames):
        sec = fi / fps
        b_idx = len(beat_bounds) - 1
        for i, (s, e, _) in enumerate(beat_bounds):
            if s <= sec < e:
                b_idx = i
                break
        s, e, beat = beat_bounds[b_idx]
        p = max(0.0, min(1.0, (sec - s) / max(0.1, e - s)))
        fx_mode = str(beat.get("fx_mode") or "archival_pan")
        direction = 1.0 if (b_idx % 2 == 0) else -1.0
        frame = _ken_burns(plates[b_idx], w, h, 1.03 + 0.11 * p if direction > 0 else 1.14 - 0.10 * p, dx=0.12 * direction * (p - 0.5), dy=0.04 * (p - 0.5))

        nar = str(beat.get("narration") or "")
        if fx_mode == "number_counter":
            val, unit = _extract_number(str(beat.get("numeric_callout") or "") + " " + nar)
            if val > 0:
                frame = fx.render_number_counter(frame, val, suffix=unit, label=topic.upper()[:42], progress=min(1.0, p * 1.35), accent_hex=accent)
        elif fx_mode == "quote_overlay":
            frame = fx.render_quote_overlay(frame, nar[:130], attribution="ARCHIVAL RECORD", progress=min(1.0, p * 1.35), accent_hex=accent)
        elif fx_mode.startswith("doc_"):
            lbl = str(beat.get("highlight_phrase") or "EVIDENCE").strip()
            frame = fx.render_doc_fx_overlay(frame, fx_mode, label_text=lbl, progress=min(1.0, p * 1.3), accent_hex=accent)
        elif fx_mode == "timeline_bar":
            yrs = re.findall(r"\b(?:1[6-9]\d{2}|20\d{2})\b", full_narration)
            uniq_yrs = list(dict.fromkeys(yrs))[:4]
            if len(uniq_yrs) >= 2:
                frame = fx.render_timeline_bar(frame, [(y, f"Phase {k+1}") for k, y in enumerate(uniq_yrs)], progress=p, accent_hex=accent)

        arr = np.asarray(frame, dtype=np.uint8)
        proc.stdin.write(arr.tobytes())
        small = arr[::16, ::16, :].astype(np.int16)
        if prev_small is not None and float(np.mean(np.abs(small - prev_small))) < 0.30:
            still_run += 1
            max_still = max(max_still, still_run)
        else:
            still_run = 0
        prev_small = small
        if fi in probe_idx:
            probes.append(frame.resize((640, 360), Image.BICUBIC))

    proc.stdin.close()
    assert proc.wait() == 0, "ffmpeg render failed"

    # Burn highlighted captions
    ass_path = str((out_dir / "captions.ass").resolve())
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(raw_mp4), "-vf", f"ass={ass_path}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", str(final_mp4),
    ], check=True)

    # Probe sheet
    sheet = Image.new("RGB", (640 * 2, 360 * 3), (6, 8, 12))
    for i, im in enumerate(probes[:6]):
        sheet.paste(im, ((i % 2) * 640, (i // 2) * 360))
    sheet.save(out_dir / "uim_dynamic_probe.jpg", quality=88)

    # Slice 1st strong Short (25-35s capped)
    short_mp4 = out_dir / "uim_dynamic_short.mp4"
    short_dur = min(30.0, max(5.0, total_dur * 0.55))
    pkg_mod.slice_short_vertical(final_mp4, short_mp4, start_sec=0.0, duration_sec=short_dur, target_size=(1080, 1920))

    elapsed = round(time.time() - t0, 2)
    report = {
        "topic": topic,
        "niche": niche,
        "duration_sec": round(total_dur, 2),
        "frames": total_frames,
        "render_elapsed_sec": elapsed,
        "sec_per_frame": round(elapsed / max(1, total_frames), 3),
        "max_still_run": max_still,
        "gate_g2_pass": max_still <= 2,
        "outliers": outlier_meta,
        "director_model": bp.get("model_used"),
        "beat_fx_sequence": [b.get("fx_mode") for b in beats],
        "tts": tts_res,
        "captions": cap_res,
        "real_assets_ok": sum(1 for a in asset_logs if a["ok"]),
        "real_assets_total": len(asset_logs),
        "assets": asset_logs,
        "packaging": pack,
        "mp4_bytes": final_mp4.stat().st_size,
    }
    (out_dir / "dynamic_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("DYNAMIC_DONE:", json.dumps({
        "dur": report["duration_sec"],
        "beats": len(beats),
        "real_ok": f"{report['real_assets_ok']}/{report['real_assets_total']}",
        "g2": report["gate_g2_pass"],
        "tts": f"{tts_res.get('ok')}:{tts_res.get('model')}",
        "director": bp.get("model_used"),
    }))


if __name__ == "__main__":
    main()
