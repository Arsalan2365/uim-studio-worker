#!/usr/bin/env python3
"""
uim_v2/16_orchestrator_60min.py
-------------------------------
End-to-end 60-minute documentary orchestrator wiring Stages 2-7:
  - Stage 2: 2-half blueprint planning (0-30m / 30-60m) with VisualBudgetGuard (40 RPD)
  - Stage 3: Smart documentary webpage screenshot capture (domain-only URL, animated reveals,
             <=15% cap, zero back-to-back SS, color-harmonized evidence card)
  - Stage 4: Unified anti-repeat world ledger (MD5 + dHash, kinetic text & camera rotation)
  - Stage 5: Continuous-world HTML generation + lint + Playwright/FFmpeg 24 FPS chapter render
  - Stage 6: Charon TTS narration + weighted SRT/ASS captions + lossless chapter stitch
  - Stage 7: Thumbnail color QA gate + handoff_state.json resume support + publish_pack.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import pathlib
import sys
import subprocess
import urllib.parse
from datetime import datetime, timezone
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent


def _load_mod(name: str, filename: str):
    path = HERE / filename
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load module: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def extract_clean_domain(url: str) -> str:
    """Return ONLY the bare domain name (e.g. 'nasa.gov'), never full path/query."""
    raw = (url or "").strip()
    if not raw:
        return "source.org"
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    host = (parsed.netloc or parsed.path.split("/")[0]).lower().strip()
    if host.startswith("www."):
        host = host[4:]
    return host or "source.org"


def build_ss_reveal_snippet(
    domain: str,
    headline: str,
    highlight_phrase: str,
    reveal_style: str,
    color_sys: dict[str, Any],
    aspect: str = "16:9",
) -> str:
    """Build a documentary-style animated screenshot evidence card with domain-only header.

    Supports all 6 rotating reveal styles from UnifiedAntiRepeatLedger so screenshots
    never feel templated or raw.
    """
    primary = color_sys.get("primary_hex", "#0D0D0D")
    secondary = color_sys.get("secondary_hex", "#E2E2E2")
    accent = color_sys.get("accent_hex", "#E1251B")
    w, h = (1920, 1080) if aspect == "16:9" else (1080, 1920)

    style_css = {
        "dim_spotlight_zoom": (
            "@keyframes uimSsReveal { 0%{transform:scale(1.0);filter:brightness(0.55);} "
            "100%{transform:scale(1.06);filter:brightness(1.0);} }"
        ),
        "lift_and_pop_quote": (
            "@keyframes uimSsReveal { 0%{transform:translateY(26px) scale(0.96);opacity:0.35;} "
            "100%{transform:translateY(0) scale(1.0);opacity:1;} }"
        ),
        "mask_wipe_reveal": (
            "@keyframes uimSsReveal { 0%{clip-path:inset(0 100% 0 0);} "
            "100%{clip-path:inset(0 0 0 0);} }"
        ),
        "pen_underline_draw": (
            "@keyframes uimSsReveal { 0%{background-size:0% 4px;} "
            "100%{background-size:100% 4px;} }"
        ),
        "hand_bracket_circle": (
            "@keyframes uimSsReveal { 0%{outline:2px solid transparent;transform:scale(0.98);} "
            "100%{outline:2px solid " + accent + ";transform:scale(1.02);} }"
        ),
        "accent_sweep_once": (
            "@keyframes uimSsReveal { 0%{background-position:-100% 0;} "
            "100%{background-position:0 0;} }"
        ),
    }
    kf = style_css.get(reveal_style, style_css["dim_spotlight_zoom"])
    safe_domain = domain.replace("<", "").replace(">", "")
    safe_head = headline.replace("<", "&lt;").replace(">", "&gt;")
    safe_hl = highlight_phrase.replace("<", "&lt;").replace(">", "&gt;")

    if safe_hl and safe_hl in safe_head:
        body_html = safe_head.replace(
            safe_hl,
            f'<span class="uim-hl">{safe_hl}</span>',
            1,
        )
    else:
        body_html = f'{safe_head} <span class="uim-hl">{safe_hl}</span>'.strip()

    return (
        f'<div class="uim-ss-stage" data-reveal="{reveal_style}" '
        f'style="width:{w}px;height:{h}px;background:{primary};color:{secondary};'
        f'display:flex;align-items:center;justify-content:center;font-family:Inter,Arial,sans-serif;">'
        f'<style>{kf}'
        f'.uim-ss-card{{max-width:78%;background:rgba(226,226,226,0.06);'
        f'border:1px solid rgba(226,226,226,0.18);border-radius:18px;padding:42px 52px;'
        f'box-shadow:0 30px 80px rgba(0,0,0,0.55);animation:uimSsReveal 1.2s ease-out forwards;}}'
        f'.uim-ss-domain{{font-size:20px;letter-spacing:0.12em;text-transform:uppercase;'
        f'color:{accent};margin-bottom:20px;font-weight:700;}}'
        f'.uim-ss-body{{font-size:44px;line-height:1.32;font-weight:600;color:{secondary};}}'
        f'.uim-hl{{border-bottom:4px solid {accent};padding-bottom:3px;}}'
        f'</style>'
        f'<div class="uim-ss-card">'
        f'<div class="uim-ss-domain">{safe_domain}</div>'
        f'<div class="uim-ss-body">{body_html}</div>'
        f'</div></div>'
    )


def capture_doc_screenshot(
    url: str,
    out_png: pathlib.Path,
    headline: str,
    highlight_phrase: str,
    ledger,
    color_sys: dict[str, Any],
    aspect: str = "16:9",
    world_index: int = 0,
    total_worlds: int = 60,
    last_was_ss: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Capture a documentary webpage screenshot if SS quota & spacing allow.

    Enforces:
      - <=15% max SS ratio (max 9 per 60 worlds)
      - zero back-to-back SS worlds
      - domain-only URL label (no raw path/query/browser clutter)
      - rotating reveal animation style via UnifiedAntiRepeatLedger
      - soft color harmonization into the video's 60/30/10 world palette
    """
    domain = extract_clean_domain(url)
    reveal_style = "dim_spotlight_zoom"
    if hasattr(ledger, "allow_and_pick_ss_style"):
        can_use, picked = ledger.allow_and_pick_ss_style(total_worlds=total_worlds, last_was_ss=last_was_ss)
        if not can_use:
            return {"used": False, "reason": str(picked), "domain": domain}
        reveal_style = str(picked)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    rendered_mode = "dry_run_card"

    if not dry_run:
        try:
            from playwright.sync_api import sync_playwright  # type: ignore

            w, h = (1280, 720) if aspect == "16:9" else (720, 1280)
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": w, "height": h})
                page.goto(url, wait_until="domcontentloaded", timeout=20000)
                page.wait_for_timeout(1200)
                page.screenshot(path=str(out_png), full_page=False)
                browser.close()
            rendered_mode = "playwright_live_capture"
        except Exception as exc:
            rendered_mode = f"card_fallback ({exc.__class__.__name__})"

    # Record usage in ledger
    if hasattr(ledger, "record_ss_use"):
        ledger.record_ss_use(world_index, reveal_style)

    # Harmonize raw PNG to world palette when file exists
    if out_png.exists():
        try:
            ul = _load_mod("uim_ledger", "15_unified_world_ledger.py")
            ul.harmonize_asset_to_world(
                str(out_png),
                str(out_png),
                kind="SS",
                mood_60=color_sys.get("mood_60") or color_sys.get("primary_hex") or "#0D0D0D",
                subject_30=color_sys.get("subject_30") or color_sys.get("secondary_hex") or "#E2E2E2",
            )
        except Exception:
            pass

    snippet_html = build_ss_reveal_snippet(
        domain=domain,
        headline=headline,
        highlight_phrase=highlight_phrase,
        reveal_style=reveal_style,
        color_sys=color_sys,
        aspect=aspect,
    )
    return {
        "used": True,
        "reason": "ok",
        "domain": domain,
        "reveal_style": reveal_style,
        "mode": rendered_mode,
        "png_path": str(out_png),
        "html_snippet": snippet_html,
    }


def _split_into_chapters(target_minutes: int = 60, chapter_minutes: int = 5) -> list[dict[str, Any]]:
    total_chapters = max(1, round(target_minutes / chapter_minutes))
    chapters = []
    for i in range(total_chapters):
        start_m = i * chapter_minutes
        end_m = min(target_minutes, (i + 1) * chapter_minutes)
        chapters.append({
            "chapter_id": f"ch{i+1:02d}",
            "index": i,
            "start_min": start_m,
            "end_min": end_m,
            "duration_min": max(1, end_m - start_m),
            "worlds_count": max(1, end_m - start_m),  # ~1 continuous 60s world per min
            "world_start": start_m,
            "world_end": end_m,
            "status": "pending",
        })
    return chapters



def _safe_slug(text: str) -> str:
    keep = "".join(ch.lower() if ch.isalnum() else "_" for ch in (text or "video"))
    while "__" in keep:
        keep = keep.replace("__", "_")
    return keep.strip("_")[:48] or "video"


def generate_chapter_script_beats(
    router,
    topic: str,
    niche: str,
    chapter_id: str,
    world_count: int,
    start_min: int,
    end_min: int,
) -> list[dict[str, Any]]:
    """Generate mature USA/UK male 30-45 explain-first beats using script_director pool ONLY."""
    prompt = (
        f"Write {world_count} documentary script beats as strict JSON array for chapter {chapter_id} "
        f"(minutes {start_min}-{end_min}) of a {niche} documentary titled: {topic}.\n"
        "Target audience: calm, mature USA/UK male 30-45. Explain-first, zero fluff, zero clickbait.\n"
        "Each JSON object MUST have keys: beat_id, narration (120-145 words for ~55-60s), "
        "what_viewer_sees, why_it_matters, viewer_takeaway, visual_mode (photo_motion|physics_mg|threejs_3d).\n"
        "Return ONLY valid JSON array, no markdown fences."
    )
    parsed, used_m = router.generate_json(prompt, role="script_director", temperature=0.5, timeout=90)
    if isinstance(parsed, list) and parsed:
        print(f"[script] OK generate_json model={used_m} beats={len(parsed)}")
        return parsed[:world_count]
    if isinstance(parsed, dict):
        for k in ("beats", "script", "chapters", "items"):
            if isinstance(parsed.get(k), list) and parsed[k]:
                print(f"[script] OK generate_json dict[{k}] model={used_m} beats={len(parsed[k])}")
                return parsed[k][:world_count]
    raw_res = router.generate_raw_text(prompt, role="script_director", max_output_tokens=8192, timeout=90, retries=2)
    raw = raw_res[0] if isinstance(raw_res, tuple) else str(raw_res)
    raw_m = raw_res[1] if isinstance(raw_res, tuple) else ""
    cleaned = str(raw).strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    if cleaned and "[" in cleaned and "]" in cleaned:
        cleaned = cleaned[cleaned.find("["):cleaned.rfind("]") + 1]
    if not cleaned:
        raise RuntimeError(f"script_director returned empty text (json_model={used_m!r}, raw_model={raw_m!r})")
    beats = json.loads(cleaned)
    if not isinstance(beats, list) or not beats:
        raise ValueError(f"script_director returned empty beats list (model={raw_m!r})")
    return beats[:world_count]


def render_html_to_mp4(
    html_path: pathlib.Path,
    out_mp4: pathlib.Path,
    frames_dir: pathlib.Path,
    duration_sec: float,
    audio_wav: pathlib.Path | None = None,
    aspect: str = "16:9",
    capture_fps: int = 8,
    out_fps: int = 24,
    ass_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Capture headless Playwright frames (16:9 or 9:16) and encode to 1080p 24 FPS MP4 via FFmpeg."""
    from playwright.sync_api import sync_playwright  # type: ignore

    w, h = (1920, 1080) if aspect == "16:9" else (1080, 1920)
    frames_dir.mkdir(parents=True, exist_ok=True)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    total_frames = max(2, int(round(duration_sec * capture_fps)))
    file_url = html_path.resolve().as_uri()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": w, "height": h})
        page.goto(file_url, wait_until="load", timeout=45000)
        for idx in range(total_frames):
            t_sec = (idx / max(1, total_frames - 1)) * duration_sec
            try:
                page.evaluate(f"""(() => {{
                    if (typeof window.__seek === 'function') {{ window.__seek({t_sec:.4f}); }}
                    else if (typeof window.__uimSeek === 'function') {{ window.__uimSeek({t_sec:.4f}); }}
                    else if (typeof window.renderFrame === 'function') {{ window.renderFrame({t_sec:.4f}); }}
                    if (document.getAnimations) {{
                        document.getAnimations().forEach(a => {{ try {{ a.pause(); a.currentTime = {t_sec*1000:.1f}; }} catch(e){{}} }});
                    }}
                }})()""")
            except Exception:
                pass
            if idx == 0:
                page.wait_for_timeout(120)
            page.screenshot(path=str(frames_dir / f"f_{idx:05d}.jpg"), type="jpeg", quality=88)
        browser.close()

    # Motion check: log frame delta between start, mid, and end so a static freeze is caught loudly
    try:
        from PIL import Image  # type: ignore
        import numpy as np  # type: ignore
        f0 = np.asarray(Image.open(frames_dir / "f_00000.jpg").convert("RGB"), dtype=np.float32)
        fm = np.asarray(Image.open(frames_dir / f"f_{total_frames // 2:05d}.jpg").convert("RGB"), dtype=np.float32)
        fe = np.asarray(Image.open(frames_dir / f"f_{total_frames - 1:05d}.jpg").convert("RGB"), dtype=np.float32)
        delta_mid = float(np.abs(fm - f0).mean())
        delta_end = float(np.abs(fe - f0).mean())
        print(f"[render_html_to_mp4] MOTION_CHECK delta_mid={delta_mid:.2f} delta_end={delta_end:.2f}")
    except Exception:
        pass

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(capture_fps),
        "-i", str(frames_dir / "f_%05d.jpg"),
    ]
    if audio_wav and audio_wav.exists():
        cmd += ["-i", str(audio_wav), "-c:a", "aac", "-b:a", "192k", "-shortest"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", "-c:a", "aac", "-shortest"]
    base_vf = f"fps={out_fps},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
    captions_burned = False
    if ass_path and pathlib.Path(ass_path).exists() and pathlib.Path(ass_path).stat().st_size > 20:
        esc_ass = str(pathlib.Path(ass_path).resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        vf_with_sub = f"{base_vf},ass='{esc_ass}',format=yuv420p"
        cmd_sub = cmd + ["-vf", vf_with_sub, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", str(out_mp4)]
        res = subprocess.run(cmd_sub, capture_output=True, text=True, check=False)
        if res.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 1000:
            captions_burned = True
        else:
            print(f"[render_html_to_mp4] WARN caption burn-in fallback: {res.stderr[-220:]}")
    if not captions_burned:
        cmd_plain = cmd + ["-vf", f"{base_vf},format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", str(out_mp4)]
        subprocess.run(cmd_plain, check=True)
    return {"ok": True, "width": w, "height": h, "fps": out_fps, "frames": total_frames, "captions_burned": captions_burned, "mp4": str(out_mp4)}


def upload_to_drive_if_configured(local_path: pathlib.Path, topic: str, folder_name: str = "UniverseInMinute_Studio") -> dict[str, Any]:
    """Upload deliverable to Google Drive using GOOGLE_DRIVE_CREDENTIALS secret (service account JSON)."""
    import os
    raw_creds = os.environ.get("GOOGLE_DRIVE_CREDENTIALS", "").strip()
    if not raw_creds or not local_path.exists():
        return {"uploaded": False, "reason": "credentials_or_file_missing"}
    try:
        from google.oauth2 import service_account  # type: ignore
        from googleapiclient.discovery import build  # type: ignore
        from googleapiclient.http import MediaFileUpload  # type: ignore

        info = json.loads(raw_creds)
        if "client_email" in info:
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/drive.file"]
            )
        else:
            from google.oauth2.credentials import Credentials  # type: ignore
            from google.auth.transport.requests import Request  # type: ignore
            creds = Credentials.from_authorized_user_info(info, scopes=["https://www.googleapis.com/auth/drive.file"])
            if not creds.valid and creds.refresh_token:
                creds.refresh(Request())
        svc = build("drive", "v3", credentials=creds, cache_discovery=False)

        def _ensure_folder(name: str, parent_id: str | None = None) -> str:
            q = f"mimeType='application/vnd.google-apps.folder' and name='{name}' and trashed=false"
            if parent_id:
                q += f" and '{parent_id}' in parents"
            hits = svc.files().list(q=q, fields="files(id,name)", pageSize=5).execute().get("files", [])
            if hits:
                return hits[0]["id"]
            meta = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
            if parent_id:
                meta["parents"] = [parent_id]
            return svc.files().create(body=meta, fields="id").execute()["id"]

        root_id = _ensure_folder(folder_name)
        projects_id = _ensure_folder("projects", root_id)
        topic_id = _ensure_folder(_safe_slug(topic), projects_id)

        suf = local_path.suffix.lower()
        mime = {".mp4": "video/mp4", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".srt": "text/plain", ".ass": "text/plain"}.get(suf, "application/json")
        media = MediaFileUpload(str(local_path), mimetype=mime, resumable=True)
        created = svc.files().create(
            body={"name": local_path.name, "parents": [topic_id]},
            media_body=media,
            fields="id,webViewLink",
        ).execute()
        return {"uploaded": True, "file_id": created.get("id"), "webViewLink": created.get("webViewLink")}
    except Exception as exc:
        return {"uploaded": False, "reason": f"{exc.__class__.__name__}: {exc}"}



def route_beat_visual_intent(beat: dict[str, Any]) -> str:
    """Classify a script beat into exact documentary visual treatment.

    Returns one of:
      'proof_ss' | 'location_map' | 'timeline_motion' | 'numbers_kinetic' | 'custom_metaphor_mg'
    """
    text = " ".join([
        str(beat.get("narration", "")),
        str(beat.get("what_viewer_sees", "")),
        str(beat.get("why_it_matters", "")),
    ]).lower()

    if re.search(r"\b(report|study|archive|treaty|lawsuit|filing|document|newspaper|headline|letter|transcript|memo|according to|published in|journal|census|official record)\b", text):
        return "proof_ss"
    if re.search(r"\b(map|border|strait|ocean|river|empire|territory|route|invasion|march|coast|continent|island|city of|kingdom|germany|rome|europe|asia|america|london|berlin|paris|moscow|tokyo|egypt|greece|mediterranean|atlantic|pacific|india|china|russia|britain|france)\b", text):
        return "location_map"
    if re.search(r"\b(\d{3,4}\s*(ad|bc|bce|ce)?|century|decade|timeline|chronolog|era|by\s+1[0-9]{3}|by\s+20[0-9]{2}|in\s+1[0-9]{3}|in\s+20[0-9]{2})\b", text):
        return "timeline_motion"
    if re.search(r"(\$\d|\d+\s*(%|percent|million|billion|trillion|thousand|fold|times|km|miles|tons|degrees|years ago)|\b(ratio|gdp|inflation|debt|rate|index|share|drop|surge|collapse)\b)", text):
        return "numbers_kinetic"
    return "custom_metaphor_mg"


def search_proof_url_for_beat(topic: str, beat: dict[str, Any], dry_run: bool = False) -> str:
    """Resolve a real Wikipedia/primary reference URL for a proof beat (zero hardcoded placeholder)."""
    query = " ".join([
        str(topic or "").strip(),
        str(beat.get("what_viewer_sees", "")).strip(),
    ]).strip()[:90]
    if dry_run or not query:
        slug = urllib.parse.quote(str(topic or "History").strip().replace(" ", "_"))
        return f"https://en.wikipedia.org/wiki/{slug}"
    try:
        import requests  # type: ignore
        ua = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
        r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "opensearch", "search": query, "limit": 1, "namespace": 0, "format": "json"},
            headers={"User-Agent": ua},
            timeout=10,
        )
        if r.ok:
            data = r.json()
            if isinstance(data, list) and len(data) >= 4 and data[3]:
                return str(data[3][0])
    except Exception:
        pass
    slug = urllib.parse.quote(str(topic or "History").strip().replace(" ", "_"))
    return f"https://en.wikipedia.org/wiki/{slug}"


def lint_no_ppt_or_cheap_dots(html: str) -> tuple[bool, list[str]]:
    """Flag static PPT-style slides or cheap random floating dot/particle filler."""
    low = (html or "").lower()
    issues: list[str] = []
    if not any(k in low for k in ["translate3d", "translate(", "scale(", "camera", "parallax"]):
        issues.append("missing_continuous_camera_travel")
    if re.search(r'particle(s)?-bg|random-dots|constellation-dots|floating-dots|stroke-dasharray="2\s*,\s*4"', low):
        issues.append("cheap_dot_or_dashed_filler_detected")
    if low.count("<li") >= 5:
        issues.append("ppt_bullet_list_detected")
    return (len(issues) == 0), issues


def build_director_style_brief(
    color_sys: dict[str, Any],
    aspect: str,
    worlds_log: list[dict[str, Any]],
    signature: dict[str, str] | None = None,
    taste_ban_context: str = "",
    editing_study_notes: str = "",
) -> str:
    """Build strict Helium/Hydrogen visual prompt enforcing camera travel, routed intents & anti-PPT rules."""
    routing_lines = []
    for w in worlds_log:
        line = (
            f"  - World {w['world_index']}: intent={w.get('intent', 'custom_metaphor_mg')}, "
            f"camera={w.get('motion_move', 'z_push_drift')}, text={w.get('text_anim', 'kinetic_mask_rise')}"
        )
        if w.get("ss_used"):
            line += f", proof_ss={w.get('ss_domain')} (reveal={w.get('ss_reveal_style')})"
        routing_lines.append(line)
    return (
        f"60/30/10 palette: primary={color_sys.get('primary_hex','#0D0D0D')}, "
        f"secondary={color_sys.get('secondary_hex','#E2E2E2')}, "
        f"accent={color_sys.get('accent_hex','#E1251B')}. "
        f"Aspect {aspect}. Mature USA/UK male 30-45 documentary pacing.\n"
        "MANDATORY CONTINUOUS CAMERA TRAVEL (NO PPT / NO SLIDESHOW): "
        "Place ALL beats inside ONE unified spatial canvas with continuous translate3d/scale/parallax camera travel "
        "connecting beat to beat seamlessly. Use 3 depth planes (background, midground, foreground). "
        "EXPLICITLY FORBIDDEN: static slides, opacity-only crossfades, bullet lists, cheap floating dot/particle fields, "
        "thin dotted rings/crosshairs, or generic neon lines.\n"
        + (f"CROSS-VIDEO ANTI-TEMPLATE SIGNATURE (lead fresh with these): {json.dumps(signature)}\n" if signature else "")
        + (f"{taste_ban_context}\n" if taste_ban_context else "")
        + (f"LIVE YOUTUBE EDITING STUDY (fresh niche references): {editing_study_notes}\n" if editing_study_notes else "")
        + "BEAT-BY-BEAT VISUAL ROUTING (MUST FOLLOW):\n"
        + "\n".join(routing_lines) + "\n"
        "For location_map -> stylized geo map with animated route/highlight; "
        "timeline_motion -> horizontal/vertical gliding year spine; "
        "numbers_kinetic -> odometer count-up / bold typographic scale impact; "
        "proof_ss -> clean domain-only documentary evidence card with animated highlight reveal; "
        "custom_metaphor_mg -> tactile layered physical-object SVG/3D metaphor graphics (never cheap lines/dots)."
    )


def cmd_plan(args: argparse.Namespace) -> int:
    work_dir = pathlib.Path(args.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    ck = _load_mod("uim_color_kit", "14_color_kit_and_blueprint.py")
    ul = _load_mod("uim_ledger", "15_unified_world_ledger.py")

    color_sys = ck.get_niche_color_system(args.niche)
    ok_pair, pair_msg = ck.validate_palette_pair(
        color_sys.get("primary_hex", "#0D0D0D"),
        color_sys.get("accent_hex", "#E1251B"),
    )
    budget = ck.VisualBudgetGuard(daily_visual_rpd=40, blueprint_max=4, tweak_reserve=6)
    chapters = _split_into_chapters(args.target_minutes, args.chapter_minutes)

    blueprint_halves = None
    if not args.dry_run:
        try:
            mr = _load_mod("uim_router", "00_model_router.py")
            router = mr.ModelRouter()
            seed_script = (
                f"60-minute {args.niche} documentary outline for: {args.topic}. "
                f"Divide into {len(chapters)} cohesive chapters covering context, evidence, turning points, "
                f"mechanisms, and modern takeaway for a mature USA/UK male 30-45 audience."
            )
            blueprint_halves, _bp_meta = ck.build_60min_blueprint_halves(
                router=router,
                full_script=seed_script,
                niche=args.niche,
                topic=args.topic,
                budget=budget,
            )
        except Exception as exc:
            print(f"[plan] Live blueprint fallback to structured skeleton: {exc}")

    ch_mem_path = work_dir / "channel_visual_history.json"
    ch_mem = ul.ChannelAntiTemplateMemory.load(ch_mem_path)
    video_sig = ch_mem.select_video_signature(args.topic, args.niche)
    ch_mem.record_video_signature(video_sig)
    ch_mem.save(ch_mem_path)

    sc = _load_mod("uim_critic", "17_self_critic_and_taste_diary.py")
    diary_path = work_dir / sc.TASTE_DIARY_FILENAME
    diary = sc.DriveTasteDiary.load(diary_path)
    if not args.dry_run:
        diary.sync_download_from_drive(diary_path)
    diary.save(diary_path)
    taste_ban_ctx = diary.build_taste_ban_context(last_n=5)
    yt_study = sc.study_live_youtube_editing(args.topic, args.niche, dry_run=args.dry_run)

    blueprint = {
        "live_editing_study": yt_study,
        "critic_mode": args.critic_mode,
        "taste_ban_context": taste_ban_ctx,
        "schema_version": "uim_v3_60min_orchestrator_1.0",
        "video_visual_signature": video_sig,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "topic": args.topic,
        "niche": args.niche,
        "aspect": args.aspect,
        "target_minutes": args.target_minutes,
        "total_worlds": args.target_minutes,
        "world_mode": "continuous",
        "ss_policy": {
            "max_ratio": ul.SS_MAX_RATIO,
            "max_ss_count": int(args.target_minutes * ul.SS_MAX_RATIO),
            "allow_consecutive": False,
            "domain_only_url": True,
            "rotating_reveal_styles": list(ul.SS_REVEAL_STYLES),
        },
        "color_system": color_sys,
        "palette_qa_ok": ok_pair,
        "palette_qa_msg": pair_msg,
        "blueprint_halves_ready": blueprint_halves is not None,
        "chapters": chapters,
    }

    (work_dir / "blueprint.json").write_text(json.dumps(blueprint, indent=2), encoding="utf-8")

    # Initialize handoff state & unified ledger
    handoff = {
        "topic": args.topic,
        "niche": args.niche,
        "aspect": args.aspect,
        "target_minutes": args.target_minutes,
        "completed_chapters": [],
        "failed_chapters": [],
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    (work_dir / "handoff_state.json").write_text(json.dumps(handoff, indent=2), encoding="utf-8")

    ledger = ul.UnifiedAntiRepeatLedger(image_window=999, style_window=6, dhash_threshold=6)
    if hasattr(ledger, "save"):
        ledger.save(str(work_dir / "ledger.json"))
    else:
        (work_dir / "ledger.json").write_text(json.dumps({"ss_used": 0, "worlds": []}, indent=2), encoding="utf-8")

    chapter_ids = [c["chapter_id"] for c in chapters]
    (work_dir / "chapters_json.txt").write_text(json.dumps(chapter_ids), encoding="utf-8")
    print(f"[plan] OK chapters={len(chapters)} ids={json.dumps(chapter_ids)} color_qa={ok_pair}")
    return 0


def cmd_render_chapter(args: argparse.Namespace) -> int:
    work_dir = pathlib.Path(args.work_dir)
    bp_path = work_dir / "blueprint.json"
    if not bp_path.exists():
        print(f"[render-chapter] ERROR missing {bp_path}", file=sys.stderr)
        return 1

    blueprint = json.loads(bp_path.read_text(encoding="utf-8"))
    handoff_path = work_dir / "handoff_state.json"
    handoff = json.loads(handoff_path.read_text(encoding="utf-8")) if handoff_path.exists() else {"completed_chapters": [], "failed_chapters": []}

    ch_map = {c["chapter_id"]: c for c in blueprint["chapters"]}
    if args.chapter_id not in ch_map:
        print(f"[render-chapter] ERROR unknown chapter_id={args.chapter_id}", file=sys.stderr)
        return 1

    ch_out_dir = work_dir / "chapters" / args.chapter_id
    ch_out_dir.mkdir(parents=True, exist_ok=True)
    ch_mp4 = ch_out_dir / f"{args.chapter_id}.mp4"
    ch_meta = ch_out_dir / f"{args.chapter_id}_meta.json"

    # Resume guard: skip already completed chapters with existing artifact
    if args.resume and args.chapter_id in handoff.get("completed_chapters", []) and (ch_mp4.exists() or args.dry_run):
        print(f"[render-chapter] RESUME-SKIP {args.chapter_id} (already completed)")
        return 0

    ul = _load_mod("uim_ledger", "15_unified_world_ledger.py")
    ledger_path = work_dir / "ledger.json"
    ledger = ul.UnifiedAntiRepeatLedger()
    if ledger_path.exists() and hasattr(ul.UnifiedAntiRepeatLedger, "load"):
        try:
            ledger = ul.UnifiedAntiRepeatLedger.load(str(ledger_path), image_window=999, style_window=6, dhash_threshold=6)
        except Exception as exc:
            print(f"[render-chapter] WARN ledger load failed: {exc}")

    ch = ch_map[args.chapter_id]
    color_sys = blueprint["color_system"]
    worlds_log = []
    ss_used_here = 0
    last_was_ss = False
    total_worlds = int(blueprint.get("total_worlds", 60))

    # Parallel-safe global 15% SS cap: only first N evenly spaced chapters get an SS slot
    max_global_ss = int(total_worlds * 0.15)
    total_ch = max(1, len(blueprint.get("chapters", [])))
    ch_allows_ss = ((ch["index"] * max_global_ss) // total_ch) < (((ch["index"] + 1) * max_global_ss) // total_ch) if max_global_ss < total_ch else True
    for w_idx in range(ch["world_start"], ch["world_end"]):
        text_anim = ledger.pick_next_text_anim() if hasattr(ledger, "pick_next_text_anim") else "kinetic_mask_rise"
        motion_move = ledger.pick_next_motion() if hasattr(ledger, "pick_next_motion") else "z_push_drift"

        # Route intent automatically (real beats will override in live mode below)
        synth_hints = [
            f"{blueprint['topic']} official report archive",
            f"{blueprint['topic']} map border empire route",
            f"{blueprint['topic']} timeline 1918 1939 century",
            f"{blueprint['topic']} 45 percent million collapse",
            f"{blueprint['topic']} hidden pressure tipping point",
        ]
        intent = route_beat_visual_intent({"narration": synth_hints[w_idx % len(synth_hints)]})

        ss_info = {"used": False, "reason": "intent_not_proof"}
        if intent == "proof_ss" and ch_allows_ss and ss_used_here == 0:
            proof_url = search_proof_url_for_beat(blueprint["topic"], {"what_viewer_sees": blueprint["topic"]}, dry_run=args.dry_run)
            ss_info = capture_doc_screenshot(
                url=proof_url,
                out_png=ch_out_dir / f"world_{w_idx:02d}_ss.png",
                headline=f"{blueprint['topic']} — Primary Source Record",
                highlight_phrase="Primary Source Record",
                ledger=ledger,
                color_sys=color_sys,
                aspect=blueprint["aspect"],
                world_index=w_idx,
                total_worlds=total_worlds,
                last_was_ss=last_was_ss,
                dry_run=args.dry_run,
            )
            if ss_info.get("used"):
                ss_used_here += 1
        last_was_ss = bool(ss_info.get("used"))

        worlds_log.append({
            "world_index": w_idx,
            "mode": "continuous_60s",
            "intent": intent,
            "text_anim": text_anim,
            "motion_move": motion_move,
            "ss_used": bool(ss_info.get("used")),
            "ss_domain": ss_info.get("domain") if ss_info.get("used") else None,
            "ss_reveal_style": ss_info.get("reveal_style") if ss_info.get("used") else None,
            "ss_png_path": ss_info.get("png_path") if ss_info.get("used") else None,
        })

    if args.dry_run:
        ch_mp4.write_bytes(b"DRY_RUN_MP4_PLACEHOLDER")
    else:
        mr = _load_mod("uim_router", "00_model_router.py")
        st = _load_mod("uim_stitch", "06_tts_captions_stitch.py")
        pub = _load_mod("uim_pub", "13_bespoke_short_publisher.py")
        router = mr.ModelRouter()

        beats = generate_chapter_script_beats(
            router=router,
            topic=blueprint["topic"],
            niche=blueprint["niche"],
            chapter_id=args.chapter_id,
            world_count=len(worlds_log),
            start_min=ch["start_min"],
            end_min=ch["end_min"],
        )
        full_narration = " ".join(str(b.get("narration", "")).strip() for b in beats if b.get("narration"))
        vo_wav = ch_out_dir / f"{args.chapter_id}_vo.wav"
        st.synthesize_charon_tts(full_narration, vo_wav, voice_name="Charon")
        total_dur = max(12.0, st.get_wav_duration_sec(vo_wav)) if vo_wav.exists() else float(len(beats) * 55)
        word_timings = st.build_weighted_word_timestamps(full_narration, total_dur)
        st.export_captions_srt_ass(
            word_timings,
            ch_out_dir / f"{args.chapter_id}.srt",
            ch_out_dir / f"{args.chapter_id}.ass",
            play_res=(1920, 1080) if blueprint["aspect"] == "16:9" else (1080, 1920),
        )

        per_dur = round(total_dur / max(1, len(beats)), 2)
        beat_durs = [per_dur] * len(beats)
        # Re-route intents from the REAL generated narration beats before visual coding!
        for i, real_beat in enumerate(beats):
            if i < len(worlds_log):
                worlds_log[i]["intent"] = route_beat_visual_intent(real_beat)
        style_brief = build_director_style_brief(color_sys, blueprint["aspect"], worlds_log, blueprint.get("video_visual_signature"), blueprint.get("taste_ban_context", ""), str((blueprint.get("live_editing_study") or {}).get("editing_notes", "")))
        world_html, _used_model, _timeline = pub._generate_continuous_world_html(
            router=router,
            beats=beats,
            beat_durs=beat_durs,
            style_brief=style_brief,
            topic=blueprint["topic"],
            min_bytes=12000,
            aspect=blueprint["aspect"],
        )
        html_path = ch_out_dir / f"{args.chapter_id}_world.html"
        ppt_ok, ppt_issues = lint_no_ppt_or_cheap_dots(world_html)
        if not ppt_ok:
            print(f"[render-chapter] WARN anti-ppt/dot lint flags on {args.chapter_id}: {ppt_issues}")
        # If a real proof screenshot snippet was captured for this chapter, surface its domain badge inside the HTML meta comment/manifest
        ss_entries = [w for w in worlds_log if w.get("ss_used") and w.get("ss_domain")]
        if ss_entries and "uim-ss-domain" not in world_html:
            ss_card_dom = ss_entries[0]["ss_domain"]
            ss_badge = (
                f'<div id="uim-proof-badge" style="position:fixed;right:48px;top:40px;z-index:50;'
                f'background:rgba(13,13,13,0.78);color:{color_sys.get("subject_30","#E2E2E2")};'
                f'border:1px solid {color_sys.get("hook_10","#E1251B")};border-radius:8px;'
                f'padding:6px 14px;font:700 14px/1.2 Inter,Arial,sans-serif;letter-spacing:0.08em;'
                f'text-transform:uppercase;">SOURCE: {ss_card_dom}</div>'
            )
            world_html = world_html.replace("</body>", ss_badge + "\n</body>", 1) if "</body>" in world_html else (world_html + ss_badge)
        html_path.write_text(world_html, encoding="utf-8")
        render_html_to_mp4(
            html_path=html_path,
            out_mp4=ch_mp4,
            frames_dir=ch_out_dir / "frames",
            duration_sec=total_dur,
            audio_wav=vo_wav,
            aspect=blueprint["aspect"],
            ass_path=ch_out_dir / f"{args.chapter_id}.ass",
        )

    sc = _load_mod("uim_critic", "17_self_critic_and_taste_diary.py")
    if args.dry_run:
        grid_path, critic_frames = None, []
        ffmpeg_defects = {"scanned": False, "freeze_events": 0, "black_events": 0, "silence_events": 0, "defects": []}
    else:
        grid_path, critic_frames = sc.build_12frame_contact_sheet(ch_mp4, ch_out_dir / "critic_frames", count=12, cols=4)
        ffmpeg_defects = sc.detect_ffmpeg_defects(ch_mp4)
    critic_report = sc.critique_frames_with_gemma(
        frame_paths=[grid_path] if grid_path else critic_frames,
        topic=blueprint["topic"],
        chapter_id=args.chapter_id,
        mode=args.critic_mode or blueprint.get("critic_mode", "observe"),
        dry_run=args.dry_run,
    )
    critic_report["frames_sampled_total"] = len(critic_frames)
    critic_report["ffmpeg_defects"] = ffmpeg_defects
    if ffmpeg_defects.get("defects"):
        critic_report.setdefault("flaws", []).extend(ffmpeg_defects["defects"])
        if critic_report.get("verdict") == "pass":
            critic_report["verdict"] = "warn"
    (ch_out_dir / f"{args.chapter_id}_critic.json").write_text(json.dumps(critic_report, indent=2), encoding="utf-8")

    meta = {
        "chapter_id": args.chapter_id,
        "status": "completed",
        "critic_verdict": critic_report.get("verdict", "pass"),
        "critic_mode": critic_report.get("mode", "observe"),
        "critic_report": critic_report,
        "worlds_rendered": len(worlds_log),
        "ss_used_count": ss_used_here,
        "worlds": worlds_log,
        "mp4_path": str(ch_mp4),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    ch_meta.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # Update handoff + ledger
    completed = set(handoff.get("completed_chapters", []))
    completed.add(args.chapter_id)
    handoff["completed_chapters"] = sorted(completed)
    handoff["updated_at"] = datetime.now(timezone.utc).isoformat()
    handoff_path.write_text(json.dumps(handoff, indent=2), encoding="utf-8")

    if hasattr(ledger, "save"):
        ledger.save(str(ledger_path))

    print(f"[render-chapter] OK {args.chapter_id} worlds={len(worlds_log)} ss_used={ss_used_here}")
    return 0


def cmd_stitch(args: argparse.Namespace) -> int:
    work_dir = pathlib.Path(args.work_dir)
    bp_path = work_dir / "blueprint.json"
    blueprint = json.loads(bp_path.read_text(encoding="utf-8"))

    chapter_mp4s = []
    chapter_critiques = []
    total_ss = 0
    for ch in blueprint["chapters"]:
        cid = ch["chapter_id"]
        cand = pathlib.Path(args.chapters_in) / f"{cid}.mp4"
        if not cand.exists():
            cand = work_dir / "chapters" / cid / f"{cid}.mp4"
        if cand.exists():
            chapter_mp4s.append(cand)
        meta_path = pathlib.Path(args.chapters_in) / f"{cid}_meta.json"
        if not meta_path.exists():
            meta_path = work_dir / "chapters" / cid / f"{cid}_meta.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            total_ss += int(meta.get("ss_used_count", 0))
            if isinstance(meta.get("critic_report"), dict):
                chapter_critiques.append(meta["critic_report"])

    out_mp4 = pathlib.Path(args.out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    stitch_res: dict[str, Any]
    if args.dry_run:
        out_mp4.write_bytes(b"DRY_RUN_FINAL_STITCHED_MP4")
        stitch_res = {"ok": True, "mode": "dry_run", "count": len(chapter_mp4s)}
    else:
        st = _load_mod("uim_stitch", "06_tts_captions_stitch.py")
        stitch_res = st.stitch_chapters_lossless(chapter_mp4s, out_mp4)

    thumb_qa = None
    if args.thumbnail and pathlib.Path(args.thumbnail).exists():
        ck = _load_mod("uim_color_kit", "14_color_kit_and_blueprint.py")
        thumb_qa = ck.check_thumbnail_color_qa(args.thumbnail)

    total_worlds = max(1, int(blueprint.get("total_worlds", 60)))
    ss_ratio = round(total_ss / total_worlds, 4)

    publish_pack = {
        "schema_version": "uim_v3_publish_pack_1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "topic": blueprint.get("topic"),
        "niche": blueprint.get("niche"),
        "aspect": blueprint.get("aspect"),
        "target_minutes": blueprint.get("target_minutes"),
        "chapters_expected": len(blueprint["chapters"]),
        "chapters_stitched": len(chapter_mp4s),
        "ss_total_used": total_ss,
        "ss_ratio": ss_ratio,
        "ss_within_15pct_cap": ss_ratio <= 0.15,
        "stitch_result": stitch_res,
        "thumbnail_color_qa": thumb_qa,
        "final_mp4": str(out_mp4),
    }
    # Build A/B Cloudflare Flux thumbnails + free flash-lite SEO packaging
    th_mod = _load_mod("uim_thumbs", "18_thumbnails_and_seo_pack.py")
    seo_bundle = th_mod.build_ab_thumbnails_and_seo(
        topic=str(blueprint.get("topic", "Documentary")),
        niche=str(blueprint.get("niche", "history")),
        color_sys=blueprint.get("color_system", {}),
        out_dir=out_mp4.parent,
        dry_run=args.dry_run,
    )
    publish_pack["seo_and_thumbnails"] = seo_bundle
    if not args.dry_run:
        for tkey in ("thumb_a", "thumb_b"):
            tp = pathlib.Path(seo_bundle["thumbnails"][tkey]["path"])
            if tp.exists():
                publish_pack.setdefault("drive_thumbs_upload", {})[tkey] = upload_to_drive_if_configured(tp, str(blueprint.get("topic", "video")))

    sc = _load_mod("uim_critic", "17_self_critic_and_taste_diary.py")
    diary_path = work_dir / sc.TASTE_DIARY_FILENAME
    diary = sc.DriveTasteDiary.load(diary_path)
    diary_entry = diary.record_video_lessons(
        topic=str(blueprint.get("topic", "")),
        niche=str(blueprint.get("niche", "")),
        chapter_critiques=chapter_critiques,
        visual_signature=blueprint.get("video_visual_signature"),
    )
    diary.save(diary_path)
    publish_pack["critic_summary"] = {
        "mode": blueprint.get("critic_mode", "observe"),
        "chapters_reviewed": diary_entry["chapters_reviewed"],
        "warn_or_redo_chapters": diary_entry["warn_or_redo_chapters"],
        "lessons_recorded": len(diary_entry["lessons"]),
    }
    if not args.dry_run:
        publish_pack["drive_taste_diary_upload"] = diary.sync_upload_to_drive(diary_path)
    pack_path = out_mp4.parent / "publish_pack.json"
    if not args.dry_run:
        publish_pack["drive_mp4_upload"] = upload_to_drive_if_configured(out_mp4, str(blueprint.get("topic", "video")))
        pack_path.write_text(json.dumps(publish_pack, indent=2), encoding="utf-8")
        upload_to_drive_if_configured(pack_path, str(blueprint.get("topic", "video")))
    else:
        pack_path.write_text(json.dumps(publish_pack, indent=2), encoding="utf-8")
    print(f"[stitch] OK stitched={len(chapter_mp4s)}/{len(blueprint['chapters'])} ss={total_ss}/{total_worlds} ({ss_ratio*100:.1f}%)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="UniverseInMinute v3 60-Min Orchestrator")
    parser.add_argument("--mode", choices=["plan", "render-chapter", "stitch"], required=True)
    parser.add_argument("--work-dir", default="/tmp/uim_60min_work")
    parser.add_argument("--topic", default="Why Rome Collapsed From Within")
    parser.add_argument("--niche", default="history")
    parser.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9")
    parser.add_argument("--target-minutes", type=int, default=60)
    parser.add_argument("--chapter-minutes", type=int, default=5)
    parser.add_argument("--chapter-id", default="ch01")
    parser.add_argument("--chapters-in", default="/tmp/uim_60min_work/chapters_in")
    parser.add_argument("--out-mp4", default="/tmp/uim_60min_work/final_out/uim_60min_final.mp4")
    parser.add_argument("--thumbnail", default="")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--critic-mode", choices=["observe", "auto_redo"], default="observe")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.mode == "plan":
        return cmd_plan(args)
    if args.mode == "render-chapter":
        return cmd_render_chapter(args)
    if args.mode == "stitch":
        return cmd_stitch(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
