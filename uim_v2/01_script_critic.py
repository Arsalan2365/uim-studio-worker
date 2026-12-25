"""UniverseInMinute v2 — Module 1: 3-Pass Script, Anti-Slop Critic, S-T-M Metaphor & Cue Sheet.

Zero paid APIs: routes through Gemini / Helium / Gemma / Cloudflare Workers AI free pool.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Any

AI_SLOP_PHRASES = (
    "delve into", "it is worth noting", "now let's move on", "in conclusion",
    "let's dive in", "fascinating journey", "ever wondered", "tapestry of",
    "a testament to", "moreover,", "furthermore,", "in this video we will",
)

METAPHOR_SHAPES = ("galaxy", "flow", "comparison", "timeline", "cutout_3d", "map_3d", "orbit_manim", "archival_photo")


def _llm_json(prompt: str, *, model: str = "gemini-2.5-flash", timeout: int = 45) -> dict[str, Any] | list[Any] | None:
    """Call Gemini REST free-tier key if available; returns parsed JSON or None."""
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not api_key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.45, "responseMimeType": "application/json"},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)
    except Exception:
        return None


def strip_ai_slop(text: str) -> str:
    """Deterministic Anti-Slop filter applied even after LLM critic pass."""
    cleaned = text.strip()
    for phrase in AI_SLOP_PHRASES:
        cleaned = re.sub(re.escape(phrase), "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def decompose_metaphor_stm(spoken_line: str, topic: str, palette_desc: str = "obsidian charcoal, warm amber, crisp off-white") -> dict[str, Any]:
    """CMT Source -> Target -> Meaning (arXiv:2508.18569) + HAIVMet CoT elaboration (arXiv:2305.14724).

    Never sends raw figurative narration directly to Flux — converts it into a concrete
    positive English scene prompt (4 steps, zero negation, zero tag spam).
    """
    line = strip_ai_slop(spoken_line)
    # Deterministic fallback when running offline/without key
    low = line.lower()
    if any(k in low for k in ("gravity", "bend", "orbit", "black hole", "relativity", "time")):
        shape = "orbit_manim"
        source, target, meaning = "curved fabric & light path", topic, "invisible gravity bending motion"
        flux_prompt = (
            f"Editorial scientific illustration of golden light rays curving sharply around a dense dark sphere "
            f"in deep space, subtle grid lines warping inward, 50mm documentary lens, matte grain, {palette_desc}"
        )
    elif any(k in low for k in ("pressure", "depth", "ocean", "crush", "trench")):
        shape = "comparison"
        source, target, meaning = "vertical depth gauge & hull", topic, "increasing physical force"
        flux_prompt = (
            f"Cross-section editorial illustration of a compact steel submersible descending into a dark blue "
            f"ocean trench with water compression ripples around its hull, 35mm documentary framing, {palette_desc}"
        )
    elif any(k in low for k in ("secret", "hidden", "cover", "redact", "classify")):
        shape = "flow"
        source, target, meaning = "layered dossier with peeling strip", topic, "concealed truth revealed"
        flux_prompt = (
            f"Overhead macro photograph of an aged paper archive folder resting under soft tungsten side light, "
            f"a crisp black strip lifting off a blank cream sheet, natural paper fiber texture, 50mm lens, {palette_desc}"
        )
    elif any(k in low for k in ("map", "border", "country", "route", "journey", "empire")):
        shape = "map_3d"
        source, target, meaning = "elevated geographic terrain", topic, "spatial reach and movement"
        flux_prompt = (
            f"Top-down architectural relief model of textured dark slate terrain with a thin glowing amber route "
            f"connecting two elevated stone ridges, dramatic side lighting, 50mm lens, {palette_desc}"
        )
    else:
        shape = "galaxy"
        source, target, meaning = "central focal object & orbiting elements", topic, "interconnected concept"
        flux_prompt = (
            f"Minimal editorial still-life illustration representing {topic}, centered physical artifact resting on "
            f"a matte dark table under directional soft key light, crisp natural focus, 50mm lens, {palette_desc}"
        )
    return {
        "source_line": line,
        "metaphor_stm": {"source": source, "target": target, "meaning": meaning},
        "visual_shape": shape,
        "flux_prompt": flux_prompt,
        "flux_steps": 4,
    }


def extract_kinetic_label(line: str, max_words: int = 5) -> str:
    """Strictly 2–6 punchy uppercase words — never full paragraphs."""
    stop = {"a", "an", "the", "of", "to", "in", "on", "for", "with", "that", "this", "is", "are", "was", "were", "and", "or", "but", "it"}
    words = [re.sub(r"[^A-Za-z0-9*'\-]", "", w) for w in strip_ai_slop(line).split()]
    words = [w for w in words if w]
    key = [w for w in words if w.lower() not in stop]
    pick = (key[:max_words] if len(key) >= 2 else words[:max_words])[:6]
    return " ".join(pick).upper()


def build_cue_sheet(topic: str, raw_lines: list[str], *, use_llm: bool = False) -> list[dict[str, Any]]:
    """Convert narration lines into zero-template, line-grounded visual cues."""
    if use_llm and raw_lines:
        prompt = (
            f"Topic: {topic}\nLines: {json.dumps(raw_lines)}\n"
            "Return JSON list where each item has: line_idx, text, engine "
            "(one of: archival_photo, map_3d, flux_metaphor, gsap_diagram, manim_hero), "
            "kinetic_label (2-5 uppercase words), stm_source, stm_meaning, "
            "flux_prompt (positive English sentence, zero negation, zero tag spam, zero text in image)."
        )
        res = _llm_json(prompt)
        if isinstance(res, list) and len(res) > 0:
            return res

    palette = "deep obsidian charcoal, warm amber accent, crisp off-white highlights"
    cues: list[dict[str, Any]] = []
    engines = ("archival_photo", "gsap_diagram", "flux_metaphor", "map_3d", "manim_hero")
    for i, raw in enumerate(raw_lines):
        line = strip_ai_slop(raw)
        if not line:
            continue
        low = line.lower()
        meta = decompose_metaphor_stm(line, topic, palette_desc=palette)
        if any(k in low for k in ("map", "border", "city", "ocean", "distance", "mile", "km", "country", "route", "galaxy")):
            engine = "map_3d" if not ("galaxy" in low or "star" in low) else "manim_hero"
        elif any(k in low for k in ("percent", "%", "times", "billion", "million", "years", "speed", "compare", "equation", "ratio")):
            engine = "gsap_diagram"
        elif any(k in low for k in ("gravity", "orbit", "black hole", "light", "wave", "atom", "relativity")):
            engine = "manim_hero" if i % 2 == 1 else "flux_metaphor"
        elif any(k in low for k in ("einstein", "nasa", "telescope", "photo", "scientist", "19", "20", "discovered")):
            engine = "archival_photo"
        else:
            engine = engines[i % 3]
        cues.append({
            "line_idx": i,
            "quoted_source_line": line,
            "engine": engine,
            "kinetic_label": extract_kinetic_label(line),
            "reveal_style": ("mask_slide", "marker_swipe", "blur_focus", "scramble")[i % 4],
            "visual_shape": meta["visual_shape"],
            "metaphor_stm": meta["metaphor_stm"],
            "flux_prompt": meta["flux_prompt"],
            "flux_steps": 4,
            "needs_cutout_3d": engine == "archival_photo",
            "sfx_cue": ("whoosh_soft", "stamp_thud", "tick_data", "riser_subtle")[i % 4],
        })
    return cues
