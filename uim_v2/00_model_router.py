"""UniverseInMinute v2 — Module 0: Quota-Aware Free AI Studio Router & Flux Budget Guard.

Strictly matched to verified active free-tier pools (zero paid APIs, zero deprecated 2.5-flash):
- director:   100 RPD combined (Helium -> 4-Hydrogen -> 3.8-Flash -> 3.6-Flash -> 3-Flash)
- workhorse:  1,000+ RPD combined (3.5-Flash-Lite -> 3.1-Flash-Lite -> 2.5-Flash-Lite)
- filter_qa:  48,800 RPD combined (Gemma 4 31B/26B + Decision 2/1)
- tts:        40 RPD combined (3.8-Flash-TTS -> 3.8-Flash-Lite-TTS -> 3.1-Flash-TTS -> 2.5-Flash-TTS)
- transcribe: 300 RPD (Gemini Transcribe 1)

Cloudflare Workers AI (flux-1-schnell) budget guard:
- 10,000 free neurons/day (resets 00:00 UTC)
- Reserves thumbnail neurons FIRST (2 A/B 16:9 + 3 9:16 Shorts covers per video)
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

USER_AGENT = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

ROLE_POOLS: dict[str, list[dict[str, Any]]] = {
    "director": [
        {"id": "gemini-helium", "rpm": 5, "rpd": 20},
        {"id": "gemini-4-hydrogen", "rpm": 5, "rpd": 20},
        {"id": "gemini-3.8-flash", "rpm": 5, "rpd": 20},
        {"id": "gemini-3.6-flash", "rpm": 5, "rpd": 20},
        {"id": "gemini-3-flash", "rpm": 5, "rpd": 20},
    ],
    # STRICT SCRIPT POOL: Flash ONLY (60 RPD) — Hydrogen 100% RESERVED for Helium+Hydrogen visuals (40 RPD)!
    "script_director": [
        {"id": "gemini-3.8-flash", "rpm": 5, "rpd": 20},
        {"id": "gemini-3.6-flash", "rpm": 5, "rpd": 20},
    ],
    # STRICT VISUAL POOL: Helium + Hydrogen ONLY (zero Flash, zero flash-lite!)
    "visual_director": [
        {"id": "gemini-helium", "rpm": 5, "rpd": 20},
        {"id": "gemini-4-hydrogen", "rpm": 5, "rpd": 20},
    ],
    "workhorse": [
        {"id": "gemini-3.5-flash-lite", "rpm": 15, "rpd": 500},
        {"id": "gemini-3.1-flash-lite", "rpm": 15, "rpd": 500},
        {"id": "gemini-2.5-flash-lite", "rpm": 10, "rpd": 20},
    ],
    "filter_qa": [
        {"id": "gemma-4-31b-it", "rpm": 30, "rpd": 14400},
        {"id": "gemma-4-26b-a4b-it", "rpm": 30, "rpd": 14400},
        {"id": "gemini-decision-2", "rpm": 200, "rpd": 10000},
        {"id": "gemini-decision-1", "rpm": 200, "rpd": 10000},
    ],
    "tts": [
        {"id": "gemini-3.8-flash-tts", "rpm": 3, "rpd": 10},
        {"id": "gemini-3.8-flash-lite-tts", "rpm": 3, "rpd": 10},
        {"id": "gemini-3.1-flash-tts", "rpm": 3, "rpd": 10},
        {"id": "gemini-2.5-flash-tts", "rpm": 3, "rpd": 10},
    ],
    "transcribe": [
        {"id": "gemini-transcribe-1", "rpm": 30, "rpd": 300},
    ],
}

# Cloudflare Workers AI flux-1-schnell neuron costs
FLUX_DAILY_FREE_NEURONS = 10000.0
FLUX_COST_1024_4STEP = 57.6
FLUX_COST_1024_8STEP = 96.0
FLUX_COST_512_4STEP = 43.2


class FluxBudgetGuard:
    """Reserves daily free neurons for A/B 16:9 + Shorts thumbnails BEFORE background generation."""

    def __init__(self, planned_videos_today: int = 3, retries_per_thumb: int = 1, daily_limit: float = FLUX_DAILY_FREE_NEURONS):
        self.daily_limit = float(daily_limit)
        self.thumbs_per_video = 5  # 2 A/B 16:9 thumbnails + 3 9:16 Shorts covers
        self.planned_videos_today = max(1, int(planned_videos_today))
        self.reserved_for_thumbs = (
            self.planned_videos_today
            * self.thumbs_per_video
            * (1 + max(0, int(retries_per_thumb)))
            * FLUX_COST_1024_4STEP
        )
        self.spent_thumbs = 0.0
        self.spent_bg = 0.0

    @property
    def remaining_total(self) -> float:
        return max(0.0, self.daily_limit - self.spent_thumbs - self.spent_bg)

    @property
    def remaining_for_bg(self) -> float:
        # Unspent thumbnail reserve stays strictly protected
        unspent_reserve = max(0.0, self.reserved_for_thumbs - self.spent_thumbs)
        return max(0.0, self.remaining_total - unspent_reserve)

    def can_generate(self, purpose: str = "bg", cost: float = FLUX_COST_1024_4STEP) -> bool:
        if purpose == "thumbnail":
            return self.remaining_total >= cost
        return self.remaining_for_bg >= cost

    def record(self, purpose: str = "bg", cost: float = FLUX_COST_1024_4STEP) -> bool:
        if not self.can_generate(purpose, cost):
            return False
        if purpose == "thumbnail":
            self.spent_thumbs += cost
        else:
            self.spent_bg += cost
        return True

    def summary(self) -> dict[str, Any]:
        return {
            "daily_limit": self.daily_limit,
            "reserved_for_thumbs": round(self.reserved_for_thumbs, 1),
            "spent_thumbs": round(self.spent_thumbs, 1),
            "spent_bg": round(self.spent_bg, 1),
            "remaining_for_bg": round(self.remaining_for_bg, 1),
            "est_bg_images_left": int(self.remaining_for_bg // FLUX_COST_1024_4STEP),
        }


class ModelRouter:
    """Rotates through verified free AI Studio models with per-model cooldown & usage tracking."""

    def __init__(self, api_key: str | None = None):
        self.api_key = (api_key if api_key is not None else (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "")).strip()
        self.used: dict[str, int] = {}
        self.cooldown_until: dict[str, float] = {}

    def pick_models(self, role: str) -> list[str]:
        now = time.time()
        pool = ROLE_POOLS.get(role, ROLE_POOLS["workhorse"])
        ordered: list[str] = []
        for entry in pool:
            mid = entry["id"]
            if self.cooldown_until.get(mid, 0.0) > now:
                continue
            if self.used.get(mid, 0) >= int(entry["rpd"]):
                continue
            ordered.append(mid)
        return ordered

    def mark_used(self, model_id: str) -> None:
        self.used[model_id] = self.used.get(model_id, 0) + 1

    def mark_cooldown(self, model_id: str, seconds: float = 65.0) -> None:
        self.cooldown_until[model_id] = time.time() + max(5.0, seconds)

    def generate_json(
        self,
        prompt: str,
        role: str = "workhorse",
        temperature: float = 0.45,
        timeout: int = 45,
        caller=None,
        allow_lite_fallback: bool = False,
    ) -> tuple[dict[str, Any] | list[Any] | None, str]:
        """Try role pool in order, falling back cleanly on 429/404/5xx; returns (parsed_json, model_used)."""
        candidates = self.pick_models(role)
        if not candidates or (not self.api_key and caller is None):
            return None, ""
        # Strict quality lock: director NEVER silently downgrades to flash-lite unless explicitly opted in
        if role == "director" and allow_lite_fallback:
            candidates = candidates + [m for m in self.pick_models("workhorse") if m not in candidates]

        for mid in candidates:
            try:
                if caller is not None:
                    raw_text = caller(mid, prompt, temperature)
                else:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent?key={self.api_key}"
                    payload = {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
                    }
                    req = urllib.request.Request(
                        url,
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(raw_text)
                self.mark_used(mid)
                return parsed, mid
            except urllib.error.HTTPError as e:
                print(f"[ModelRouter.json:{role}] HTTP {e.code} on {mid}")
                if e.code == 429:
                    self.mark_cooldown(mid, 90.0)
                elif e.code in (400, 404):
                    self.mark_cooldown(mid, 3600.0)
                else:
                    self.mark_cooldown(mid, 30.0)
            except Exception as exc:
                print(f"[ModelRouter.json:{role}] ERR {exc.__class__.__name__} on {mid}: {exc}")
                self.mark_cooldown(mid, 30.0)
        return None, ""

    def filter_yes_no(self, prompt: str, timeout: int = 20, caller=None) -> tuple[bool | None, str]:
        """Use high-volume Gemma 4 / Decision pool (48,800 RPD combined) for cheap QA/filtering."""
        parsed, mid = self.generate_json(
            prompt + '\nReturn strict JSON only: {"pass": true/false, "reason": "short"}',
            role="filter_qa",
            temperature=0.0,
            timeout=timeout,
            caller=caller,
        )
        if isinstance(parsed, dict) and "pass" in parsed:
            return bool(parsed["pass"]), mid
        return None, mid

    def generate_raw_text(
        self,
        prompt: str,
        role: str = "visual_director",
        temperature: float = 0.8,
        max_output_tokens: int = 32768,
        timeout: int = 110,
        retries: int = 2,
    ) -> tuple[str, str]:
        """Strict role-locked raw text call (NEVER leaks visual_director to Flash or Lite)."""
        if not self.api_key:
            return "", "missing_api_key"
        ua = USER_AGENT
        for attempt in range(max(1, retries)):
            candidates = self.pick_models(role)
            if not candidates:
                if attempt + 1 < retries:
                    time.sleep(8)
                    continue
                return "", f"blocked_no_{role}_available"
            for mid in candidates:
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent?key={self.api_key}"
                    payload = {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": temperature,
                            "maxOutputTokens": max_output_tokens,
                        },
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
                    text = "".join(str(pt.get("text") or "") for pt in parts).strip()
                    if text:
                        self.mark_used(mid)
                        return text, mid
                except urllib.error.HTTPError as e:
                    print(f"[ModelRouter:{role}] HTTP {e.code} on {mid}")
                    self.mark_cooldown(mid, 90.0 if e.code == 429 else (3600.0 if e.code in (400, 404) else 25.0))
                except Exception as exc:
                    print(f"[ModelRouter:{role}] ERR {exc.__class__.__name__} on {mid}: {exc}")
                    self.mark_cooldown(mid, 25.0)
            if attempt + 1 < retries:
                time.sleep(6)
        return "", ""

    def analyze_youtube_outliers(
        self,
        youtube_urls: list[str],
        niche: str,
        max_urls: int = 3,
        timeout: int = 90,
    ) -> tuple[dict[str, Any] | None, str]:
        """Use Gemini's native free YouTube URL understanding (8 hrs/day free, zero scraping!).

        Extracts REAL specific opening DNA — NO generic hook labels like 'shock contrast/myth-bust'.
        Uses script_director (Hydrogen + Flash) ONLY.
        """
        clean_urls = [u.strip() for u in (youtube_urls or []) if u and "youtube.com/watch" in u or (u and "youtu.be/" in u)][:max_urls]
        if not clean_urls or not self.api_key:
            return None, "no_urls_or_key"
        prompt = (
            f"Watch the opening 25 seconds and pacing shifts of these top-performing {niche} YouTube videos. "
            "Do NOT use generic labels like 'shock contrast', 'myth-bust', or 'curiosity gap'. "
            "Describe specifically and concretely what actually held attention:\n"
            "1) Exact opening move (what concrete image, number, contradiction, or scene appears in sentence 1)\n"
            "2) Visual reveal timing (when the key proof/object appears relative to the spoken claim)\n"
            "3) Sentence cadence and transition logic into the explanation\n"
            "4) What to avoid copying verbatim so a new original video stays 100% unique.\n"
            'Return strict JSON: {"observed_openings": [{"concrete_opening_move": "...", "visual_reveal_timing": "...", '
            '"cadence_and_transitions": "...", "avoid_copying": "..."}], "synthesis_notes": "..."}'
        )
        parts: list[dict[str, Any]] = [
            {"fileData": {"fileUri": u, "mimeType": "video/*"}} for u in clean_urls
        ]
        parts.append({"text": prompt})
        candidates = self.pick_models("script_director")
        for mid in candidates:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent?key={self.api_key}"
                payload = {
                    "contents": [{"parts": parts}],
                    "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"},
                }
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(raw_text)
                self.mark_used(mid)
                return parsed, mid
            except urllib.error.HTTPError as e:
                self.mark_cooldown(mid, 90.0 if e.code == 429 else (3600.0 if e.code in (400, 404) else 25.0))
            except Exception:
                self.mark_cooldown(mid, 25.0)
        return None, ""

    def verify_image_relevance(
        self,
        image_path: str,
        subject_query: str,
        narration: str = "",
        timeout: int = 65,
    ) -> tuple[bool, str, str]:
        """Free Vision off-topic photo filter using Gemma 4 31B/26B (28,800 RPD — ZERO Helium/Hydrogen/Flash cost!).

        Returns (keep_image: bool, model_used: str, reason: str).
        Rejects clearly off-topic images (e.g. random technician, unrelated stock photo, text slide, watermark).
        """
        import base64
        import io
        from PIL import Image

        if not self.api_key or not image_path or not os.path.exists(image_path):
            return True, "skipped", "no_key_or_file"
        try:
            with Image.open(image_path) as im:
                im = im.convert("RGB")
                im.thumbnail((512, 512), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=80)
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception as e:
            return False, "local_check", f"unreadable_image({e})"

        prompt = (
            f"You are a strict documentary photo editor checking image relevance.\n"
            f"Requested subject: \"{subject_query}\"\n"
            f"Narration context: \"{narration[:220]}\"\n"
            "Does this image ACTUALLY show the requested subject (or closely authentic archival/scientific context)? "
            "Reject if it is off-topic, a random unrelated person/lab/office, a watermarked stock graphic, a screenshot, or a text-only slide.\n"
            'Return strict JSON ONLY: {"relevant": true/false, "reason": "short 3-8 words"}'
        )
        # Strictly free Gemma 4 vision-capable pool (zero impact on Helium/Hydrogen/Flash!)
        vision_pool = [m for m in self.pick_models("filter_qa") if m.startswith("gemma-4")]
        if not vision_pool:
            return True, "skipped", "no_gemma_available"
        for mid in vision_pool:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{mid}:generateContent?key={self.api_key}"
                payload = {
                    "contents": [{
                        "parts": [
                            {"inlineData": {"mimeType": "image/jpeg", "data": b64}},
                            {"text": prompt},
                        ]
                    }],
                    "generationConfig": {"temperature": 0.0},
                }
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=65) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
                self.mark_used(mid)
                parsed = None
                if "{" in raw_text and raw_text.rfind("}") > raw_text.find("{"):
                    try:
                        parsed = json.loads(raw_text[raw_text.find("{") : raw_text.rfind("}") + 1])
                    except Exception:
                        parsed = None
                if isinstance(parsed, dict) and "relevant" in parsed:
                    return bool(parsed["relevant"]), mid, str(parsed.get("reason") or "")
                print(f"[router:vision] {mid} non-JSON: {raw_text[:160]}")
                low = raw_text.lower()
                tokens = set("".join(ch if ch.isalnum() else " " for ch in low).split())
                no_hit = bool(tokens & {"no", "irrelevant", "reject", "mismatch", "watermark", "stock"})
                yes_hit = bool(tokens & {"yes", "relevant", "pass", "match"})
                if no_hit and not yes_hit:
                    return False, mid, "text_no"
                if yes_hit and not no_hit:
                    return True, mid, "text_yes"
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", "ignore")[:240]
                print(f"[router:vision] {mid} HTTP {e.code}: {err_body}")
                self.mark_cooldown(mid, 60.0 if e.code == 429 else 30.0)
            except Exception as e:
                print(f"[router:vision] {mid} err: {e}")
                self.mark_cooldown(mid, 25.0)
        return True, "fallback_open", "vision_unavailable"
