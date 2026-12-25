#!/usr/bin/env python3
"""
UniverseInMinute v3 — TRUE ZERO-TEMPLATE Bespoke Scene Engine.

STRICT PROOF GUARANTEES:
- ZERO imports from 05_hybrid_compositor.py.
- ZERO preset layout menus, ZERO round-robin, ZERO fixed templates.
- Every single beat's visual scene is a FRESH, self-contained HTML/CSS/SVG/Canvas
  animation written from scratch by Gemini Director for that exact narration beat.
- Rendered deterministically to MP4 via headless Chromium (Playwright) + FFmpeg.
- Every beat's raw generated HTML is saved in the artifact for full inspection.
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import time
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _img_to_data_uri(path: str | None) -> str:
    if not path or not os.path.exists(path):
        return ""
    raw = pathlib.Path(path).read_bytes()
    ext = pathlib.Path(path).suffix.lower().lstrip(".") or "jpeg"
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t.strip()


def _write_bespoke_beats(router, topic: str, niche: str, num_beats: int) -> list[dict[str, Any]]:
    prompt = f"""You are a senior documentary film director (MagnatesMedia / Vox / Kurzgesagt level).
Create a tight, original {num_beats}-beat documentary mini-script about: "{topic}" (niche: {niche}).

Return ONLY a valid JSON array of exactly {num_beats} objects. Each object MUST have:
- "narration": 12-18 punchy spoken words (1 distinct story beat, no fluff, no emojis).
- "visual_concept": a UNIQUE, custom visual metaphor for THIS beat (never repeat the concept of any earlier beat).
- "search_query": 2-5 concrete real-world nouns/proper nouns for an archival/science photo (ZERO style words like cinematic/dark/photo).
- "on_screen_anchor": 2-5 words or 1 real number/date to highlight visually.
- "mood_palette": 3 hex colors [background, primary_accent, secondary_accent] unique to this beat's emotion.

No markdown fences, no commentary — JSON array only."""
    data, model_used = router.generate_json(prompt, role="director", temperature=0.85, timeout=60)
    if isinstance(data, dict):
        data = data.get("beats") or list(data.values())[0] if data else []
    if not isinstance(data, list) or len(data) < 2:
        raise RuntimeError(f"Director ({model_used}) returned invalid beats JSON: {str(data)[:200]}")
    print(f"  DIRECTOR model_used={model_used} beats={len(data[:num_beats])}")
    return data[:num_beats]


def _write_bespoke_scene_html(
    router,
    beat_idx: int,
    beat: dict[str, Any],
    duration_sec: float,
    has_photo: bool,
    prior_concepts: list[str],
    topic: str,
) -> str:
    avoid = "; ".join(prior_concepts) if prior_concepts else "none yet"
    photo_instruction = (
        'Use `<img src="__PHOTO_URI__" ...>` as a real archival/visual focal element styled creatively (mask, cutout, parallax drift, glow frame, split slice, perspective tilt, or atmospheric layer — YOUR creative choice).'
        if has_photo
        else "No external photo for this beat — build a pure bespoke SVG/CSS/Canvas graphic world from scratch."
    )
    prompt = f"""You are an elite motion graphics engineer writing ONE self-contained HTML5 documentary scene (1920x1080) from scratch.

Topic: "{topic}"
Beat #{beat_idx + 1} duration: {duration_sec:.2f} seconds
Narration: "{beat['narration']}"
Visual metaphor: "{beat['visual_concept']}"
Key text/figure to show clearly inside safe margins: "{beat['on_screen_anchor']}"
Palette (use these creatively): {beat.get('mood_palette', ['#090D16', '#38BDF8', '#F59E0B'])}
MUST BE COMPLETELY DIFFERENT in composition, geometry, layout & motion from earlier beats: {avoid}

STRICT TECHNICAL RULES:
1. Return ONLY a JSON object with a single key `"html"` whose value is the complete HTML document starting with `<!DOCTYPE html>`.
2. Body is EXACTLY `width: 1920px; height: 1080px; overflow: hidden; margin: 0; position: relative;`
3. ZERO external CDNs, ZERO Google Fonts URLs, ZERO remote images (use system fonts like Georgia, 'Segoe UI', Arial, Impact, monospace).
4. {photo_instruction}
5. Build rich, original **multi-layer CSS + inline SVG** motion graphics (custom geometric diagrams, animated SVG paths/arcs/orbits/rings/grids, kinetic typography, subtle film grain/vignette, smooth depth parallax).
6. **CRITICAL FOR FRAME-BY-FRAME CAPTURE:** Do NOT rely on `requestAnimationFrame` alone. Expose a global function:
   `window.__seek(tSec)` that deterministically sets the exact visual state for timestamp `tSec` (0 <= tSec <= {duration_sec:.2f}) by updating CSS transforms/opacities/SVG `stroke-dashoffset`/element positions!
   Also run `window.__seek(0)` on load so frame 0 is immediately rich and visible.
7. Keep all important text well inside safe margins (top/bottom >= 110px, left/right >= 120px) so nothing clips!
8. Strong contrast, high readability, dark documentary cinema polish — ZERO blank screens, ZERO overlapping unreadable text."""
    last_err = ""
    for attempt in range(2):
        data, model_used = router.generate_json(prompt, role="director", temperature=0.85 if attempt == 0 else 0.55, timeout=90)
        html = ""
        if isinstance(data, dict):
            html = _strip_fences(str(data.get("html") or ""))
        if "<html" in html.lower() and "__seek" in html:
            print(f"  SCENE beat {beat_idx}: model={model_used} attempt={attempt+1} chars={len(html)}")
            return html
        last_err = f"attempt={attempt+1} model={model_used} len={len(html)} has_html={'<html' in html.lower()} has_seek={'__seek' in html}"
    raise RuntimeError(f"Beat {beat_idx} HTML generation failed: {last_err}")


def _render_html_beat_mp4(
    html_path: pathlib.Path,
    out_mp4: pathlib.Path,
    frames_dir: pathlib.Path,
    duration_sec: float,
    fps: int = 12,
    upscale_fps: int = 24,
) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = max(12, int(round(duration_sec * fps)))
    t0 = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu-sandbox"],
        )
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(html_path.resolve().as_uri(), wait_until="load", timeout=20000)
        page.wait_for_timeout(150)

        for fi in range(n_frames):
            t_sec = (fi / max(1, n_frames - 1)) * duration_sec
            page.evaluate(f"window.__seek && window.__seek({t_sec:.4f})")
            frame_file = frames_dir / f"f_{fi:04d}.jpg"
            page.screenshot(path=str(frame_file), type="jpeg", quality=92)
        browser.close()

    render_sec = time.time() - t0

    # Encode via FFmpeg to 1920x1080 @ 24fps H.264
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-i", str(frames_dir / "f_%04d.jpg"),
        "-vf", f"fps={upscale_fps},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {
        "frames_captured": n_frames,
        "capture_sec": round(render_sec, 2),
        "sec_per_frame": round(render_sec / max(1, n_frames), 3),
        "mp4_bytes": out_mp4.stat().st_size,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--niche", default="universe")
    ap.add_argument("--beats", type=int, default=3)
    ap.add_argument("--out-dir", default="/tmp/uim_bespoke_out")
    args = ap.parse_args()

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    router_mod = _load("router", "00_model_router.py")
    fetcher = _load("fetcher", "03_multi_source_fetcher.py")
    tts_mod = _load("tts", "06_tts_captions_stitch.py")

    router = router_mod.ModelRouter()
    print(f"[1/5] BESPOKE DIRECTOR: topic='{args.topic}' niche='{args.niche}' beats={args.beats}")
    beats = _write_bespoke_beats(router, args.topic, args.niche, args.beats)

    # Fetch real photos for beats (optional per beat — pure SVG/CSS works too!)
    seen_md5: set[str] = set()
    photo_uris: list[str] = []
    for idx, b in enumerate(beats):
        clean_q = fetcher.clean_subject_query(str(b.get("search_query") or args.topic), max_words=5)
        dest = str(assets_dir / f"beat_{idx:02d}.jpg")
        res = fetcher.fetch_archival_image(
            query=clean_q, niche=args.niche, dest=dest,
            seen_md5=seen_md5, allow_docs=False, fallback_topic=args.topic,
        )
        ok = bool(res.get("ok") and res.get("path"))
        print(f"  PHOTO beat {idx}: q='{clean_q}' ok={ok} src={res.get('source')}")
        photo_uris.append(_img_to_data_uri(res.get("path")) if ok else "")

    # Charon VO synthesis
    full_script = " ".join(b["narration"].strip() for b in beats)
    vo_wav = out_dir / "charon_vo.wav"
    tts_res = tts_mod.synthesize_charon_tts(full_script, str(vo_wav))
    if not tts_res.get("ok"):
        raise RuntimeError(f"Charon TTS failed: {tts_res}")
    total_dur = float(tts_res.get("duration_sec") or tts_mod.get_wav_duration_sec(str(vo_wav)) or 15.0)
    words = [max(1, len(b["narration"].split())) for b in beats]
    beat_durs = [round(total_dur * (w / sum(words)), 3) for w in words]
    beat_durs[-1] = round(max(2.0, beat_durs[-1] + (total_dur - sum(beat_durs))), 3)
    print(f"[2/5] CHARON VO: total_dur={total_dur:.2f}s beat_durs={beat_durs}")

    # Generate & render EACH beat from scratch with ZERO preset templates
    prior_concepts: list[str] = []
    beat_mp4s: list[pathlib.Path] = []
    report_beats: list[dict[str, Any]] = []
    probe_frames: list[pathlib.Path] = []

    for idx, b in enumerate(beats):
        dur = beat_durs[idx]
        html_raw = _write_bespoke_scene_html(
            router=router,
            beat_idx=idx,
            beat=b,
            duration_sec=dur,
            has_photo=bool(photo_uris[idx]),
            prior_concepts=prior_concepts,
            topic=args.topic,
        )
        prior_concepts.append(str(b.get("visual_concept", "")))
        html_final = html_raw.replace("__PHOTO_URI__", photo_uris[idx])
        html_file = out_dir / f"beat_{idx:02d}_scene.html"
        html_file.write_text(html_final, encoding="utf-8")

        frames_dir = out_dir / f"frames_{idx:02d}"
        bmp4 = out_dir / f"beat_{idx:02d}.mp4"
        print(f"[3/5] RENDER beat {idx} ({dur:.2f}s) from scratch HTML ({len(html_final)} chars)...")
        stats = _render_html_beat_mp4(html_file, bmp4, frames_dir, dur, fps=12, upscale_fps=24)
        print(f"  DONE beat {idx}: {stats}")
        beat_mp4s.append(bmp4)

        # Pick mid-frame of this beat for side-by-side proof sheet
        all_f = sorted(frames_dir.glob("f_*.jpg"))
        if all_f:
            probe_frames.append(all_f[len(all_f) // 2])
        report_beats.append({
            "beat": idx,
            "duration": dur,
            "visual_concept": b.get("visual_concept"),
            "mood_palette": b.get("mood_palette"),
            "on_screen_anchor": b.get("on_screen_anchor"),
            "html_bytes": len(html_final),
            **stats,
        })

    # Concat all bespoke beats + mux Charon VO
    concat_txt = out_dir / "concat.txt"
    concat_txt.write_text("".join(f"file '{p.resolve()}'\n" for p in beat_mp4s), encoding="utf-8")
    silent_mp4 = out_dir / "bespoke_silent.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(silent_mp4),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    final_mp4 = out_dir / "bespoke_zero_template_proof.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-i", str(silent_mp4), "-i", str(vo_wav),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(final_mp4),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Side-by-side probe sheet showing ALL bespoke beats
    from PIL import Image, ImageDraw
    if probe_frames:
        tw, th = 640, 360
        sheet = Image.new("RGB", (tw * len(probe_frames), th), (8, 8, 12))
        sd = ImageDraw.Draw(sheet)
        for i, fp in enumerate(probe_frames):
            im = Image.open(fp).convert("RGB").resize((tw, th), Image.LANCZOS)
            sheet.paste(im, (i * tw, 0))
            sd.rectangle([i * tw + 8, 8, i * tw + 165, 36], fill=(0, 0, 0))
            sd.text((i * tw + 16, 14), f"BEAT {i+1} (FRESH CODE)", fill=(56, 189, 248))
        sheet.save(out_dir / "bespoke_probe_sheet.jpg", quality=92)

    report = {
        "engine": "uim_v3_bespoke_zero_template",
        "uses_05_hybrid_compositor": False,
        "preset_layout_count": 0,
        "topic": args.topic,
        "niche": args.niche,
        "total_duration_sec": round(total_dur, 2),
        "beats": report_beats,
    }
    (out_dir / "bespoke_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("[5/5] COMPLETE:", json.dumps(report))


if __name__ == "__main__":
    main()
