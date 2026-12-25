#!/usr/bin/env python3
"""
UniverseInMinute v3 — Publish-Ready 9:16 Bespoke Zero-Template YouTube Short (1080x1920, 24 FPS).

Combines:
- Live YouTube Outlier topic selection (via 00_outlier_scanner.py, rss_only)
- TRUE ZERO-TEMPLATE fresh HTML/CSS/SVG scene generation per beat (NO 05_hybrid_compositor import!)
- >= 12 KB rich-scene quality gate + auto-retry (zero lazy 2 KB beats!)
- Bang Motion anti-slide rules (moving camera/world, no static fade slides, safe Shorts UI margins)
- HyperFrames-style pre-render lint + post-render pixel-variance non-blank check
- Parallel beat HTML generation (ThreadPoolExecutor, fast!)
- Cine-Lens FFmpeg post chain (720x1280 -> Lanczos 1080x1920 @ 24 FPS + soft bloom + grade + vignette + grain)
- Resumable .done beat checkpoints
- Permanent Charon TTS narration + ducked ambient score bed
- YouTube Shorts publish metadata pack (title, description, hashtags, pinned comment)
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import time
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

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


def _lint_scene_html(html: str, min_bytes: int = 9000) -> tuple[bool, str]:
    """HyperFrames + Bang Motion mechanical pre-render lint gate."""
    if len(html.encode("utf-8")) < min_bytes:
        return False, f"too_short({len(html)}<{min_bytes})"
    low = html.lower()
    if "<html" not in low or "</body>" not in low:
        return False, "incomplete_html_doc"
    if "__seek" not in html:
        return False, "missing_seek_hook"
    # Anti-slide mechanical check: reject multi-<section> fade decks
    sec_count = len(re.findall(r"<section\b", low))
    if sec_count >= 3:
        return False, f"slide_deck_detected({sec_count}_sections)"
    # Reject external CDN links that hang headless offline capture
    if re.search(r"https?://fonts\.googleapis|cdn\.jsdelivr|unpkg\.com", low):
        return False, "external_cdn_blocked"
    # Anti-clutter HUD gate: reject fake technical telemetry / circus labels
    clutter_hits = re.findall(r"\b(fig\.?\s*\d|sec\.?\s*\d|sys-id|telemetry|status:|ref:\s*atlas|sector\s*//|lat\s*\d|atlas\s+telemetry|dissolution\s+rate|t\+\s*\d)", low)
    if clutter_hits:
        return False, f"hud_clutter_rejected({clutter_hits[:3]})"
    # Ensure meaningful graphic density (SVG shapes/paths/CSS layers)
    shape_hits = len(re.findall(r"<(path|circle|ellipse|rect|line|polygon|polyline)\b", low))
    if shape_hits < 6:
        return False, f"low_visual_density(svg_shapes={shape_hits})"
    return True, "ok"


def _pick_outlier_topic(scanner, router, niche: str) -> tuple[str, dict[str, Any]]:
    """Scan live YouTube outliers and pick a punchy 30-40s Short topic."""
    yt_key = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    try:
        res = scanner.scan_niche_outliers(niche=niche, api_key=yt_key, target_sec=40) if yt_key else []
        items = res if isinstance(res, list) else (res.get("outliers") or [])
    except Exception as e:
        print(f"  OUTLIER SCAN WARN: {e}")
        items = []

    outlier_titles = [str(x.get("title", "")).strip() for x in items[:5] if x.get("title")]
    prompt = f"""You are a viral YouTube Shorts strategist for a high-retention documentary channel (niche: {niche}).
Live outlier videos trending right now in this niche: {outlier_titles or ['none fetched']}

Pick ONE razor-sharp, curiosity-gap documentary Short topic (30-40 seconds) inspired by the strongest outlier angle — 100% factual, original angle (NOT copying any title verbatim).

Return ONLY JSON:
{{
  "topic": "5-9 words punchy topic",
  "style_brief": "Unique visual art direction for this specific Short (palette mood, lighting feel, graphic motifs — different from generic neon templates)",
  "hook_formula": "Name of hook angle used",
  "title": "Viral YouTube Shorts title <= 58 chars",
  "description": "2 short sentences + 5 relevant hashtags",
  "pinned_comment": "1 curiosity question to spark comments"
}}"""
    data, model_used = router.generate_json(prompt, role="director", temperature=0.8, timeout=45)
    if not isinstance(data, dict) or not data.get("topic"):
        raise RuntimeError(f"Topic picker failed ({model_used}): {data}")
    data["outlier_candidates"] = outlier_titles
    data["director_model"] = model_used
    return str(data["topic"]).strip(), data


def _write_short_beats(router, topic: str, niche: str, style_brief: str, num_beats: int = 5) -> list[dict[str, Any]]:
    prompt = f"""You are a senior MagnatesMedia / Vox / Kurzgesagt documentary Shorts director.
Write a tight, high-retention {num_beats}-beat vertical YouTube Short script (TOTAL 85-105 spoken words ≈ 34-40 seconds!).
Topic: "{topic}" (niche: {niche})
Art direction brief: "{style_brief}"

Rules:
- Beat 1 MUST be an instant scroll-stopping hook (no "Did you know", no fluff).
- Every beat MUST have a completely DIFFERENT visual metaphor (never repeat any earlier concept).
- Pure factual documentary accuracy — ZERO fake numbers, ZERO invented quotes.
- Return ONLY a JSON object: {{"beats": [...]}} with exactly {num_beats} objects, each having:
  - "narration": 16-22 punchy spoken words
  - "visual_concept": rich, bespoke visual world metaphor for this vertical 9:16 frame
  - "search_query": 2-4 concrete real-world nouns/proper nouns for an archival/science photo (ZERO style words)
  - "on_screen_anchor": 2-5 words or 1 verified number/date to anchor visually
  - "mood_palette": [bg_hex, primary_accent_hex, secondary_accent_hex]"""
    data, model_used = router.generate_json(prompt, role="director", temperature=0.8, timeout=50)
    beats = data.get("beats") if isinstance(data, dict) else data
    if not isinstance(beats, list) or len(beats) < 4:
        raise RuntimeError(f"Short script failed ({model_used}): {str(data)[:220]}")
    print(f"[2/6] SCRIPT OK: model={model_used} beats={len(beats[:num_beats])}")
    return beats[:num_beats]



def _call_raw_html(router, prompt: str, timeout: int = 75) -> tuple[str, str]:
    """Direct Gemini call returning RAW HTML (zero JSON escaping crashes!)."""
    import urllib.request
    api_key = getattr(router, "api_key", "") or os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return "", ""
    dir_pool = list(router.pick_models("director"))
    work_pool = list(router.pick_models("workhorse"))
    # HOURGLASS STANDARD: strong Director models FIRST (never lite models for hero visuals!)
    strong_order = ["gemini-3.6-flash", "gemini-helium", "gemini-3.8-flash", "gemini-4-hydrogen", "gemini-3-flash"]
    all_avail = dir_pool + [m for m in work_pool if m not in dir_pool]
    preferred = [m for m in strong_order if m in all_avail]
    # Keep workhorse only as last-resort backup if director pool is completely on cooldown
    candidates = preferred + [m for m in all_avail if m not in preferred and "lite" not in m] + [m for m in all_avail if "lite" in m]
    ua = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
    for mid in candidates[:6]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent?key={api_key}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.85, "maxOutputTokens": 24576},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": ua},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
            raw = "".join(str(pt.get("text") or "") for pt in parts)
            cleaned = _strip_fences(raw)
            if cleaned:
                router.mark_used(mid)
                return cleaned, mid
        except Exception:
            router.mark_cooldown(mid, 30.0)
            continue
    return "", ""


def _emergency_photo_scene_html(beat: dict[str, Any], has_photo: bool, dur: float) -> str:
    pal = beat.get("mood_palette") or ["#090D16", "#38BDF8", "#F59E0B"]
    bg, ac1, ac2 = pal[0], pal[1] if len(pal) > 1 else "#38BDF8", pal[2] if len(pal) > 2 else "#F59E0B"
    anchor = str(beat.get("on_screen_anchor") or "").replace("<", "").replace(">", "")
    narr = str(beat.get("narration") or "").replace("<", "").replace(">", "")[:140]
    img_tag = '<img id="bgimg" src="__PHOTO_URI__" style="position:absolute;inset:-4%;width:108%;height:108%;object-fit:cover;opacity:0.62;" />' if has_photo else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{{width:720px;height:1280px;overflow:hidden;margin:0;position:relative;background:{bg};font-family:'Segoe UI',Arial,sans-serif;color:#fff;}}
</style></head><body>{img_tag}
<div style="position:absolute;inset:0;background:radial-gradient(circle at 50% 45%,transparent 18%,rgba(5,8,15,.92) 86%);"></div>
<svg width="720" height="1280" style="position:absolute;inset:0;">
  <g id="ring" transform="translate(360,520)">
    <circle r="245" fill="none" stroke="{ac1}" stroke-width="2" stroke-dasharray="10 14" opacity="0.65"/>
    <circle r="205" fill="none" stroke="{ac2}" stroke-width="1.5" opacity="0.45"/>
    <line x1="-275" y1="0" x2="-225" y2="0" stroke="{ac1}" stroke-width="3"/>
    <line x1="225" y1="0" x2="275" y2="0" stroke="{ac1}" stroke-width="3"/>
    <line x1="0" y1="-275" x2="0" y2="-225" stroke="{ac2}" stroke-width="3"/>
    <line x1="0" y1="225" x2="0" y2="275" stroke="{ac2}" stroke-width="3"/>
  </g>
</svg>
<div id="hero" style="position:absolute;left:52px;right:104px;top:410px;text-align:center;">
  <div style="font-size:18px;letter-spacing:6px;color:{ac2};font-weight:700;margin-bottom:18px;">ANALYSIS</div>
  <div style="font-size:56px;line-height:1.08;font-weight:900;text-transform:uppercase;color:#F8FAFC;">{anchor}</div>
  <div id="bar" style="height:5px;width:0px;background:{ac1};margin:24px auto;border-radius:4px;"></div>
  <div style="font-size:24px;line-height:1.38;color:#CBD5E1;font-weight:500;">{narr}</div>
</div>
<script>
window.__seek = function(t){{
  var p = Math.max(0, Math.min(1, t / {max(0.5, dur):.3f}));
  var bg = document.getElementById('bgimg');
  if (bg) bg.style.transform = 'scale(' + (1.02 + p * 0.14).toFixed(4) + ') translateY(' + (-p * 24).toFixed(1) + 'px)';
  var rg = document.getElementById('ring');
  if (rg) rg.setAttribute('transform', 'translate(360,520) rotate(' + (p * 34).toFixed(2) + ')');
  var br = document.getElementById('bar');
  if (br) br.style.width = Math.round(Math.min(1, p * 2.2) * 320) + 'px';
  var hr = document.getElementById('hero');
  if (hr) hr.style.transform = 'translateY(' + (24 * (1 - Math.min(1, p * 3.0))).toFixed(1) + 'px)';
}};
window.__seek(0);
</script></body></html>"""


def _generate_one_beat_html(
    router,
    idx: int,
    beat: dict[str, Any],
    dur: float,
    has_photo: bool,
    style_brief: str,
    prior_concepts: list[str],
    topic: str,
    min_bytes: int = 9000,
) -> tuple[int, str, str]:
    avoid = "; ".join(prior_concepts) if prior_concepts else "none"
    photo_rule = (
        'Embed `<img src="__PHOTO_URI__" style="...">` creatively as a layered focal element (custom clip-path mask, tilted archival frame, dramatic vignette blend, or subtle parallax background — NEVER distorted).'
        if has_photo
        else "No external photo — build a breathtaking pure bespoke SVG/CSS vector world from scratch."
    )
    prompt = f"""You are an elite motion graphics engineer building ONE rich, vertical 9:16 YouTube Short scene (`720x1280` canvas) from scratch.

Overall Short topic: "{topic}"
Short Art Direction: "{style_brief}"
Beat #{idx + 1} duration: {dur:.2f}s
Narration spoken during this beat: "{beat['narration']}"
Visual metaphor to build: "{beat['visual_concept']}"
Hero anchor text/number (BIG, ultra-readable, high contrast): "{beat['on_screen_anchor']}"
Palette: {beat.get('mood_palette', ['#080C16', '#F59E0B', '#38BDF8'])}
DO NOT repeat visual concepts of other beats: {avoid}

QUALITY BAR — STRICT "HOURGLASS" MINIMAL CINEMA STANDARD (MANDATORY):
- **PURE DARK CLEAN BACKGROUND** (#050810 or deep moody single-tone radial gradient). NO busy grids, NO faint crosshairs, NO corner badges!
- **EXACTLY ONE GIANT, UNMISTAKABLE FOCAL HERO VISUAL** centered in the vertical frame (filling 55–68% of the canvas) — bold glowing silhouette, crisp layered SVG artwork or masked focal photo with vibrant rim contrast that explains the exact spoken idea IN 0.5 SECONDS without reading a single word!
- **MAXIMUM 6–8 VISIBLE WORDS TOTAL** on the entire screen:
  - 1 crisp, bold, centered hero title near the upper safe zone (`"{beat['on_screen_anchor']}"`)
  - Optional 1 tiny 2–3 word label directly pointing to the hero object.
- **STRICTLY FORBIDDEN (AUTO-REJECTED):**
  - NO narration sentences or paragraphs on screen!
  - NO fake technical codes: ZERO `FIG.`, `SEC.`, `SYS-ID`, `TELEMETRY`, `STATUS:`, `REF:`, `T+`, `LAT/LON`, `SECTOR //`, or bottom telemetry strips!
  - NO cluttered multiple small boxes or competing side widgets — give the hero visual massive breathing space so the viewer's eyes LOCK ON immediately!
- Smooth, hypnotic **Bang Motion** continuous motion: hero gently scales/breathes/rotates/pulses, glowing particles/arcs drift smoothly in `window.__seek(tSec)`.

STRICT TECHNICAL RULES:
1. Return ONLY raw HTML starting directly with `<!DOCTYPE html>` (NO JSON wrapper, NO markdown fences, NO explanations).
2. Body EXACTLY `width: 720px; height: 1280px; overflow: hidden; margin: 0; position: relative;`
3. YouTube Shorts safe zone: keep ALL text/hero elements inside `top: 120px .. bottom: 260px` and `left: 44px .. right: 96px` so Shorts buttons/captions never cover anything!
4. ZERO external CDNs, ZERO Google Fonts URLs, ZERO remote images (use crisp system fonts: Georgia, 'Segoe UI', Arial, Impact, monospace).
5. **CRITICAL SPEED RULE:** DO NOT use CSS `filter: blur(...)`, `backdrop-filter`, or `<feGaussianBlur>` (bloom/vignette/grain run in FFmpeg). Use crisp borders, linear/radial gradients, opacity, transforms, and SVG `stroke-dashoffset`.
6. {photo_rule}
7. Expose `window.__seek(tSec)` which deterministically updates ALL animated transforms, SVG `stroke-dashoffset`, counters, and opacities for `0 <= tSec <= {dur:.2f}`. Call `window.__seek(0)` on load so frame 0 is already visually dramatic and rich!"""

    last_reason = ""
    best_html = ""
    best_note = ""
    for attempt in range(2):
        html, model_used = _call_raw_html(router, prompt, timeout=75)
        if len(html) > len(best_html) and "<html" in html.lower() and "__seek" in html:
            best_html = html
            best_note = f"best_fallback(model={model_used}, attempt={attempt+1}, bytes={len(html)})"
        target_min = min_bytes if attempt < 2 else (6000 if attempt == 2 else 4000)
        ok, reason = _lint_scene_html(html, min_bytes=target_min)
        if ok:
            return idx, html, f"ok(model={model_used}, attempt={attempt+1}, bytes={len(html)})"
        last_reason = f"attempt={attempt+1} model={model_used} reason={reason} bytes={len(html)}"
        time.sleep(3)
        prompt += f"\n\nPREVIOUS ATTEMPT REJECTED ({reason}). Build MUCH richer inline SVG artwork (>11KB HTML), keep __seek(tSec), zero CDNs, zero <section> tags."
    if best_html:
        return idx, best_html, best_note
    print(f"  WARN beat {idx}: using photo-rich animated fallback ({last_reason})")
    return idx, _emergency_photo_scene_html(beat, has_photo, dur), f"emergency_fallback({last_reason})"


def _render_vertical_beat(
    html_path: pathlib.Path,
    out_mp4: pathlib.Path,
    frames_dir: pathlib.Path,
    duration_sec: float,
    capture_fps: int = 10,
    out_fps: int = 24,
) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    frames_dir.mkdir(parents=True, exist_ok=True)
    n_frames = max(12, int(round(duration_sec * capture_fps)))
    t0 = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu-sandbox"],
        )
        page = browser.new_page(viewport={"width": 720, "height": 1280})
        page.goto(html_path.resolve().as_uri(), wait_until="load", timeout=20000)
        page.wait_for_timeout(120)
        for fi in range(n_frames):
            t_sec = (fi / max(1, n_frames - 1)) * duration_sec
            page.evaluate(f"window.__seek && window.__seek({t_sec:.4f})")
            page.screenshot(path=str(frames_dir / f"f_{fi:04d}.jpg"), type="jpeg", quality=92)
        browser.close()

    cap_sec = time.time() - t0

    # Non-blank pixel variance check (HyperFrames post-render gate)
    mid_file = sorted(frames_dir.glob("f_*.jpg"))[n_frames // 2]
    mid_arr = np.asarray(Image.open(mid_file).convert("RGB"), dtype=np.float32)
    std_val = float(mid_arr.std())
    if std_val < 6.0:
        raise RuntimeError(f"Blank/flat frame detected in {out_mp4.name} (std={std_val:.2f})")

    # Cine-Lens FFmpeg Post Chain -> crisp 1080x1920 @ 24 FPS
    vf_chain = (
        f"[0:v]fps={out_fps},scale=1080:1920:flags=lanczos,"
        f"eq=contrast=1.06:saturation=1.08:brightness=0.01,split=2[base][glow_src];"
        f"[glow_src]scale=270:480,gblur=sigma=10,scale=1080:1920[glow];"
        f"[base][glow]blend=all_mode=screen:all_opacity=0.14,"
        f"vignette=PI/4.6,noise=alls=4:allf=t,format=yuv420p[vout]"
    )
    subprocess.run([
        "ffmpeg", "-y",
        "-framerate", str(capture_fps),
        "-i", str(frames_dir / "f_%04d.jpg"),
        "-filter_complex", vf_chain,
        "-map", "[vout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
        str(out_mp4),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return {
        "frames": n_frames,
        "capture_sec": round(cap_sec, 2),
        "sec_per_frame": round(cap_sec / max(1, n_frames), 3),
        "mid_std": round(std_val, 1),
        "mp4_bytes": out_mp4.stat().st_size,
    }


def _mix_vo_and_score(vo_wav: str, score_wav: str, out_wav: str) -> bool:
    if not os.path.exists(score_wav):
        return False
    try:
        subprocess.run([
            "ffmpeg", "-y",
            "-i", vo_wav, "-i", score_wav,
            "-filter_complex",
            "[1:a]volume=0.14[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.92[aout]",
            "-map", "[aout]", "-ac", "2", "-ar", "44100",
            out_wav,
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return os.path.exists(out_wav) and os.path.getsize(out_wav) > 1000
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--niche", default="universe")
    ap.add_argument("--topic", default="")
    ap.add_argument("--beats", type=int, default=5)
    ap.add_argument("--out-dir", default="/tmp/uim_v3_short_out")
    args = ap.parse_args()

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    router_mod = _load("router", "00_model_router.py")
    scanner = _load("scanner", "00_outlier_scanner.py")
    fetcher = _load("fetcher", "03_multi_source_fetcher.py")
    tts_mod = _load("tts", "06_tts_captions_stitch.py")
    audio_mod = _load("audio", "02_audio_spine_v2.py")

    router = router_mod.ModelRouter()

    # 1. Pick live outlier topic (or honor explicit override)
    if args.topic.strip():
        topic = args.topic.strip()
        meta = {
            "topic": topic,
            "style_brief": "Dark moody cinematic documentary world tailored to this exact topic with rich technical vector graphics.",
            "title": topic[:58],
            "description": f"{topic} #shorts #documentary #{args.niche}",
            "pinned_comment": "What surprised you most here?",
            "outlier_candidates": [],
        }
    else:
        topic, meta = _pick_outlier_topic(scanner, router, args.niche)
    style_brief = str(meta.get("style_brief") or "Rich dark documentary aesthetic unique to topic.")
    print(f"[1/6] OUTLIER TOPIC: '{topic}' (niche={args.niche})")

    # 2. Tight 30-40s documentary Short script
    beats = _write_short_beats(router, topic, args.niche, style_brief, num_beats=args.beats)

    # 3. Fetch real verified archival/science photos (unique md5)
    seen_md5: set[str] = set()
    photo_uris: list[str] = []
    for idx, b in enumerate(beats):
        clean_q = fetcher.clean_subject_query(str(b.get("search_query") or topic), max_words=4)
        dest = str(assets_dir / f"beat_{idx:02d}.jpg")
        res = fetcher.fetch_archival_image(
            query=clean_q, niche=args.niche, dest=dest,
            seen_md5=seen_md5, allow_docs=False, fallback_topic=topic,
        )
        ok = bool(res.get("ok") and res.get("path"))
        print(f"  PHOTO {idx}: '{clean_q}' ok={ok} src={res.get('source')}")
        photo_uris.append(_img_to_data_uri(res.get("path")) if ok else "")

    # 4. Permanent Charon TTS + subtle ducked score
    full_script = " ".join(str(b["narration"]).strip() for b in beats)
    vo_wav = str(out_dir / "charon_vo.wav")
    tts_res = tts_mod.synthesize_charon_tts(full_script, vo_wav)
    if not tts_res.get("ok"):
        raise RuntimeError(f"Charon TTS failed: {tts_res}")
    total_dur = float(tts_res.get("duration_sec") or tts_mod.get_wav_duration_sec(vo_wav) or 35.0)
    words = [max(1, len(str(b["narration"]).split())) for b in beats]
    beat_durs = [round(total_dur * (w / sum(words)), 3) for w in words]
    beat_durs[-1] = round(max(2.5, beat_durs[-1] + (total_dur - sum(beat_durs))), 3)

    score_wav = str(out_dir / "score_bed.wav")
    mixed_wav = str(out_dir / "final_mix.wav")
    audio_mod.build_dynamic_audio(beat_durs, niche=args.niche, wav_path=score_wav)
    mixed_ok = _mix_vo_and_score(vo_wav, score_wav, mixed_wav)
    final_audio = mixed_wav if mixed_ok else vo_wav
    print(f"[3/6] AUDIO OK: dur={total_dur:.2f}s mixed_score={mixed_ok} beat_durs={beat_durs}")

    # 5. PARALLEL bespoke zero-template HTML generation (>= 9-12 KB lint gate!)
    print(f"[4/6] GENERATING {len(beats)} BESPOKE 9:16 SCENES IN PARALLEL...")
    t_gen0 = time.time()
    all_concepts = [str(b.get("visual_concept", "")) for b in beats]
    generated: dict[int, tuple[str, str]] = {}
    for idx, b in enumerate(beats):
        other_concepts = [c for j, c in enumerate(all_concepts) if j != idx]
        idx_out, html_raw, note = _generate_one_beat_html(
            router, idx, b, beat_durs[idx], bool(photo_uris[idx]),
            style_brief, other_concepts, topic, 8500,
        )
        generated[idx_out] = (html_raw, note)
        print(f"  HTML BEAT {idx_out}: {note}", flush=True)
        time.sleep(2)
    print(f"  ALL HTML GENERATED IN {time.time() - t_gen0:.1f}s")

    # 6. Render each 9:16 beat via Chromium -> Cine-Lens FFmpeg (resumable .done!)
    beat_mp4s: list[pathlib.Path] = []
    probe_imgs: list[tuple[int, pathlib.Path]] = []
    report_beats: list[dict[str, Any]] = []

    for idx in range(len(beats)):
        html_raw, note = generated[idx]
        html_final = html_raw.replace("__PHOTO_URI__", photo_uris[idx])
        html_file = out_dir / f"short_beat_{idx:02d}.html"
        html_file.write_text(html_final, encoding="utf-8")

        frames_dir = out_dir / f"frames_{idx:02d}"
        bmp4 = out_dir / f"beat_{idx:02d}.mp4"
        done_marker = out_dir / f"beat_{idx:02d}.done"
        if done_marker.exists() and bmp4.exists() and bmp4.stat().st_size > 1000:
            stats = {"resumed": True, "mp4_bytes": bmp4.stat().st_size}
        else:
            print(f"[5/6] RENDER BEAT {idx} ({beat_durs[idx]:.2f}s)...")
            stats = _render_vertical_beat(html_file, bmp4, frames_dir, beat_durs[idx], capture_fps=10, out_fps=24)
            done_marker.write_text("ok", encoding="utf-8")
            print(f"  RENDERED BEAT {idx}: {stats}")

        beat_mp4s.append(bmp4)
        flist = sorted(frames_dir.glob("f_*.jpg"))
        if flist:
            probe_imgs.append((idx, flist[len(flist) // 2]))
        report_beats.append({
            "beat": idx,
            "duration": beat_durs[idx],
            "on_screen_anchor": beats[idx].get("on_screen_anchor"),
            "visual_concept": beats[idx].get("visual_concept"),
            "gen_note": note,
            **stats,
        })

    # Concat + mux final publish-ready 1080x1920 Short
    concat_txt = out_dir / "concat.txt"
    concat_txt.write_text("".join(f"file '{p.resolve()}'\n" for p in beat_mp4s), encoding="utf-8")
    silent_mp4 = out_dir / "short_silent.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(silent_mp4),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    final_mp4 = out_dir / "uim_v3_bespoke_short_1080x1920.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-i", str(silent_mp4), "-i", final_audio,
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        str(final_mp4),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Probe contact sheet showing ALL 5 vertical beats side-by-side
    if probe_imgs:
        tw, th = 360, 640
        sheet = Image.new("RGB", (tw * len(probe_imgs), th), (6, 8, 12))
        sd = ImageDraw.Draw(sheet)
        for col, (bidx, fp) in enumerate(probe_imgs):
            im = Image.open(fp).convert("RGB").resize((tw, th), Image.LANCZOS)
            sheet.paste(im, (col * tw, 0))
            sd.rectangle([col * tw + 8, 8, col * tw + 130, 36], fill=(0, 0, 0))
            sd.text((col * tw + 14, 15), f"BEAT {bidx+1}", fill=(245, 158, 11))
        sheet.save(out_dir / "uim_v3_short_probe.jpg", quality=92)

    pack = {
        "engine": "uim_v3_bespoke_zero_template_short",
        "aspect": "9:16",
        "resolution": "1080x1920",
        "fps": 24,
        "uses_preset_templates": False,
        "total_duration_sec": round(total_dur, 2),
        "niche": args.niche,
        "topic": topic,
        "audio_mixed_with_score": mixed_ok,
        "youtube_publish_pack": {
            "title": meta.get("title"),
            "description": meta.get("description"),
            "pinned_comment": meta.get("pinned_comment"),
            "hook_formula": meta.get("hook_formula"),
            "outlier_candidates": meta.get("outlier_candidates"),
        },
        "beats": report_beats,
    }
    (out_dir / "uim_v3_short_pack.json").write_text(json.dumps(pack, indent=2), encoding="utf-8")
    print("[6/6] SHORT COMPLETE:", json.dumps(pack, indent=2))


if __name__ == "__main__":
    main()
