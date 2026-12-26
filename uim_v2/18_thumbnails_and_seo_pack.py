#!/usr/bin/env python3
"""
uim_v2/18_thumbnails_and_seo_pack.py
------------------------------------
Zero-waste Packaging & Thumbnail Engine:
  - Uses FREE gemini-3.5-flash-lite (STRICTLY for non-visual packaging: A/B titles,
    2-4 word non-repeating thumbnail hook text, Flux prompts, description, tags,
    pinned comment — saving Flash 60 RPD & Helium/Hydrogen 40 RPD 100% for the video!).
  - Uses FREE Cloudflare Workers AI (@cf/black-forest-labs/flux-1-schnell)
    to generate 2 contrasting A/B thumbnail backgrounds (thumb_a.png, thumb_b.png).
  - Applies clean 60/30/10 high-contrast bold typography overlay (1280x720)
    and validates BOTH thumbnails with the 5-second Color QA gate.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import pathlib
import sys
from typing import Any

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
CF_FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell"
LITE_PACKAGING_MODELS = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _hex_rgb(hex_str: str, fallback: tuple[int, int, int] = (13, 13, 13)) -> tuple[int, int, int]:
    h = (hex_str or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except Exception:
            pass
    return fallback


def generate_seo_and_thumb_specs_with_lite(
    topic: str,
    niche: str,
    color_sys: dict[str, Any],
    dry_run: bool = False,
) -> dict[str, Any]:
    """Generate A/B titles, 2-4 word non-repeating thumbnail texts, Flux prompts & SEO via flash-lite ONLY."""
    primary = color_sys.get("mood_60") or color_sys.get("primary_hex") or "#0D0D0D"
    accent = color_sys.get("hook_10") or color_sys.get("accent_hex") or "#E1251B"
    fallback: dict[str, Any] = {
        "model_used": "deterministic_dry_run" if dry_run else "deterministic_fallback",
        "titles": [
            f"{topic} — The Hidden Engineering",
            f"Inside {topic}: What Historians Missed",
            f"{topic} (Explained With Evidence)",
        ],
        "description": f"An explain-first documentary breaking down {topic} ({niche}). Calm, factual analysis built from primary records and visual storytelling.",
        "tags": [niche, "documentary", "history explained", "deep dive", topic.lower()[:40]],
        "pinned_comment": f"Which moment about {topic} surprised you most?",
        "thumb_a": {
            "text": "THE HIDDEN CAUSE",
            "flux_prompt": f"Dramatic cinematic documentary scene representing {topic}, soft black {primary} mood shadows, single stark {accent} rim light, crisp focal subject, no text, photorealistic editorial lighting",
        },
        "thumb_b": {
            "text": "POINT OF BREAK",
            "flux_prompt": f"Stark editorial archival close-up depicting the turning point of {topic}, high contrast directional spotlight cutting through dark {primary} haze, subtle {accent} highlight, zero text, documentary film still",
        },
    }
    if dry_run:
        return fallback

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return fallback

    prompt = (
        f"Create YouTube packaging JSON for a mature USA/UK male 30-45 {niche} documentary on: '{topic}'.\n"
        f"Color palette: primary={primary}, accent={accent}.\n"
        "STRICT RULES:\n"
        "- titles: 3 grounded, authoritative curiosity titles (no hype/clickbait caps).\n"
        "- thumb_a and thumb_b: each has 'text' (2-4 UPPERCASE punchy words that DO NOT repeat title words) "
        "and 'flux_prompt' (photorealistic no-text dark editorial image prompt using the color palette).\n"
        "- description: 2 tight SEO sentences.\n"
        "- tags: 6 short keywords.\n"
        "- pinned_comment: 1 mature discussion question.\n"
        "Return ONLY valid JSON."
    )
    try:
        import requests  # type: ignore
        ua = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
        for model in LITE_PACKAGING_MODELS:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            resp = requests.post(
                url,
                headers={"User-Agent": ua, "Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.6, "maxOutputTokens": 1024, "responseMimeType": "application/json"}},
                timeout=25,
            )
            if not resp.ok:
                print(f"[seo_lite] HTTP {resp.status_code} on {model}: {resp.text[:160]}")
                continue
            raw = (
                resp.json().get("candidates", [{}])[0]
                .get("content", {}).get("parts", [{}])[0].get("text", "").strip()
            )
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("thumb_a") and parsed.get("thumb_b"):
                parsed["model_used"] = model
                return parsed
    except Exception as exc:
        print(f"[seo_lite] fallback after error: {exc.__class__.__name__}: {exc}")
    return fallback


def generate_cf_flux_image(
    prompt: str,
    out_png: pathlib.Path,
    color_sys: dict[str, Any],
    dry_run: bool = False,
) -> dict[str, Any]:
    """Generate a 1280x720 thumbnail background via Cloudflare Workers AI Flux (free tier)."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    acct = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    tok = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()

    if not dry_run and acct and tok:
        try:
            import requests  # type: ignore
            ua = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
            url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{CF_FLUX_MODEL}"
            resp = requests.post(
                url,
                headers={"Authorization": f"Bearer {tok}", "User-Agent": ua, "Content-Type": "application/json"},
                json={"prompt": prompt, "steps": 4},
                timeout=60,
            )
            if resp.ok:
                ctype = resp.headers.get("Content-Type", "")
                if "application/json" in ctype:
                    b64 = resp.json().get("result", {}).get("image", "")
                    if b64:
                        out_png.write_bytes(base64.b64decode(b64))
                        return {"ok": True, "source": "cloudflare_flux", "path": str(out_png)}
                elif len(resp.content) > 4000:
                    out_png.write_bytes(resp.content)
                    return {"ok": True, "source": "cloudflare_flux", "path": str(out_png)}
        except Exception as exc:
            err = f"cf_flux_error:{exc.__class__.__name__}"
        else:
            err = f"cf_flux_http_{resp.status_code}:{resp.text[:140]}"
    else:
        err = "dry_run_gradient" if dry_run else "cf_credentials_missing"

    # Clean matte editorial fallback background respecting 60/30/10 palette
    p_rgb = _hex_rgb(color_sys.get("mood_60") or color_sys.get("primary_hex") or "#0D0D0D", (13, 13, 13))
    a_rgb = _hex_rgb(color_sys.get("hook_10") or color_sys.get("accent_hex") or "#E1251B", (225, 37, 27))
    im = Image.new("RGB", (1280, 720), p_rgb)
    draw = ImageDraw.Draw(im)
    # Subtle off-center spotlight band so B&W contrast + shadow checks stay realistic
    for r in range(380, 0, -18):
        t = (380 - r) / 380.0
        col = (
            min(255, int(p_rgb[0] + (a_rgb[0] - p_rgb[0]) * 0.42 * t)),
            min(255, int(p_rgb[1] + (a_rgb[1] - p_rgb[1]) * 0.42 * t)),
            min(255, int(p_rgb[2] + (a_rgb[2] - p_rgb[2]) * 0.42 * t)),
        )
        draw.ellipse([780 - r, 340 - r, 780 + r, 340 + r], fill=col)
    im.save(out_png)
    return {"ok": True, "source": err, "path": str(out_png)}


def compose_thumbnail_with_text(
    bg_png: pathlib.Path,
    out_png: pathlib.Path,
    hook_text: str,
    color_sys: dict[str, Any],
) -> pathlib.Path:
    """Apply clean 1280x720 dark scrim + bold 2-4 word uppercase typography in 60/30/10 palette."""
    with Image.open(bg_png) as raw:
        im = raw.convert("RGBA").resize((1280, 720), Image.LANCZOS)

    # Soft left-side dark scrim for crisp phone-size readability
    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for x in range(0, 760):
        alpha = int(195 * (1 - x / 760.0))
        od.line([(x, 0), (x, 720)], fill=(13, 13, 13, alpha))
    im = Image.alpha_composite(im, overlay).convert("RGB")

    draw = ImageDraw.Draw(im)
    sec_rgb = _hex_rgb(color_sys.get("subject_30") or color_sys.get("secondary_hex") or "#E2E2E2", (226, 226, 226))
    acc_rgb = _hex_rgb(color_sys.get("hook_10") or color_sys.get("accent_hex") or "#E1251B", (225, 37, 27))

    words = [w for w in str(hook_text or "THE TRUTH").upper().split() if w][:4]
    lines = [" ".join(words[:2]), " ".join(words[2:])] if len(words) > 2 else [" ".join(words)]
    lines = [ln for ln in lines if ln]

    font = _load_font(104)
    y = 220 if len(lines) == 2 else 285
    # Crisp accent bar anchoring hook block
    draw.rectangle([76, y - 34, 210, y - 16], fill=acc_rgb)
    for i, ln in enumerate(lines):
        col = sec_rgb if i == 0 else acc_rgb
        draw.text((80, y + 4), ln, font=font, fill=(10, 10, 10))  # soft drop shadow
        draw.text((76, y), ln, font=font, fill=col)
        y += 126

    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png, quality=92)
    return out_png


def build_ab_thumbnails_and_seo(
    topic: str,
    niche: str,
    color_sys: dict[str, Any],
    out_dir: pathlib.Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Full free pipeline: flash-lite SEO specs -> Cloudflare Flux A/B -> typography -> 5s Color QA."""
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = generate_seo_and_thumb_specs_with_lite(topic, niche, color_sys, dry_run=dry_run)

    # Load 5-second Color QA from module 14
    ck = None
    try:
        spec = importlib.util.spec_from_file_location("uim_ck_18", str(HERE / "14_color_kit_and_blueprint.py"))
        ck = importlib.util.module_from_spec(spec)
        sys.modules["uim_ck_18"] = ck
        spec.loader.exec_module(ck)
    except Exception:
        ck = None

    thumbs_out: dict[str, Any] = {}
    for key in ("thumb_a", "thumb_b"):
        cfg = specs.get(key) or {"text": "THE TRUTH", "flux_prompt": topic}
        bg_path = out_dir / f"{key}_bg.png"
        final_path = out_dir / f"{key}.png"
        gen = generate_cf_flux_image(str(cfg.get("flux_prompt", topic)), bg_path, color_sys, dry_run=dry_run)
        compose_thumbnail_with_text(bg_path, final_path, str(cfg.get("text", "THE TRUTH")), color_sys)
        qa = ck.check_thumbnail_color_qa(final_path) if (ck and hasattr(ck, "check_thumbnail_color_qa")) else None
        thumbs_out[key] = {
            "text": cfg.get("text"),
            "source": gen.get("source"),
            "path": str(final_path),
            "color_qa": qa,
        }

    bundle = {
        "topic": topic,
        "niche": niche,
        "packaging_model": specs.get("model_used"),
        "titles": specs.get("titles", []),
        "description": specs.get("description", ""),
        "tags": specs.get("tags", []),
        "pinned_comment": specs.get("pinned_comment", ""),
        "thumbnails": thumbs_out,
    }
    (out_dir / "seo_and_thumbs.json").write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    return bundle
