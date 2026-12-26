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
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/drive.readonly"]
            )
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
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/drive.file"]
            )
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
