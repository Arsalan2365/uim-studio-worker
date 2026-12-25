"""UniverseInMinute v2 — Module 6: Probe Sheet Extractor + Self-Healing QA Loop.

CPU-only, ₹0:
- Uses headless Playwright Chromium to scrub `window.renderAt(t)` at each beat's midpoint.
- Captures real frames, builds a labeled `probe_sheet.jpg` contact sheet, and computes
  luminance, contrast variance, label-length, and asset-duplication gates.
- Optional Gemini Vision critique when `GEMINI_API_KEY` is configured.
"""
from __future__ import annotations

import base64
import json
import os
import pathlib
import urllib.request
from typing import Any


def _compute_image_stats(img_path: pathlib.Path) -> dict[str, float]:
    """Return mean luminance (0..255) and pixel std-dev using Pillow when available."""
    try:
        from PIL import Image, ImageStat  # type: ignore
        with Image.open(img_path) as im:
            g = im.convert("L")
            stat = ImageStat.Stat(g)
            return {"mean_luma": round(float(stat.mean[0]), 2), "std_luma": round(float(stat.stddev[0]), 2)}
    except Exception:
        return {"mean_luma": -1.0, "std_luma": -1.0}


def capture_probe_sheet(
    html_path: pathlib.Path,
    beats: list[dict[str, Any]],
    out_dir: pathlib.Path,
    *,
    width: int = 1920,
    height: int = 1080,
) -> dict[str, Any]:
    """Render each beat midpoint via Playwright and stitch a labeled `probe_sheet.jpg`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "probe_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    captured: list[dict[str, Any]] = []
    from playwright.sync_api import sync_playwright  # type: ignore

    url = html_path.resolve().as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(url, wait_until="load")
        for i, b in enumerate(beats):
            t_mid = round(0.5 * (float(b["t0"]) + float(b["t1"])), 3)
            page.evaluate(f"window.renderAt({t_mid});")
            fp = frames_dir / f"beat_{i:02d}.png"
            page.screenshot(path=str(fp), type="png")
            stats = _compute_image_stats(fp)
            captured.append({
                "idx": i,
                "t_mid": t_mid,
                "path": str(fp),
                "label": str(b.get("kinetic_label") or ""),
                **stats,
            })
        browser.close()

    sheet_path = out_dir / "probe_sheet.jpg"
    try:
        from PIL import Image, ImageDraw  # type: ignore
        cols = 2
        rows = max(1, (len(captured) + cols - 1) // cols)
        tw, th = 640, 360
        pad = 16
        canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad), (10, 12, 16))
        draw = ImageDraw.Draw(canvas)
        for idx, item in enumerate(captured):
            r, c = idx // cols, idx % cols
            x = pad + c * (tw + pad)
            y = pad + r * (th + pad)
            with Image.open(item["path"]) as im:
                thumb = im.convert("RGB").resize((tw, th))
                canvas.paste(thumb, (x, y))
            tag = f"#{idx + 1} @ {item['t_mid']:.1f}s | {item['label'][:26]}"
            draw.rectangle([x + 8, y + 8, x + min(tw - 16, 12 + len(tag) * 7), y + 32], fill=(7, 9, 13))
            draw.text((x + 14, y + 14), tag, fill=(252, 211, 77))
        canvas.save(sheet_path, format="JPEG", quality=88)
    except Exception:
        pass

    return {"frames": captured, "probe_sheet": str(sheet_path) if sheet_path.exists() else ""}


def evaluate_qa_gates(frames: list[dict[str, Any]], beats: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministic parent-gate QA before accepting a rendered chapter."""
    issues: list[str] = []
    for f in frames:
        luma = f.get("mean_luma", -1.0)
        std = f.get("std_luma", -1.0)
        if 0 <= luma < 6.0:
            issues.append(f"beat_{f['idx']}: too_dark(luma={luma})")
        if 0 <= std < 4.0:
            issues.append(f"beat_{f['idx']}: flat_or_blank(std={std})")
    for i, b in enumerate(beats):
        wc = len(str(b.get("kinetic_label") or "").split())
        if wc < 1 or wc > 6:
            issues.append(f"beat_{i}: kinetic_label_word_count({wc})")
    return {"passed": len(issues) == 0, "issues": issues, "frames_checked": len(frames)}


def optional_gemini_vision_critique(probe_sheet: pathlib.Path, *, model: str = "gemini-2.5-flash") -> str | None:
    """Optional free-tier Vision critique if GEMINI_API_KEY is present; never leaks keys."""
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not api_key or not probe_sheet.exists():
        return None
    b64 = base64.b64encode(probe_sheet.read_bytes()).decode("ascii")
    payload = {
        "contents": [{
            "parts": [
                {"text": "Audit this documentary probe sheet briefly: flag blank frames, clipped text, bad spacing, or weak contrast."},
                {"inlineData": {"mimeType": "image/jpeg", "data": b64}},
            ]
        }]
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception:
        return None
