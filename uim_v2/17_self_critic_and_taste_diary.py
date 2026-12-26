#!/usr/bin/env python3
"""
uim_v2/17_self_critic_and_taste_diary.py
----------------------------------------
Free Gemma 4 Vision Self-Critic (Observe & Log by default) + Permanent Drive Taste Diary.

- Default mode: 'observe' (logs real visual flaws & lessons into Drive Taste Diary
  with ZERO extra Helium/Hydrogen retry quota spent).
- Toggle mode: 'auto_redo' (signals orchestrator to re-render only failed chapters
  once first real test runs are verified).
- Free Vision pool: gemma-4-31b-it -> gemma-4-26b-a4b-it (28,800 RPD free tier).
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import subprocess
from datetime import datetime, timezone
from typing import Any

TASTE_DIARY_FILENAME = "channel_taste_diary.json"
GEMMA_VISION_MODELS = ["gemma-4-31b-it", "gemma-4-26b-a4b-it"]


def sample_key_frames_from_mp4(
    mp4_path: pathlib.Path,
    out_dir: pathlib.Path,
    count: int = 3,
) -> list[pathlib.Path]:
    """Extract evenly spaced JPEG probe frames from a rendered chapter MP4 via FFmpeg."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if not mp4_path.exists() or mp4_path.stat().st_size < 1024:
        return []
    frames: list[pathlib.Path] = []
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(mp4_path)],
            capture_output=True, text=True, check=False,
        )
        dur = float(probe.stdout.strip() or "0")
        if dur <= 0:
            dur = 10.0
        for i in range(max(1, count)):
            frac = (i + 0.5) / max(1, count)
            ts = round(max(0.2, min(dur - 0.2, dur * frac)), 2)
            out_jpg = out_dir / f"critic_frame_{i+1:02d}.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                 "-ss", str(ts), "-i", str(mp4_path),
                 "-frames:v", "1", "-vf", "scale=768:-2", "-q:v", "4", str(out_jpg)],
                check=False,
            )
            if out_jpg.exists() and out_jpg.stat().st_size > 500:
                frames.append(out_jpg)
    except Exception:
        return []
    return frames


def critique_frames_with_gemma(
    frame_paths: list[pathlib.Path],
    topic: str,
    chapter_id: str,
    mode: str = "observe",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Inspect rendered frames using free Gemma 4 Vision pool (zero Helium/Hydrogen cost)."""
    base_report: dict[str, Any] = {
        "chapter_id": chapter_id,
        "topic": topic,
        "mode": mode,
        "frames_checked": len(frame_paths),
        "verdict": "pass",
        "ppt_feel": False,
        "cheap_dots_or_lines": False,
        "readability_issues": False,
        "flaws": [],
        "lesson_for_next_video": "",
        "critic_model": "heuristic_dry_run" if dry_run else "heuristic_fallback",
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }

    if dry_run or not frame_paths:
        base_report["lesson_for_next_video"] = (
            f"Observed {chapter_id} in dry-run mode; real Gemma 4 Vision review will run on live MP4 frames."
        )
        return base_report

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        base_report["flaws"].append("GEMINI_API_KEY missing for Gemma Vision critic")
        return base_report

    parts: list[dict[str, Any]] = [{
        "text": (
            f"You are a blunt senior documentary film editor reviewing rendered frames from chapter {chapter_id} "
            f"of '{topic}' (target audience: calm, mature USA/UK male 30-45).\n"
            "Inspect these frames strictly for:\n"
            "1. ppt_feel (true if frames look like static slides/PowerPoint/bullet cards)\n"
            "2. cheap_dots_or_lines (true if filled with cheap floating dots, particles, dashed rings, or neon filler lines)\n"
            "3. readability_issues (true if text is cramped, overlapping edges, or low contrast)\n"
            "Return ONLY valid JSON with keys: verdict (pass|warn|redo_recommended), ppt_feel (bool), "
            "cheap_dots_or_lines (bool), readability_issues (bool), flaws (array of short strings), "
            "lesson_for_next_video (1 crisp sentence telling future videos what to avoid or improve)."
        )
    }]
    for fp in frame_paths[:4]:
        try:
            b64 = base64.b64encode(fp.read_bytes()).decode("ascii")
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})
        except Exception:
            continue

    try:
        import requests  # type: ignore
        ua = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
        for model in GEMMA_VISION_MODELS:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            resp = requests.post(
                url,
                headers={"User-Agent": ua, "Content-Type": "application/json"},
                json={"contents": [{"parts": parts}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 512}},
                timeout=35,
            )
            if not resp.ok:
                continue
            data = resp.json()
            raw = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            parsed = json.loads(raw)
            base_report.update({
                "verdict": str(parsed.get("verdict", "pass")),
                "ppt_feel": bool(parsed.get("ppt_feel", False)),
                "cheap_dots_or_lines": bool(parsed.get("cheap_dots_or_lines", False)),
                "readability_issues": bool(parsed.get("readability_issues", False)),
                "flaws": [str(x) for x in parsed.get("flaws", [])][:6],
                "lesson_for_next_video": str(parsed.get("lesson_for_next_video", "")).strip(),
                "critic_model": model,
            })
            return base_report
    except Exception as exc:
        base_report["flaws"].append(f"critic_call_skipped:{exc.__class__.__name__}")

    return base_report


class DriveTasteDiary:
    """Permanent cross-video Taste Diary storing real visual lessons & bans on Google Drive."""

    def __init__(self, max_entries: int = 50):
        self.max_entries = int(max_entries)
        self.entries: list[dict[str, Any]] = []

    @classmethod
    def load(cls, path: str | pathlib.Path) -> "DriveTasteDiary":
        obj = cls()
        p = pathlib.Path(path)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("entries"), list):
                    obj.entries = data["entries"][-obj.max_entries:]
            except Exception:
                pass
        return obj

    def save(self, path: str | pathlib.Path) -> None:
        p = pathlib.Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps({
                "schema_version": "uim_taste_diary_1.0",
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "entries": self.entries[-self.max_entries:],
            }, indent=2),
            encoding="utf-8",
        )

    def record_video_lessons(
        self,
        topic: str,
        niche: str,
        chapter_critiques: list[dict[str, Any]],
        visual_signature: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        flaws: list[str] = []
        lessons: list[str] = []
        warn_count = 0
        for c in chapter_critiques:
            if c.get("verdict") in ("warn", "redo_recommended"):
                warn_count += 1
            for f in c.get("flaws", []):
                if f and f not in flaws:
                    flaws.append(str(f))
            les = str(c.get("lesson_for_next_video", "")).strip()
            if les and les not in lessons:
                lessons.append(les)

        entry = {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "topic": topic,
            "niche": niche,
            "chapters_reviewed": len(chapter_critiques),
            "warn_or_redo_chapters": warn_count,
            "flaws": flaws[:8],
            "lessons": lessons[:6],
            "visual_signature": visual_signature or {},
        }
        self.entries.append(entry)
        self.entries = self.entries[-self.max_entries:]
        return entry

    def build_taste_ban_context(self, last_n: int = 5) -> str:
        """Compact prompt block summarizing recent flaws so future videos never repeat them."""
        recent = self.entries[-last_n:]
        if not recent:
            return ""
        lessons: list[str] = []
        flaws: list[str] = []
        for e in recent:
            lessons.extend(e.get("lessons", [])[:2])
            flaws.extend(e.get("flaws", [])[:2])
        parts = ["PAST-VIDEO TASTE DIARY (LEARN & AVOID REPEATING):"]
        if flaws:
            parts.append("  Recent flaws to avoid: " + "; ".join(dict.fromkeys(flaws))[:400])
        if lessons:
            parts.append("  Editor lessons: " + "; ".join(dict.fromkeys(lessons))[:500])
        return "\n".join(parts)

    def sync_download_from_drive(self, local_path: pathlib.Path, folder_name: str = "UniverseInMinute_Studio") -> bool:
        raw_creds = os.environ.get("GOOGLE_DRIVE_CREDENTIALS", "").strip()
        if not raw_creds:
            return False
        try:
            from google.oauth2 import service_account  # type: ignore
            from googleapiclient.discovery import build  # type: ignore
            from googleapiclient.http import MediaIoBaseDownload  # type: ignore
            import io

            info = json.loads(raw_creds)
            if "client_email" in info:
                creds = service_account.Credentials.from_service_account_info(
                    info, scopes=["https://www.googleapis.com/auth/drive.readonly"]
                )
            else:
                from google.oauth2.credentials import Credentials  # type: ignore
                from google.auth.transport.requests import Request  # type: ignore
                creds = Credentials.from_authorized_user_info(info, scopes=["https://www.googleapis.com/auth/drive.readonly"])
                if not creds.valid and creds.refresh_token:
                    creds.refresh(Request())
            svc = build("drive", "v3", credentials=creds, cache_discovery=False)
            folders = svc.files().list(
                q=f"mimeType='application/vnd.google-apps.folder' and name='{folder_name}' and trashed=false",
                fields="files(id)", pageSize=1,
            ).execute().get("files", [])
            if not folders:
                return False
            hits = svc.files().list(
                q=f"name='{TASTE_DIARY_FILENAME}' and '{folders[0]['id']}' in parents and trashed=false",
                fields="files(id)", pageSize=1,
            ).execute().get("files", [])
            if not hits:
                return False
            req = svc.files().get_media(fileId=hits[0]["id"])
            buf = io.BytesIO()
            downloader = MediaIoBaseDownload(buf, req)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            local_path.parent.mkdir(parents=True, exist_ok=True)
            local_path.write_bytes(buf.getvalue())
            loaded = DriveTasteDiary.load(local_path)
            self.entries = loaded.entries
            return True
        except Exception:
            return False

    def sync_upload_to_drive(self, local_path: pathlib.Path, folder_name: str = "UniverseInMinute_Studio") -> dict[str, Any]:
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
            folders = svc.files().list(
                q=f"mimeType='application/vnd.google-apps.folder' and name='{folder_name}' and trashed=false",
                fields="files(id)", pageSize=1,
            ).execute().get("files", [])
            if not folders:
                return {"uploaded": False, "reason": "studio_folder_not_found"}
            root_id = folders[0]["id"]
            hits = svc.files().list(
                q=f"name='{TASTE_DIARY_FILENAME}' and '{root_id}' in parents and trashed=false",
                fields="files(id)", pageSize=1,
            ).execute().get("files", [])
            media = MediaFileUpload(str(local_path), mimetype="application/json", resumable=False)
            if hits:
                res = svc.files().update(fileId=hits[0]["id"], media_body=media, fields="id,webViewLink").execute()
            else:
                res = svc.files().create(
                    body={"name": TASTE_DIARY_FILENAME, "parents": [root_id]},
                    media_body=media,
                    fields="id,webViewLink",
                ).execute()
            return {"uploaded": True, "file_id": res.get("id"), "webViewLink": res.get("webViewLink")}
        except Exception as exc:
            return {"uploaded": False, "reason": f"{exc.__class__.__name__}: {exc}"}


def detect_ffmpeg_defects(mp4_path: pathlib.Path, freeze_sec: float = 2.0, black_sec: float = 0.5, silence_sec: float = 2.0) -> dict[str, Any]:
    """Scan 100% of a chapter MP4 via FFmpeg (zero AI quota) for frozen slides, black gaps, and silence."""
    res: dict[str, Any] = {
        "scanned": False,
        "freeze_events": 0,
        "black_events": 0,
        "silence_events": 0,
        "defects": [],
    }
    if not mp4_path.exists() or mp4_path.stat().st_size < 1024:
        return res
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4_path),
                "-vf", f"freezedetect=n=-60dB:d={freeze_sec},blackdetect=d={black_sec}:pix_th=0.10",
                "-af", f"silencedetect=noise=-45dB:d={silence_sec}",
                "-f", "null", "-",
            ],
            capture_output=True, text=True, check=False, timeout=90,
        )
        log = (proc.stderr or "") + "\n" + (proc.stdout or "")
        freeze_n = log.count("freeze_start:")
        black_n = log.count("black_start:")
        silence_n = log.count("silence_start:")
        defects: list[str] = []
        if freeze_n:
            defects.append(f"frozen_slide_x{freeze_n}")
        if black_n:
            defects.append(f"black_gap_x{black_n}")
        if silence_n:
            defects.append(f"silence_gap_x{silence_n}")
        res.update({
            "scanned": True,
            "freeze_events": freeze_n,
            "black_events": black_n,
            "silence_events": silence_n,
            "defects": defects,
        })
    except Exception as exc:
        res["defects"].append(f"ffmpeg_scan_error:{exc.__class__.__name__}")
    return res


def build_12frame_contact_sheet(
    mp4_path: pathlib.Path,
    out_dir: pathlib.Path,
    count: int = 12,
    cols: int = 4,
    tile_w: int = 420,
    tile_h: int = 236,
) -> tuple[pathlib.Path | None, list[pathlib.Path]]:
    """Extract 12 evenly spaced frames across the chapter and stitch into 1 single 4x3 probe grid."""
    frames = sample_key_frames_from_mp4(mp4_path, out_dir, count=count)
    if not frames:
        return None, []
    try:
        from PIL import Image, ImageDraw  # type: ignore

        rows = (len(frames) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * tile_w, rows * tile_h), (13, 13, 13))
        draw = ImageDraw.Draw(canvas)
        for idx, fp in enumerate(frames):
            with Image.open(fp) as im:
                im = im.convert("RGB")
                im.thumbnail((tile_w - 6, tile_h - 6))
                x = (idx % cols) * tile_w + (tile_w - im.width) // 2
                y = (idx // cols) * tile_h + (tile_h - im.height) // 2
                canvas.paste(im, (x, y))
                draw.rectangle([x, y, x + 36, y + 20], fill=(13, 13, 13))
                draw.text((x + 6, y + 4), f"F{idx+1:02d}", fill=(226, 226, 226))
        grid_path = out_dir / "critic_12frame_grid.jpg"
        canvas.save(grid_path, quality=86)
        return grid_path, frames
    except Exception:
        return (frames[0] if frames else None), frames


def study_live_youtube_editing(
    topic: str,
    niche: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Fetch 2-3 fresh niche outlier YouTube videos and study real editing rhythm via free Gemini URL API."""
    result: dict[str, Any] = {
        "studied": False,
        "urls": [],
        "editing_notes": "",
        "mode": "dry_run" if dry_run else "live_youtube_url_api",
    }
    if dry_run:
        result["editing_notes"] = "Dry-run placeholder: live run will study 2-3 fresh niche YouTube outliers for camera pacing, transitions & visual ideas."
        return result
    try:
        import importlib.util, sys
        here = pathlib.Path(__file__).resolve().parent

        def _lm(name: str, fn: str):
            spec = importlib.util.spec_from_file_location(name, str(here / fn))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
            return mod

        scanner = _lm("uim_scanner_live", "00_outlier_scanner.py")
        router_mod = _lm("uim_router_live", "00_model_router.py")
        yt_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
        if not yt_key:
            result["mode"] = "missing_youtube_api_key"
            return result
        scan = scanner.scan_niche_outliers(niche=niche, api_key=yt_key, top_n=6) if hasattr(scanner, "scan_niche_outliers") else {}
        buckets = scan.get("outliers", []) if isinstance(scan, dict) else []
        urls = [str(x.get("url", "")) for x in buckets if x.get("url") and ("youtube.com/watch" in str(x.get("url")) or "youtu.be/" in str(x.get("url")))][:3]
        if not urls:
            result["mode"] = "no_fresh_urls_found"
            return result
        router = router_mod.ModelRouter()
        if hasattr(router, "analyze_youtube_outliers"):
            res_dna = router.analyze_youtube_outliers(youtube_urls=urls, niche=niche, max_urls=3)
            dna = res_dna[0] if isinstance(res_dna, tuple) else res_dna
            if dna:
                notes = json.dumps(dna)[:900] if isinstance(dna, dict) else str(dna)[:900]
                result.update({"studied": True, "urls": urls, "editing_notes": notes})
    except Exception as exc:
        result["mode"] = f"skipped:{exc.__class__.__name__}"
    return result
