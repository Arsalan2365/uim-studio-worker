"""UniverseInMinute v3 — Module 14: Color Kit QA (60/30/10) + 60-Min Master Visual Blueprint (2+2 / 36-38 Budget Guard).

Implements:
1. Exact Thumbnail & Scene Color Psychology rules (60% mood / 30% subject / 10% single hook accent,
   soft black #0D0D0D instead of crushed #000000, off-white #E2E2E2, banned clash pairs).
2. Automated 5-Second Thumbnail Color QA Check (grayscale contrast + phone-size feed test + shadow detail check).
3. VisualBudgetGuard for the 40 RPD Helium+Hydrogen visual pool:
   - Max 4 calls for Master Blueprint (2 halves: 0-30 min + 30-60 min, plus 2 retry calls)
   - Remaining 36-38 calls strictly protected for Continuous-World coding & targeted QA tweaks.
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import numpy as np
from PIL import Image

# Exact verified hex palette from Thumbnail Color Kit
HEX_PALETTE: dict[str, str] = {
    "yellow": "#FFD400",
    "blue": "#1E6FFF",
    "green": "#00B140",
    "red": "#E1251B",
    "orange": "#FF7A00",
    "pink": "#FF4FA3",
    "gray": "#8A8F98",
    "purple": "#7B2FF7",
    "white": "#E2E2E2",   # Off-white so it never vanishes in YouTube light mode
    "black": "#0D0D0D",   # Soft black so shadows retain detail on phones
}

# Documentary-tuned 60/30/10 systems per UniverseInMinute niche
NICHE_COLOR_SYSTEMS: dict[str, dict[str, Any]] = {
    "history": {
        "mood_60": "#0D0D0D",
        "subject_30": "#E2E2E2",
        "hook_10": "#E1251B",
        "note": "Soft black stage, crisp archival off-white, ONE red accent for conflict/loss/key fracture.",
    },
    "ancient": {
        "mood_60": "#0D0D0D",
        "subject_30": "#E2E2E2",
        "hook_10": "#FFD400",
        "note": "Soft black stage, textured stone/off-white hero, ONE warm gold-yellow accent for discovery.",
    },
    "mystery": {
        "mood_60": "#0D0D0D",
        "subject_30": "#8A8F98",
        "hook_10": "#E1251B",
        "note": "Silence in soft black, muted gray secondary context, ONE red element only.",
    },
    "universe": {
        "mood_60": "#0D0D0D",
        "subject_30": "#7B2FF7",
        "hook_10": "#FFD400",
        "note": "Deep dark space, purple strictly as light/glow (never flat fill), ONE warm yellow hook.",
    },
    "ocean": {
        "mood_60": "#0B1628",
        "subject_30": "#E2E2E2",
        "hook_10": "#FF7A00",
        "note": "Deep blue trust/depth base, crisp off-white subject, ONE warm orange rim/hook accent.",
    },
    "inventions": {
        "mood_60": "#1E6FFF",
        "subject_30": "#E2E2E2",
        "hook_10": "#FF7A00",
        "note": "Clean blue explainer base, crisp off-white object, ONE orange hook accent.",
    },
    "general": {
        "mood_60": "#8A8F98",
        "subject_30": "#0D0D0D",
        "hook_10": "#E1251B",
        "note": "Desaturated gray crowd behind ONE bold hero focal accent.",
    },
}

# Pairs that clash or lose contrast at mobile feed size
BANNED_PAIRS: set[frozenset[str]] = {
    frozenset({"red", "orange"}),
    frozenset({"yellow", "white"}),
    frozenset({"pink", "orange"}),
}


def validate_palette_pair(color_a: str, color_b: str, allow_profit_loss: bool = False) -> tuple[bool, str]:
    """Reject banned clashing or zero-contrast pairs (red+green allowed only for profit vs loss)."""
    a, b = color_a.strip().lower(), color_b.strip().lower()
    pair = frozenset({a, b})
    if pair in BANNED_PAIRS:
        return False, f"banned_clash({a}+{b})"
    if pair == frozenset({"red", "green"}) and not allow_profit_loss:
        return False, "red_green_reserved_for_profit_loss_only"
    return True, "ok"


def get_niche_color_system(niche: str) -> dict[str, Any]:
    key = (niche or "history").strip().lower()
    chosen_name, chosen_cfg = "history", NICHE_COLOR_SYSTEMS["history"]
    for name, cfg in NICHE_COLOR_SYSTEMS.items():
        if name in key or key in name:
            chosen_name, chosen_cfg = name, cfg
            break
    return {
        "niche": chosen_name,
        **chosen_cfg,
        "primary_hex": chosen_cfg["mood_60"],
        "secondary_hex": chosen_cfg["subject_30"],
        "accent_hex": chosen_cfg["hook_10"],
    }


def check_thumbnail_color_qa(image_path: str | pathlib.Path) -> dict[str, Any]:
    """Automated 5-Second Color Check (grayscale contrast, phone-size pop, soft-black shadow detail)."""
    p = pathlib.Path(image_path)
    if not p.exists():
        return {"ok": False, "reason": "file_missing"}

    img = Image.open(p).convert("RGB")
    arr = np.asarray(img, dtype=np.float32)

    # 1. Black & white grayscale separation test
    gray = np.asarray(img.convert("L"), dtype=np.float32)
    bw_std = float(gray.std())
    p5, p95 = float(np.percentile(gray, 5)), float(np.percentile(gray, 95))
    bw_range = p95 - p5
    bw_ok = (bw_std >= 32.0 and bw_range >= 120.0)

    # 2. Phone-size feed test (shrink to 168x94 like mobile YouTube feed)
    small = img.resize((168, 94), Image.LANCZOS)
    s_hsv = np.asarray(small.convert("HSV"), dtype=np.float32)
    sat = s_hsv[:, :, 1] / 255.0
    val = s_hsv[:, :, 2] / 255.0
    loud_mask = (sat >= 0.60) & (val >= 0.45)
    loud_pct = float(loud_mask.mean() * 100.0)
    # Ideal "one hook color" zone: roughly 1% to 22% loud pixels (never 0%, never screaming everywhere)
    hook_pop_ok = (0.8 <= loud_pct <= 28.0)

    # 3. Crushed pure #000000 check (prefer soft black #0D0D0D so phones keep shadow detail)
    pure_black_pct = float(((arr[:, :, 0] <= 2) & (arr[:, :, 1] <= 2) & (arr[:, :, 2] <= 2)).mean() * 100.0)
    shadow_ok = pure_black_pct <= 35.0

    issues: list[str] = []
    if not bw_ok:
        issues.append(f"weak_bw_contrast(std={bw_std:.1f},range={bw_range:.1f})")
    if not hook_pop_ok:
        issues.append(f"hook_saturation_out_of_range(loud_pct={loud_pct:.1f}%)")
    if not shadow_ok:
        issues.append(f"crushed_pure_black(pct={pure_black_pct:.1f}%)")

    return {
        "ok": len(issues) == 0,
        "bw_std": round(bw_std, 1),
        "bw_range": round(bw_range, 1),
        "phone_loud_pct": round(loud_pct, 1),
        "pure_black_pct": round(pure_black_pct, 1),
        "issues": issues,
    }


class VisualBudgetGuard:
    """Enforces Arsalan's locked 40 RPD Helium+Hydrogen budget split per 60-min video.

    - Blueprint phase: target 2 calls (0-30 min + 30-60 min), hard max 4 (incl. 2 retries).
    - Coding + QA tweak phase: ALL remaining calls (36-38 RPD).
    """

    def __init__(self, daily_visual_rpd: int = 40, blueprint_max: int = 4, tweak_reserve: int = 6):
        self.daily_visual_rpd = int(daily_visual_rpd)
        self.blueprint_max = int(blueprint_max)
        self.tweak_reserve = int(tweak_reserve)
        self.blueprint_used = 0
        self.coding_used = 0
        self.tweak_used = 0

    @property
    def total_used(self) -> int:
        return self.blueprint_used + self.coding_used + self.tweak_used

    @property
    def remaining(self) -> int:
        return max(0, self.daily_visual_rpd - self.total_used)

    @property
    def coding_allowance_left(self) -> int:
        return max(0, self.remaining - max(0, self.tweak_reserve - self.tweak_used))

    def can_call(self, phase: str) -> bool:
        if self.remaining <= 0:
            return False
        if phase == "blueprint":
            return self.blueprint_used < self.blueprint_max
        if phase == "coding":
            return self.coding_allowance_left > 0
        if phase == "tweak":
            return self.remaining > 0
        return False

    def record(self, phase: str) -> bool:
        if not self.can_call(phase):
            return False
        if phase == "blueprint":
            self.blueprint_used += 1
        elif phase == "coding":
            self.coding_used += 1
        elif phase == "tweak":
            self.tweak_used += 1
        return True

    def summary(self) -> dict[str, Any]:
        return {
            "daily_visual_rpd": self.daily_visual_rpd,
            "blueprint_used": self.blueprint_used,
            "blueprint_max": self.blueprint_max,
            "coding_used": self.coding_used,
            "tweak_used": self.tweak_used,
            "tweak_reserve_left": max(0, self.tweak_reserve - self.tweak_used),
            "remaining_total": self.remaining,
        }


def build_60min_blueprint_halves(
    router,
    full_script: str,
    niche: str,
    topic: str,
    budget: VisualBudgetGuard | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Generate a full 60-min Master Visual Blueprint in 2 halves (0-30 min, 30-60 min).

    Uses strictly `visual_director` (Helium + Hydrogen ONLY) with 2+2 budget protection.
    """
    guard = budget or VisualBudgetGuard()
    color_sys = get_niche_color_system(niche)
    words = full_script.split()
    mid = max(1, len(words) // 2)
    halves = [
        ("Part 1 (00:00-30:00)", " ".join(words[:mid]), 0, 1800),
        ("Part 2 (30:00-60:00)", " ".join(words[mid:]), 1800, 3600),
    ]
    all_worlds: list[dict[str, Any]] = []
    meta: list[dict[str, Any]] = []

    for label, text_half, start_s, end_s in halves:
        prompt = (
            f"You are the Lead Visual Director designing {label} of a 60-minute documentary: \"{topic}\" (niche: {niche}).\n"
            "Target Audience: mostly male, 30-45 years old, USA & UK (calm, mature, crystal-clear visual storytelling).\n"
            f"LOCKED 60/30/10 COLOR SYSTEM: mood_60={color_sys['mood_60']}, subject_30={color_sys['subject_30']}, "
            f"hook_10={color_sys['hook_10']} ({color_sys['note']}). Never use crushed #000000 or banned clashes (red+orange, yellow+white, pink+orange).\n"
            f"Divide this half into ~25-30 continuous visual worlds (45-65 seconds each, spanning {start_s}s to {end_s}s).\n"
            "Every world must answer WHAT the viewer sees, WHY they are looking at it, and the concrete TAKEAWAY.\n"
            "Return strict JSON array of objects, each with: "
            "{\"world_id\", \"start_sec\", \"end_sec\", \"mode\" (\"photo_motion\"|\"physics_mg\"|\"threejs_3d\"), "
            "\"hero_visual\", \"what\", \"why\", \"takeaway\", \"hook_color_target\", \"camera_flow\", \"tags\"}.\n\n"
            f"SCRIPT SEGMENT:\n{text_half[:45000]}"
        )
        parsed = None
        used_model = ""
        for _ in range(2):  # Max 1 retry per half (keeps total blueprint calls <= 4)
            if not guard.can_call("blueprint"):
                break
            raw, used_model = router.generate_raw_text(
                prompt, role="visual_director", temperature=0.35, max_output_tokens=32768, timeout=120, retries=1
            )
            guard.record("blueprint")
            if raw:
                cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                try:
                    data = json.loads(cleaned)
                    if isinstance(data, list) and len(data) >= 5:
                        parsed = data
                        break
                except Exception:
                    continue
        if parsed:
            all_worlds.extend(parsed)
        meta.append({"half": label, "model": used_model, "worlds": len(parsed or [])})

    return all_worlds, {"color_system": color_sys, "halves": meta, "budget": guard.summary()}
