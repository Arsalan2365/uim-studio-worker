"""
Free Self-Critic (Gemma 4 Vision 12-frame 4x3 contact sheet + 100% FFmpeg defect scan)
and Drive Taste Diary (channel_taste_diary.json, last 50 videos) for VintageDossier PRO.
Zero impact on Helium/Hydrogen/Flash quota. Observe & Log by default.
"""
from __future__ import annotations

import base64
import io
import json
import os
import pathlib
import re
import subprocess
from datetime import datetime, timezone
from typing import Any

import requests
from PIL import Image, ImageDraw

TASTE_DIARY_FILENAME = "channel_taste_diary.json"
DEFAULT_MAX_DIARY_ENTRIES = 50
GEMMA_VISION_MODELS = ["gemma-4-31b-it", "gemma-4-26b-a4b-it"]


def _parse_ffmpeg_segments(stderr_text: str, prefix: str, start_key: str, end_key: str, dur_key: str) -> list[dict[str, float]]:
    segs: list[dict[str, float]] = []
    # Match lines containing start/end/duration
    pat = re.compile(
        rf"{start_key}:\s*([0-9.]+).*?{end_key}:\s*([0-9.]+).*?{dur_key}:\s*([0-9.]+)"
    )
    for m in pat.finditer(stderr_text):
        segs.append({
            "start": round(float(m.group(1)), 2),
            "end": round(float(m.group(2)), 2),
            "duration": round(float(m.group(3)), 2),
        })
    return segs


def run_ffmpeg_defect_scan(video_path: pathlib.Path, duration_sec: float = 0.0) -> dict[str, Any]:
    """Single-pass 100% full-video FFmpeg defect scan: frozen frames (2s+), black gaps, dead silence."""
    if not video_path.exists():
        return {"ok": False, "error": "video_missing", "pass_technical": False}
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video_path),
        "-vf", "freezedetect=n=0.003:d=2.0,blackdetect=d=0.4:pix_th=0.05",
        "-af", "silencedetect=noise=-42dB:d=1.8",
        "-f", "null", "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        log = (proc.stderr or "") + "\n" + (proc.stdout or "")
    except Exception as e:
        return {"ok": False, "error": str(e), "pass_technical": False}

    # freezedetect prints start & end on separate lines; parse pairwise safely
    frozen: list[dict[str, float]] = []
    cur_f_start: float | None = None
    for line in log.splitlines():
        ms = re.search(r"freeze_start:\s*([0-9.]+)", line)
        if ms:
            cur_f_start = float(ms.group(1))
        me = re.search(r"freeze_end:\s*([0-9.]+).*?freeze_duration:\s*([0-9.]+)", line)
        if me:
            st = cur_f_start if cur_f_start is not None else max(0.0, float(me.group(1)) - float(me.group(2)))
            frozen.append({"start": round(st, 2), "end": round(float(me.group(1)), 2), "duration": round(float(me.group(2)), 2)})
            cur_f_start = None
    if cur_f_start is not None and duration_sec > cur_f_start + 2.0:
        frozen.append({"start": round(cur_f_start, 2), "end": round(duration_sec, 2), "duration": round(duration_sec - cur_f_start, 2)})

    black = _parse_ffmpeg_segments(log, "blackdetect", "black_start", "black_end", "black_duration")

    silence: list[dict[str, float]] = []
    cur_s_start: float | None = None
    for line in log.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", line)
        if ms:
            cur_s_start = float(ms.group(1))
        me = re.search(r"silence_end:\s*([0-9.]+).*?silence_duration:\s*([0-9.]+)", line)
        if me:
            st = cur_s_start if cur_s_start is not None else max(0.0, float(me.group(1)) - float(me.group(2)))
            silence.append({"start": round(st, 2), "end": round(float(me.group(1)), 2), "duration": round(float(me.group(2)), 2)})
            cur_s_start = None

    total_frozen_s = round(sum(x["duration"] for x in frozen), 2)
    total_black_s = round(sum(x["duration"] for x in black), 2)
    total_silence_s = round(sum(x["duration"] for x in silence), 2)
    pass_tech = (len(black) == 0 and total_frozen_s <= max(4.0, duration_sec * 0.08) and len(silence) <= 2)

    return {
        "ok": True,
        "duration_sec": round(duration_sec, 2),
        "frozen_count": len(frozen),
        "frozen_total_sec": total_frozen_s,
        "frozen_segments": frozen[:12],
        "black_count": len(black),
        "black_total_sec": total_black_s,
        "black_segments": black[:12],
        "silence_count": len(silence),
        "silence_total_sec": total_silence_s,
        "silence_segments": silence[:12],
        "pass_technical": pass_tech,
    }


def _fmt_ts(sec: float) -> str:
    s = max(0, int(round(sec)))
    m, r = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{r:02d}" if h else f"{m:02d}:{r:02d}"


def build_contact_sheet_12(video_path: pathlib.Path, out_jpg: pathlib.Path, duration_sec: float) -> bool:
    """Extract 12 evenly spaced frames and tile into a labeled 4x3 JPEG contact sheet."""
    if not video_path.exists() or duration_sec <= 1.0:
        return False
    cols, rows = 4, 3
    tw, th = 400, 225
    sheet = Image.new("RGB", (cols * tw, rows * th), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)

    margin = min(1.5, duration_sec * 0.04)
    span = max(1.0, duration_sec - 2 * margin)
    captured = 0
    for idx in range(12):
        ts = margin + (span * (idx + 0.5) / 12.0)
        tmp_frame = out_jpg.parent / f"_critic_f{idx:02d}.jpg"
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{ts:.2f}", "-i", str(video_path),
            "-frames:v", "1", "-q:v", "3",
            "-vf", f"scale={tw}:{th}:force_original_aspect_ratio=decrease",
            str(tmp_frame),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if res.returncode == 0 and tmp_frame.exists() and tmp_frame.stat().st_size > 200:
                tile = Image.open(tmp_frame).convert("RGB")
                gx, gy = (idx % cols) * tw, (idx // cols) * th
                ox = gx + max(0, (tw - tile.width) // 2)
                oy = gy + max(0, (th - tile.height) // 2)
                sheet.paste(tile, (ox, oy))
                label = f"#{idx + 1} {_fmt_ts(ts)}"
                draw.rectangle([gx + 6, gy + 6, gx + 96, gy + 26], fill=(0, 0, 0))
                draw.text((gx + 12, gy + 10), label, fill=(245, 222, 160))
                captured += 1
            elif res.stderr:
                print(f"[vintage_critic] frame {idx} err: {res.stderr.strip()[:160]}")
        except Exception as _fe:
            print(f"[vintage_critic] frame {idx} exc: {_fe}")
        finally:
            try:
                tmp_frame.unlink(missing_ok=True)
            except Exception:
                pass

    if captured < 4:
        return False
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_jpg, "JPEG", quality=86)
    return True


def _extract_json_block(txt: str) -> dict[str, Any] | None:
    if not txt:
        return None
    s = txt.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        parsed = json.loads(s[i:j + 1])
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def run_gemma_vision_critic(
    sheet_jpg: pathlib.Path,
    topic: str,
    niche: str,
    used_styles: dict[str, Any],
    ffmpeg_scan: dict[str, Any],
    api_key: str | None = None,
) -> dict[str, Any]:
    """Single free Gemma 4 Vision call on the 4x3 12-frame contact sheet."""
    key = (api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    base = {
        "model_used": "skipped",
        "visual_score": None,
        "text_readability": None,
        "variety_score": None,
        "ppt_feel": False,
        "weak_points": [],
        "what_worked": [],
        "avoid_next": [],
        "recommend_redo": not bool(ffmpeg_scan.get("pass_technical", True)),
        "note": "",
    }
    if not key:
        base["note"] = "no_api_key_ffmpeg_scan_only"
        return base
    if not sheet_jpg.exists():
        base["note"] = "contact_sheet_missing"
        return base

    img_b64 = base64.b64encode(sheet_jpg.read_bytes()).decode("ascii")
    prompt = (
        "You are a blunt, senior documentary film editor reviewing a 4x3 contact sheet (12 evenly spaced frames) "
        f"of a rendered VintageDossier PRO video.\nTopic: {topic} | Niche: {niche}\n"
        f"Used styles: {json.dumps(used_styles)}\n"
        f"FFmpeg 100% scan: frozen={ffmpeg_scan.get('frozen_count', 0)} ({ffmpeg_scan.get('frozen_total_sec', 0)}s), "
        f"black={ffmpeg_scan.get('black_count', 0)} ({ffmpeg_scan.get('black_total_sec', 0)}s), "
        f"silence={ffmpeg_scan.get('silence_count', 0)} ({ffmpeg_scan.get('silence_total_sec', 0)}s)\n\n"
        "Judge honestly: does it look like a rich editorial documentary or a flat PowerPoint slideshow? "
        "Check text readability/contrast, visual variety across the 12 frames, map/diorama clarity, and repeated layouts.\n"
        "Return STRICT JSON ONLY:\n"
        "{\n"
        '  "visual_score": 1-10 integer,\n'
        '  "text_readability": 1-10 integer,\n'
        '  "variety_score": 1-10 integer,\n'
        '  "ppt_feel": true/false,\n'
        '  "weak_points": ["max 4 short concrete issues"],\n'
        '  "what_worked": ["max 3 short concrete strengths"],\n'
        '  "avoid_next": ["max 3 concrete ban rules for the next video"],\n'
        '  "recommend_redo": true/false,\n'
        '  "note": "1 blunt sentence verdict"\n'
        "}"
    )
    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}},
            ]
        }],
        "generationConfig": {"temperature": 0.25, "maxOutputTokens": 900},
    }
    for mid in GEMMA_VISION_MODELS:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent?key={key}"
            r = requests.post(url, json=payload, timeout=75)
            if r.status_code != 200:
                continue
            data = r.json()
            parts = (((data.get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
            txt = "\n".join(str(p.get("text", "")) for p in parts if p.get("text"))
            parsed = _extract_json_block(txt)
            if parsed and "visual_score" in parsed:
                parsed["model_used"] = mid
                vs = parsed.get("visual_score")
                sev = (isinstance(vs, (int, float)) and vs <= 4) or (not bool(ffmpeg_scan.get("pass_technical", True)))
                parsed["recommend_redo"] = bool(parsed.get("recommend_redo", False)) or sev
                return parsed
        except Exception:
            continue

    base["model_used"] = "fallback_scan_only"
    base["note"] = "gemma_vision_unavailable"
    return base


def _ensure_studio_root(svc) -> str:
    q = "mimeType='application/vnd.google-apps.folder' and name='UniverseInMinute_Studio' and trashed=false"
    hits = svc.files().list(q=q, fields="files(id,name)", pageSize=5).execute().get("files", [])
    if hits:
        return hits[0]["id"]
    return svc.files().create(
        body={"name": "UniverseInMinute_Studio", "mimeType": "application/vnd.google-apps.folder"},
        fields="id",
    ).execute()["id"]


def load_taste_diary(svc) -> dict[str, Any]:
    """Load channel_taste_diary.json from Google Drive UniverseInMinute_Studio/."""
    empty: dict[str, Any] = {"schema": "uim_taste_diary_v1", "updated_at": "", "entries": []}
    if svc is None:
        return empty
    try:
        root_id = _ensure_studio_root(svc)
        q = f"name='{TASTE_DIARY_FILENAME}' and '{root_id}' in parents and trashed=false"
        hits = svc.files().list(q=q, fields="files(id,name)", pageSize=5).execute().get("files", [])
        if not hits:
            return empty
        raw = svc.files().get_media(fileId=hits[0]["id"]).execute()
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            return data
    except Exception as e:
        print(f"[vintage_critic] taste diary load skip: {e}")
    return empty


def build_taste_ban_context(diary: dict[str, Any], max_prompt_entries: int = 10, max_style_lookback: int = 4) -> tuple[str, dict[str, set[str]]]:
    """Return (ban_first_prompt_block, recent_banned_style_sets) from Drive Taste Diary."""
    entries = [e for e in (diary.get("entries") or []) if isinstance(e, dict)]
    recent_bans: dict[str, set[str]] = {
        "themes": set(),
        "chart_styles": set(),
        "openers": set(),
        "desk_tints": set(),
    }
    for e in entries[-max_style_lookback:]:
        st = e.get("used_styles") or {}
        for k_src, k_dst in (("themes", "themes"), ("chart_styles", "chart_styles"), ("openers", "openers"), ("desk_tints", "desk_tints")):
            vals = st.get(k_src) or []
            if isinstance(vals, list):
                recent_bans[k_dst].update(str(v) for v in vals if v)

    recent_entries = entries[-max_prompt_entries:]
    if not recent_entries:
        return "", recent_bans

    avoid_lines: list[str] = []
    win_lines: list[str] = []
    for e in recent_entries:
        for a in (e.get("avoid_next") or [])[:2]:
            s = str(a).strip()
            if s and s not in avoid_lines:
                avoid_lines.append(s)
        for w in (e.get("what_worked") or [])[:1]:
            s = str(w).strip()
            if s and s not in win_lines:
                win_lines.append(s)

    blocks = []
    if avoid_lines:
        blocks.append("TASTE DIARY BANS (DO NOT REPEAT THESE FROM RECENT VIDEOS):\n- " + "\n- ".join(avoid_lines[:10]))
    if win_lines:
        blocks.append("WHAT WORKED RECENTLY (KEEP THIS CRAFT LEVEL):\n- " + "\n- ".join(win_lines[:5]))
    return "\n".join(blocks), recent_bans


def append_taste_diary(svc, diary: dict[str, Any], entry: dict[str, Any], upsert_fn, tmp_path: pathlib.Path, max_keep: int = DEFAULT_MAX_DIARY_ENTRIES) -> dict[str, Any]:
    """Append a new video critic lesson to Drive channel_taste_diary.json (rolling last 50)."""
    entries = list(diary.get("entries") or [])
    entry = dict(entry)
    entry["saved_at"] = datetime.now(timezone.utc).isoformat()
    entries.append(entry)
    updated = {
        "schema": "uim_taste_diary_v1",
        "updated_at": entry["saved_at"],
        "count": min(len(entries), max_keep),
        "entries": entries[-max_keep:],
    }
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path.write_text(json.dumps(updated, indent=2), encoding="utf-8")
    if svc is not None:
        try:
            root_id = _ensure_studio_root(svc)
            upsert_fn(svc, root_id, TASTE_DIARY_FILENAME, tmp_path, "application/json")
            print(f"[vintage_critic] taste diary synced to Drive (entries={len(updated['entries'])})")
        except Exception as e:
            print(f"[vintage_critic] taste diary save skip: {e}")
    return updated
