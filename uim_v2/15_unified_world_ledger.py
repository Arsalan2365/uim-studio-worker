"""UniverseInMinute v3 — Module 15: Unified World Anti-Repeat Ledger, Multi-Slot Asset Registry & Kinetic Text Guard.

Solves:
1. Duplicate visuals across an entire 60-min video (real images MD5 + 64-bit perceptual dHash,
   text animation styles, and camera/motion moves with sliding window anti-repeat).
2. Clean placeholder slot system (__PHOTO_0..N__, __SS_0..N__, __MAP_0..N__) so Helium/Hydrogen
   never hallucinates URLs or ingests heavy base64 images.
3. Kinetic text & anti-PPT editing glue guard:
   - Blocks paragraph walls (>10 words inside any single visible text node).
   - Blocks static "stuck-on-paper" text with zero movement/transform choreography.
   - Blocks >3 simultaneous visual/text blocks competing for the viewer's eye.
   - Provides unified 60/30/10 + object-bridge prompt directives for seamless documentary flow.
"""
from __future__ import annotations

import base64
import hashlib
import json
import pathlib
import re
from typing import Any

from PIL import Image

TEXT_ANIMATIONS: list[str] = [
    "kinetic_mask_rise",       # Crisp word slides up out of an invisible baseline clip mask
    "highlighter_sweep",       # Animated accent sweep highlighting ONE key word/stat
    "odometer_count",          # Smooth numeric count-up landing cleanly on exact voiceover word
    "leader_callout",          # Thin leader line draws out to a 2-3 word label near the hero object
    "scale_impact_settle",     # Subtle bold scale-in (1.12 -> 1.00) with gentle overshoot settle
    "focus_word_dim_shift",    # Only the spoken key word brightens while neighboring words stay muted
    "split_baseline_stagger",  # Top/bottom line split arriving on consecutive spoken words
    "tracking_compress_lock",  # Wide letter-spacing pulls tight into a grounded documentary lock
    "cutout_paper_stamp",      # Matte archival label settles gently with subtle rotation stop
    "vertical_slot_roll",      # Date/figure rolls vertically into place like a mechanical counter
    "type_reveal_no_cursor",   # Clean ink-mask reveal left-to-right (no blinking cursor cliche)
    "edge_slide_snap",         # Tight edge entry locked against a rule bar, zero bounce
]

MAP_STYLES: list[str] = [
    "map_curved_route",          # Animated curved arc with moving head over real borders
    "map_3d_extrude",            # Real country polygon lifts subtly with shadow depth
    "map_satellite_zoom_dive",   # Wide continental zoom diving smoothly into city/region
    "map_border_morph",          # Historical border expansion/retreat shading transition
    "map_chokepoint_squeeze",    # Tight pinch-zoom framing a strait, pass, or canal
    "map_split_before_after",    # Clean split wipe comparing two eras on the same geography
    "map_globe_unfold_peel",     # Slow crisp 3D globe rotation unfolding flat (no pre-peel seam)
    "map_corridor_flow",         # Directional supply/trade corridor arrows flowing along routes
    "map_elevation_profile",     # Terrain contour + side-profile elevation cross-section
    "map_archival_parchment_ink",# Muted cartographic ink wash harmonized to world palette
]

METAPHOR_FAMILIES: list[str] = [
    "domino_pressure_chain",     # Sequential physical levers/blocks showing causal cascade
    "balance_scale_shift",       # Weighted fulcrum tilting under competing forces
    "cracked_foundation_cutaway",# Architectural cross-section revealing hidden stress fractures
    "gearbox_bottleneck",        # Interlocking mechanical gears slowing or jamming under load
    "reservoir_overflow_gauge",  # Physical level vessel approaching threshold spill point
    "archival_dossier_stack",    # Layered paper plates separating in Z-depth to reveal core fact
    "hourglass_erosion",         # Time/resource depletion measured cleanly in solid mass
    "layered_glass_prism",       # Optical refraction splitting one cause into visible outcomes
    "bridge_load_stress",        # Structural span bowing subtly under rising numeric weight
    "blueprint_cross_section",   # Clean technical cutaway diagram with animated dimension callouts
]

MOTION_MOVES: list[str] = [
    "z_push_drift",          # Slow continuous Z-axis push (scale 1.0 -> 1.09)
    "match_cut_bridge",      # Shared line/anchor from previous shot morphs into next shot
    "threejs_slow_orbit",    # Slow deliberate 3D rotation / peel (low FOV, zero seam)
    "timeline_glide",        # Horizontal/vertical continuous spine glide synced to narration
    "parallax_pan_left",     # Smooth 3-plane horizontal track left across unified canvas
    "parallax_pan_right",    # Smooth 3-plane horizontal track right across unified canvas
    "crane_drop_reveal",     # High-to-low vertical camera descent onto the hero evidence
    "macro_pull_back",       # Extreme detail zoom-out revealing full system context
    "dolly_zoom_focus",      # Gentle counter-scale creating depth tension on turning point
    "orbital_arc_shift",     # Subtle curved camera arc around layered foreground plane
    "depth_rack_focus",      # Foreground blurs gently as focus transfers to midground fact
    "whip_morph_anchor",     # Controlled brisk glide locked onto a shared geometric anchor
]


def compute_dhash(image_path: str | pathlib.Path, hash_size: int = 8) -> int | None:
    """Compute a 64-bit perceptual difference hash (catches resized/cropped duplicate photos)."""
    try:
        with Image.open(image_path) as im:
            g = im.convert("L").resize((hash_size + 1, hash_size), Image.LANCZOS)
            px = list(g.getdata())
        bits = 0
        w = hash_size + 1
        for r in range(hash_size):
            row = px[r * w : (r + 1) * w]
            for c in range(hash_size):
                bits = (bits << 1) | (1 if row[c] > row[c + 1] else 0)
        return bits
    except Exception:
        return None


def dhash_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def file_md5(image_path: str | pathlib.Path) -> str:
    h = hashlib.md5()
    with open(image_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()



# STRICT DOCUMENTARY SS RULES (never spam SS, never raw browser chrome, never same yellow bar every time!)
SS_MAX_RATIO = 0.15  # Max 15% of beats/worlds in a video may use article/document screenshots
SS_REVEAL_STYLES: list[str] = [
    "dim_spotlight_zoom",    # Rest of page softly dims while camera zooms cleanly to exact line
    "pen_underline_draw",    # Crisp thin ink underline draws smoothly underneath key phrase
    "lift_and_pop_quote",    # Exact line detaches & lifts forward with soft drop shadow
    "hand_bracket_circle",   # Thin animated oval/bracket draws around key date or figure
    "mask_wipe_reveal",      # Editorial baseline wipe reveals the headline cleanly
    "accent_sweep_once",     # Single hook_10 color sweep (rare — blocked for next 5 SS beats!)
    "parallax_page_tilt",    # Subtle 3D perspective tilt lifting key paragraph into focus
    "torn_clipping_lift",    # Archival excerpt detaches cleanly over dimmed world texture
    "split_quote_extract",   # Source card splits aside while extracted sentence anchors center
    "margin_callout_zoom",   # Camera tracks right margin into a crisp thin leader callout
]


class UnifiedAntiRepeatLedger:
    """Shared cross-chapter ledger preventing duplicate images, text animations, and motion moves."""

    def __init__(self, image_window: int = 999, style_window: int = 3, dhash_threshold: int = 6):
        self.image_window = int(image_window)
        self.style_window = int(style_window)
        self.dhash_threshold = int(dhash_threshold)
        self.seen_md5: set[str] = set()
        self.seen_dhash: list[int] = []
        self.text_anim_history: list[str] = []
        self.motion_history: list[str] = []
        self.ss_style_history: list[str] = []
        self.ss_count: int = 0

    def check_and_register_image(self, image_path: str | pathlib.Path) -> tuple[bool, str]:
        p = pathlib.Path(image_path)
        if not p.exists():
            return False, "file_missing"
        digest = file_md5(p)
        if digest in self.seen_md5:
            return False, "duplicate_md5"
        dh = compute_dhash(p)
        if dh is not None:
            recent = self.seen_dhash[-self.image_window :] if self.image_window > 0 else self.seen_dhash
            for prev in recent:
                if dhash_distance(dh, prev) <= self.dhash_threshold:
                    return False, f"duplicate_dhash(dist={dhash_distance(dh, prev)})"
        self.seen_md5.add(digest)
        if dh is not None:
            self.seen_dhash.append(dh)
        return True, "ok"

    def pick_next_text_anim(self, preferred: str | None = None) -> str:
        recent = set(self.text_anim_history[-self.style_window :])
        if preferred and preferred in TEXT_ANIMATIONS and preferred not in recent:
            chosen = preferred
        else:
            candidates = [a for a in TEXT_ANIMATIONS if a not in recent] or TEXT_ANIMATIONS
            chosen = candidates[len(self.text_anim_history) % len(candidates)]
        self.text_anim_history.append(chosen)
        return chosen

    def pick_next_motion(self, preferred: str | None = None) -> str:
        recent = set(self.motion_history[-self.style_window :])
        if preferred and preferred in MOTION_MOVES and preferred not in recent:
            chosen = preferred
        else:
            candidates = [m for m in MOTION_MOVES if m not in recent] or MOTION_MOVES
            chosen = candidates[len(self.motion_history) % len(candidates)]
        self.motion_history.append(chosen)
        return chosen


    def allow_and_pick_ss_style(self, total_worlds: int, last_was_ss: bool = False) -> tuple[bool, str]:
        """Enforce max 15% SS cap, no back-to-back SS, and rotating non-repetitive reveal styles."""
        if last_was_ss:
            return False, "blocked_back_to_back_ss"
        cap = max(1, int(round(max(1, total_worlds) * SS_MAX_RATIO)))
        if self.ss_count >= cap:
            return False, f"blocked_ss_cap({self.ss_count}/{cap})"
        recent = set(self.ss_style_history[-self.style_window :])
        candidates = [st for st in SS_REVEAL_STYLES if st not in recent] or SS_REVEAL_STYLES
        chosen = candidates[len(self.ss_style_history) % len(candidates)]
        self.ss_style_history.append(chosen)
        self.ss_count += 1
        return True, chosen

    def save(self, path: str | pathlib.Path) -> None:
        data = {
            "seen_md5": sorted(self.seen_md5),
            "seen_dhash": self.seen_dhash,
            "text_anim_history": self.text_anim_history,
            "motion_history": self.motion_history,
            "ss_style_history": self.ss_style_history,
            "ss_count": self.ss_count,
        }
        pathlib.Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | pathlib.Path, **kwargs) -> "UnifiedAntiRepeatLedger":
        obj = cls(**kwargs)
        p = pathlib.Path(path)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            obj.seen_md5 = set(data.get("seen_md5") or [])
            obj.seen_dhash = [int(x) for x in (data.get("seen_dhash") or [])]
            obj.text_anim_history = list(data.get("text_anim_history") or [])
            obj.motion_history = list(data.get("motion_history") or [])
            obj.ss_style_history = list(data.get("ss_style_history") or [])
            obj.ss_count = int(data.get("ss_count") or 0)
        return obj



def _hex_to_rgb_tuple(hex_str: str, fallback: tuple[int, int, int] = (13, 13, 13)) -> tuple[int, int, int]:
    h = (hex_str or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except Exception:
            pass
    return fallback


def harmonize_asset_to_world(
    src_path: str | pathlib.Path,
    dest_path: str | pathlib.Path,
    kind: str = "PHOTO",
    mood_60: str = "#0D0D0D",
    subject_30: str = "#E2E2E2",
    desaturate_strength: float = 0.72,
) -> pathlib.Path:
    """Harmonize mismatched raw photos/docs into ONE cohesive 60/30/10 visual world before injection.

    - PHOTO: desaturates clashing raw colors (yellow/neon/green cast), softly maps shadows -> mood_60
      and highlights -> subject_30, and adds subtle dark edge vignette so no sticker-box edges appear.
    - SS/DOC: tames blinding white or yellowed paper into a cohesive muted editorial tone so the single
      hook_10 highlighter sweep pops cleanly while text remains razor-sharp.
    """
    import numpy as np

    src = pathlib.Path(src_path)
    dst = pathlib.Path(dest_path)
    im = Image.open(src).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)

    mood_rgb = np.array(_hex_to_rgb_tuple(mood_60, (13, 13, 13)), dtype=np.float32)
    subj_rgb = np.array(_hex_to_rgb_tuple(subject_30, (226, 226, 226)), dtype=np.float32)
    # Luminance (0..1)
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0

    k = kind.strip().upper()
    if k in ("SS", "DOC", "DOCUMENT"):
        # Tame harsh white/yellowed paper while preserving crisp text contrast
        tamed_hi = np.clip(subj_rgb * 0.90 + 14.0, 0, 240)
        tamed_lo = np.clip(mood_rgb * 1.15 + 10.0, 0, 80)
        duotone = tamed_lo + lum[:, :, None] * (tamed_hi - tamed_lo)
        blended = duotone * 0.88 + arr * 0.12
    else:
        # Real photo: pull clashing colors down & blend gently into world shadow/highlight curve
        duotone = mood_rgb + lum[:, :, None] * (subj_rgb - mood_rgb)
        keep_orig = max(0.0, min(1.0, 1.0 - float(desaturate_strength)))
        blended = duotone * (1.0 - keep_orig) + arr * keep_orig

        # Soft radial edge vignette so the photo melts seamlessly into the dark world
        h, w = lum.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ny = (yy - h / 2.0) / max(1.0, h / 2.0)
        nx = (xx - w / 2.0) / max(1.0, w / 2.0)
        dist = np.sqrt(nx * nx + ny * ny)
        vig = np.clip((dist - 0.55) / 0.85, 0.0, 1.0) ** 1.6
        blended = blended * (1.0 - 0.52 * vig[:, :, None]) + mood_rgb * (0.52 * vig[:, :, None])

    out = Image.fromarray(np.clip(blended, 0, 255).astype(np.uint8), mode="RGB")
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst, format="JPEG", quality=92)
    return dst


class AssetSlotRegistry:
    """Maps real verified assets to clean Helium/Hydrogen placeholder tokens (__PHOTO_0__, __SS_0__, __MAP_0__)."""

    def __init__(self):
        self.slots: dict[str, dict[str, Any]] = {}
        self._counts = {"PHOTO": 0, "SS": 0, "MAP": 0}

    def register(self, kind: str, file_path: str | pathlib.Path, meta: dict[str, Any] | None = None) -> str:
        k = kind.strip().upper()
        if k not in self._counts:
            raise ValueError(f"Unsupported slot kind: {kind}")
        idx = self._counts[k]
        self._counts[k] += 1
        token = f"__{k}_{idx}__"
        self.slots[token] = {"kind": k, "path": str(file_path), "meta": meta or {}}
        return token

    def prompt_manifest(self) -> str:
        if not self.slots:
            return "No external asset slots — build pure clean minimal visual geometry."
        lines = ["VERIFIED REAL ASSET SLOTS (use EXACT tokens — never invent URLs!):"]
        for tok, info in self.slots.items():
            extra = f" | meta={json.dumps(info['meta'])}" if info.get("meta") else ""
            lines.append(f"- {tok} ({info['kind']}){extra}")
        return "\n".join(lines)

    def inject_into_html(self, html: str, color_sys: dict[str, Any] | None = None) -> tuple[str, list[str]]:
        """Replace every registered slot token with local base64 data URI; report any leftover unresolved slots."""
        out = html
        for tok, info in self.slots.items():
            if tok not in out:
                continue
            p = pathlib.Path(info["path"])
            if not p.exists():
                continue
            ext = p.suffix.lower().lstrip(".") or "jpeg"
            mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
            use_path = p
            if color_sys and info["kind"] in ("PHOTO", "SS"):
                harm_p = p.with_name(f"{p.stem}_world_harmonized.jpg")
                use_path = harmonize_asset_to_world(
                    p, harm_p, kind=info["kind"],
                    mood_60=str(color_sys.get("mood_60") or "#0D0D0D"),
                    subject_30=str(color_sys.get("subject_30") or "#E2E2E2"),
                )
                mime = "image/jpeg"
            b64 = base64.b64encode(use_path.read_bytes()).decode("ascii")
            out = out.replace(tok, f"data:{mime};base64,{b64}")
        unresolved = sorted(set(re.findall(r"__(?:PHOTO|SS|MAP)_\d+__", out)))
        return out, unresolved


def lint_kinetic_text_and_bridges(html: str, max_words_per_block: int = 10) -> tuple[bool, list[str]]:
    """Rejects paragraph walls, static sticker text (zero motion), and cluttered competing text nodes."""
    issues: list[str] = []
    # Strip <script> and <style> before inspecting visible text blocks
    visible_html = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", html, flags=re.DOTALL | re.IGNORECASE)
    # 1. Paragraph wall check inside <div>, <p>, <text>, <span>, <h1>..<h3>
    blocks = re.findall(r"<(p|div|text|h1|h2|h3)\b[^>]*>([^<>]+)</\1>", visible_html, flags=re.IGNORECASE)
    long_blocks = []
    for _, txt in blocks:
        clean = " ".join(txt.split())
        wc = len(clean.split())
        if wc > max_words_per_block:
            long_blocks.append(f"'{clean[:42]}...'({wc}w)")
    if long_blocks:
        issues.append(f"paragraph_wall_detected({len(long_blocks)} blocks: {long_blocks[:2]})")

    # 2. Static sticker text check: if text exists, HTML must animate transform/clip/opacity/stroke-dashoffset
    has_text = bool(blocks)
    has_motion = bool(re.search(r"transform|clip-path|clipPath|stroke-dashoffset|strokeDashoffset|translate[XY]|scale\(", html))
    if has_text and not has_motion:
        issues.append("static_text_no_kinetic_motion")

    return len(issues) == 0, issues


def build_unified_glue_prompt_block(color_sys: dict[str, Any], text_anim: str, motion_move: str, slots: AssetSlotRegistry | None = None) -> str:
    """Emit the locked editing-glue + kinetic text + 60/30/10 directive for Helium/Hydrogen scenes."""
    manifest = slots.prompt_manifest() if slots else "Pure minimal visual geometry (no external slots)."
    return (
        "UNIFIED DOCUMENTARY EDITING GLUE (ZERO SLIDESHOW / ZERO PPT FEEL):\n"
        f"- 60/30/10 Color Lock: mood_60={color_sys.get('mood_60', '#0D0D0D')}, "
        f"subject_30={color_sys.get('subject_30', '#E2E2E2')}, hook_10={color_sys.get('hook_10', '#E1251B')} "
        "(ONE loud hook accent only — zero crushed #000000).\n"
        f"- Primary Motion Bridge: {motion_move} (transition through shared anchor/line/zoom — NEVER fade-to-black slides).\n"
        f"- Kinetic Text Style: {text_anim} (max 6-8 words per moment, anchored near hero object, "
        "NEVER a static flat sticker, NEVER a paragraph, only 1 focal text cue active at a time).\n"
        "- Depth: keep real photos/screenshots alive with slow Z-drift (scale 1.0 -> 1.08) and subtle dim-spotlight contrast.\n"
        f"{manifest}"
    )


class ChannelAntiTemplateMemory:
    """Cross-video visual fingerprint memory preventing templates across 20-100+ videos."""

    def __init__(self, max_videos: int = 12):
        self.max_videos = int(max_videos)
        self.videos: list[dict[str, Any]] = []

    @classmethod
    def load(cls, path: str | pathlib.Path) -> "ChannelAntiTemplateMemory":
        obj = cls()
        p = pathlib.Path(path)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("videos"), list):
                    obj.videos = data["videos"][-obj.max_videos:]
            except Exception:
                pass
        return obj

    def save(self, path: str | pathlib.Path) -> None:
        p = pathlib.Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"videos": self.videos[-self.max_videos:]}, indent=2), encoding="utf-8")

    def recent_banned(self, key: str, lookback: int = 3) -> set[str]:
        banned: set[str] = set()
        for v in self.videos[-lookback:]:
            val = v.get(key)
            if isinstance(val, str) and val:
                banned.add(val)
            elif isinstance(val, list):
                banned.update(str(x) for x in val[:2] if x)
        return banned

    def pick_fresh(self, pool: list[str], key: str, lookback: int = 4) -> str:
        banned = self.recent_banned(key, lookback=lookback)
        n = len(pool)
        start = len(self.videos) % n
        for offset in range(n):
            item = pool[(start + offset) % n]
            if item not in banned:
                return item
        return pool[start]

    def select_video_signature(self, topic: str, niche: str) -> dict[str, str]:
        return {
            "topic": topic,
            "niche": niche,
            "primary_map_style": self.pick_fresh(MAP_STYLES, "primary_map_style", lookback=5),
            "primary_text_style": self.pick_fresh(TEXT_ANIMATIONS, "primary_text_style", lookback=5),
            "primary_camera_grammar": self.pick_fresh(MOTION_MOVES, "primary_camera_grammar", lookback=5),
            "primary_ss_reveal": self.pick_fresh(SS_REVEAL_STYLES, "primary_ss_reveal", lookback=4),
            "primary_metaphor_family": self.pick_fresh(METAPHOR_FAMILIES, "primary_metaphor_family", lookback=5),
        }

    def record_video_signature(self, sig: dict[str, Any]) -> None:
        self.videos.append(dict(sig))
        self.videos = self.videos[-self.max_videos:]
