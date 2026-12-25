"""UniverseInMinute v2.3 — Complete End-to-End Live Proof Runner.

Proves ALL pillars live with real API keys in ONE run:
1. Live YouTube Data API v3 Outlier Scan (RSS-first + VPH + Outlier Multiplier + VSR)
2. Live AI Director Script Blueprint via 00_model_router.py (free pool rotation)
3. Live Charon TTS Narration via 06_tts_captions_stitch.py (4-model free rotation)
4. Live Highlighted Word Captions (SRT + ASS burned onto real MP4!)
5. Live Outlier-Grounded Packaging Pack (A/B Titles, Non-Repeating Thumbnail Text, SEO, Pinned Comment)
6. Live Real Georeferenced Natural Earth Map + Real Archival Photo MP4 + 9:16 Vertical Short Slice
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import time
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

HERE = pathlib.Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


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


def main() -> None:
    out_dir = pathlib.Path("proof_out")
    out_dir.mkdir(parents=True, exist_ok=True)
    topic = "India's Exact 3,214 KM North-South Span"
    niche = "history"

    router_mod = _load("router", "00_model_router.py")
    outlier_mod = _load("outlier", "00_outlier_scanner.py")
    critic_mod = _load("critic", "01_script_critic.py")
    fetcher = _load("fetcher", "03_multi_source_fetcher.py")
    fx = _load("fx", "04_fx_layers.py")
    geo_mod = _load("geo", "04_real_geo_map.py")
    tts_mod = _load("tts", "06_tts_captions_stitch.py")
    pkg_mod = _load("pkg", "08_packaging_seo_shorts.py")
    audio_mod = _load("audio", "02_audio_spine_v2.py")

    router = router_mod.ModelRouter()
    yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()

    # 1. Live YouTube Outlier Scan (if YOUTUBE_API_KEY present)
    outliers_res: dict[str, Any] = {"ok": False, "source": "skipped_no_key", "outliers": []}
    if yt_key:
        try:
            scan = outlier_mod.scan_niche_outliers(niche=niche, api_key=yt_key, target_sec=900, top_n=5)
            outliers_res = {"ok": True, **scan}
        except Exception as e:
            outliers_res = {"ok": False, "error": f"{type(e).__name__}:{str(e)[:120]}", "outliers": []}
    print("OUTLIERS_STATUS:", outliers_res.get("ok"), outliers_res.get("source"), "count=", len(outliers_res.get("outliers", [])))

    # 2. Live AI Director Blueprint
    bp = critic_mod.generate_director_blueprint(topic, niche, duration_sec=18, outliers=outliers_res.get("outliers"), router=router)
    print("DIRECTOR_MODEL:", bp.get("model_used"), "beats=", len(bp.get("beats", [])))

    # 3. Live Charon TTS Narration (short crisp 2-sentence documentary narration)
    narration = (
        "From the frozen ridge of the Himalayas down to Kanyakumari, India spans exactly 3,214 kilometers. "
        "Aligned to verified satellite geometry, every coastline and border tells a story few maps get right."
    )
    vo_wav = out_dir / "charon_vo.wav"
    tts_res = tts_mod.synthesize_charon_tts(narration, vo_wav)
    print("TTS_STATUS:", tts_res)

    if tts_res.get("ok") and tts_res.get("duration_sec", 0) > 2.0:
        dur_total = max(6.0, min(28.0, float(tts_res["duration_sec"]) + 0.6))
        final_audio = vo_wav
    else:
        # Cleanly report fallback to tension drone if TTS key missing/throttled
        dur_total = 14.0
        final_audio = out_dir / "fallback_drone.wav"
        audio_mod.build_dynamic_audio([dur_total * 0.45, dur_total * 0.55], niche, str(final_audio))

    # 4. Word-accurate SRT + ASS highlighted captions
    words = tts_mod.build_weighted_word_timestamps(narration, dur_total - 0.3)
    cap_res = tts_mod.export_captions_srt_ass(
        words,
        out_dir / "proof_captions.srt",
        out_dir / "proof_captions.ass",
        words_per_chunk=4,
        play_res=(1280, 720),
    )

    # 5. Live Packaging / SEO / Non-Repeating A/B Thumbnail Specs
    pack = pkg_mod.build_packaging_pack(
        topic,
        niche,
        chapters=[
            {"title": "From the Himalayas to the Ocean", "duration_sec": dur_total * 0.45},
            {"title": "Verified Satellite Geometry", "duration_sec": dur_total * 0.55},
        ],
        outliers=outliers_res.get("outliers"),
        router=router,
    )
    print("PACK_MODEL:", pack.get("model_used"), "| TITLE:", pack.get("recommended_title"))

    # 6. Render real georeferenced India map + NASA Himalayas photo + burned-in ASS captions + real Charon audio
    w, h, fps = 1280, 720, 24
    total_frames = int(round(dur_total * fps))
    seen_md5: set[str] = set()
    ev0 = fetcher.fetch_archival_image("Mount Everest Himalayas", "history", str(out_dir / "ev0.jpg"), seen_md5)
    if ev0["ok"] and ev0["path"]:
        plate0 = _fit_cover(Image.open(ev0["path"]).convert("RGB"), int(w * 1.15), int(h * 1.15))
        plate0 = ImageEnhance.Brightness(ImageEnhance.Contrast(plate0).enhance(1.12)).enhance(0.68)
    else:
        plate0 = Image.new("RGB", (int(w * 1.15), int(h * 1.15)), (14, 20, 32))

    cache_dir = pathlib.Path("/tmp/geo_cache")
    geo_path = geo_mod._download(geo_mod.GEOJSON_URLS, cache_dir / "ne_50m_countries.geojson", min_bytes=200_000)
    ras_path = geo_mod._download(geo_mod.RASTER_URLS, cache_dir / "nasa_blue_marble_4326.jpg", min_bytes=150_000)
    geo = json.loads(geo_path.read_text(encoding="utf-8"))
    world = Image.open(ras_path).convert("RGB")
    india_rings = geo_mod._extract_country_rings(geo, "India")
    bg_in, to_px = geo_mod._crop_region(world, (52.0, 2.0, 114.0, 39.0), (w, h))
    bg_mono = ImageEnhance.Contrast(ImageEnhance.Brightness(ImageEnhance.Color(bg_in).enhance(0.10)).enhance(0.74)).enhance(1.25)

    raw_mp4 = out_dir / "proof_nocap.mp4"
    final_mp4 = out_dir / "uim_v23_full_proof.mp4"
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-i", str(final_audio),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
        str(raw_mp4),
    ], stdin=subprocess.PIPE)

    t0 = time.time()
    split_s = dur_total * 0.42
    probe_idx = {int(total_frames * f) for f in (0.15, 0.55, 0.85)}
    probes: list[Image.Image] = []
    for fi in range(total_frames):
        sec = fi / fps
        if sec < split_s:
            p = sec / max(0.1, split_s)
            frame = _ken_burns(plate0, w, h, 1.02 + 0.12 * p, dx=0.10 * (p - 0.5), dy=0.04)
            frame = fx.render_number_counter(frame, 3214, suffix=" KM", label="HIMALAYAS TO KANYAKUMARI", progress=min(1.0, p * 1.3), accent_hex="#FACC15")
        else:
            p = (sec - split_s) / max(0.1, dur_total - split_s)
            t = _ease_out(p)
            painted = geo_mod._paint_country(bg_mono.convert("RGBA"), india_rings, to_px, "#38BDF8", fill_alpha=int(88 * min(1.0, t * 1.4)), border_width=2, white_border=True)
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            pt_n, pt_s = to_px(76.95, 35.67), to_px(77.54, 8.08)
            pt_w, pt_e = to_px(68.18, 23.71), to_px(97.02, 28.28)
            geo_mod._draw_dashed(d, pt_n, (pt_n[0] + (pt_s[0] - pt_n[0]) * t, pt_n[1] + (pt_s[1] - pt_n[1]) * t), (239, 68, 68, 245), width=4)
            geo_mod._draw_dashed(d, pt_w, (pt_w[0] + (pt_e[0] - pt_w[0]) * t, pt_w[1] + (pt_e[1] - pt_w[1]) * t), (34, 197, 94, 245), width=4)
            if p > 0.35:
                mid_ns = ((pt_n[0] + pt_s[0]) / 2, (pt_n[1] + pt_s[1]) / 2)
                geo_mod._draw_callout(d, mid_ns, (mid_ns[0] + 55, mid_ns[1] - 12), "3,214 KM", (250, 204, 21), side="right", font_size=21)
                geo_mod._draw_callout(d, pt_s, (pt_s[0] + 45, pt_s[1] + 22), "KANYAKUMARI", (250, 204, 21), side="right", font_size=19)
            frame = _ken_burns(Image.alpha_composite(painted, ov).convert("RGB"), w, h, 1.0 + 0.08 * p, dy=-0.04 * p)
        proc.stdin.write(np.asarray(frame, dtype=np.uint8).tobytes())
        if fi in probe_idx:
            probes.append(frame.resize((640, 360), Image.BICUBIC))
    proc.stdin.close()
    assert proc.wait() == 0, "ffmpeg raw render failed"

    # Burn highlighted ASS captions onto final MP4
    ass_escaped = str((out_dir / "proof_captions.ass").resolve())
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(raw_mp4),
        "-vf", f"ass={ass_escaped}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart",
        str(final_mp4),
    ], check=True)

    # Grab 1 frame WITH burned captions for visual QA
    cap_frame = out_dir / "proof_caption_check.jpg"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{dur_total * 0.65:.2f}", "-i", str(final_mp4), "-frames:v", "1", str(cap_frame),
    ], check=True)

    # Auto-slice vertical Short
    short_mp4 = out_dir / "uim_v23_proof_short.mp4"
    short_res = pkg_mod.slice_short_vertical(final_mp4, short_mp4, start_sec=split_s, duration_sec=max(3.0, dur_total - split_s), target_size=(1080, 1920))

    summary = {
        "duration_sec": round(dur_total, 2),
        "render_elapsed_sec": round(time.time() - t0, 2),
        "outliers": {"ok": outliers_res.get("ok"), "source": outliers_res.get("source"), "count": len(outliers_res.get("outliers", [])), "top": (outliers_res.get("outliers") or [])[:2]},
        "director_model": bp.get("model_used"),
        "tts": tts_res,
        "captions": cap_res,
        "packaging": pack,
        "archival_asset": ev0,
        "short_slice": short_res,
        "mp4_bytes": final_mp4.stat().st_size,
    }
    (out_dir / "full_proof_report.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("FULL_PROOF_DONE:", json.dumps({"dur": summary["duration_sec"], "tts_ok": tts_res.get("ok"), "tts_model": tts_res.get("model"), "director": summary["director_model"], "outliers_ok": outliers_res.get("ok"), "outliers_count": len(outliers_res.get("outliers", []))}))


if __name__ == "__main__":
    main()
