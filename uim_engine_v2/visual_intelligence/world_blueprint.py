"""Phase 3.6 Migrated V3 Visual Intelligence, 60/30/10 Color Kit & Unified World Ledger.

Unifies the strongest legacy V3 concepts:
- `14_color_kit_and_blueprint.py`: 60/30/10 color systems, banned clash validation,
  thumbnail/scene grayscale contrast QA, and VisualBudgetGuard (40 RPD Helium+Hydrogen).
- `15_unified_world_ledger.py`: MD5 + 64-bit perceptual dHash duplicate detection,
  sliding-window anti-repeat across chapters, kinetic text anti-PPT guard.
- `16_orchestrator_60min.py`: Two-stage hierarchical blueprint planning.

Connects DIRECTLY to existing Unified V2 systems (zero duplicate renderers):
- `context/intelligence.py`: `analyze_narration_context`, `select_renderer`
- `context/anti_template.py`: `AntiTemplateDirector`
- `visual_memory/motif_ledger.py`: `VisualMemoryLedger`
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
import re
from typing import Any

import numpy as np
from PIL import Image

from ..context.anti_template import AntiTemplateDirector
from ..context.intelligence import analyze_narration_context, select_renderer
from ..visual_memory.motif_ledger import VisualMemoryLedger

HEX_PALETTE: dict[str, str] = {
    "yellow": "#FFD400",
    "blue": "#1E6FFF",
    "green": "#00B140",
    "red": "#E1251B",
    "orange": "#FF7A00",
    "pink": "#FF4FA3",
    "gray": "#8A8F98",
    "purple": "#7B2FF7",
    "white": "#E2E2E2",  # Off-white avoids clipping in light mode
    "black": "#0D0D0D",  # Soft black preserves shadow detail on mobile
}

BANNED_CLASH_PAIRS: frozenset[frozenset[str]] = frozenset({
    frozenset({"yellow", "white"}),
    frozenset({"purple", "blue"}),
    frozenset({"orange", "red"}),
    frozenset({"pink", "red"}),
    frozenset({"green", "red"}),
})

NICHE_COLOR_SYSTEMS: dict[str, dict[str, Any]] = {
    "history": {
        "mood_60": "#0D0D0D",
        "subject_30": "#E2E2E2",
        "hook_10": "#E1251B",
        "note": "Soft black stage, crisp archival off-white, one red accent for conflict/loss.",
    },
    "ancient": {
        "mood_60": "#0D0D0D",
        "subject_30": "#E2E2E2",
        "hook_10": "#FFD400",
        "note": "Soft black stage, textured stone/off-white hero, warm gold-yellow hook.",
    },
    "mystery": {
        "mood_60": "#0D0D0D",
        "subject_30": "#8A8F98",
        "hook_10": "#E1251B",
        "note": "Muted slate/gray context in soft black, single red focal point.",
    },
    "universe": {
        "mood_60": "#0D0D0D",
        "subject_30": "#7B2FF7",
        "hook_10": "#FFD400",
        "note": "Deep space stage, purple glow only (never flat fill), warm yellow hook.",
    },
    "ocean": {
        "mood_60": "#0D0D0D",
        "subject_30": "#1E6FFF",
        "hook_10": "#00B140",
        "note": "Abyssal dark ground, cool marine blue, single bioluminescent accent.",
    },
    "science": {
        "mood_60": "#0D0D0D",
        "subject_30": "#1E6FFF",
        "hook_10": "#FFD400",
        "note": "Clean technical dark stage, crisp blue vector geometry, gold telemetry hook.",
    },
}

TEXT_ANIMATIONS: tuple[str, ...] = (
    "kinetic_mask_rise",
    "highlighter_sweep",
    "odometer_count",
    "leader_callout",
    "scale_impact_settle",
    "focus_word_dim_shift",
    "split_baseline_stagger",
    "tracking_compress_lock",
    "cutout_paper_stamp",
    "vertical_slot_roll",
    "type_reveal_no_cursor",
    "edge_slide_snap",
)

MAP_STYLES: tuple[str, ...] = (
    "map_curved_route",
    "map_3d_extrude",
    "map_satellite_zoom_dive",
    "map_border_morph",
    "map_chokepoint_squeeze",
    "map_split_before_after",
    "map_globe_unfold_peel",
    "map_corridor_flow",
    "map_elevation_profile",
    "map_archival_parchment_ink",
)

METAPHOR_FAMILIES: tuple[str, ...] = (
    "domino_pressure_chain",
    "balance_scale_shift",
    "cracked_foundation_cutaway",
    "gearbox_bottleneck",
    "reservoir_overflow_gauge",
    "archival_dossier_stack",
    "hourglass_erosion",
    "orbital_gravity_well",
)

CAMERA_MOVES: tuple[str, ...] = (
    "slow_dolly_push",
    "orbital_drift_left",
    "lateral_parallax_track",
    "top_down_relief_descent",
    "crane_pullback_reveal",
    "micro_zoom_hold",
    "rack_focus_shift",
    "pan_across_corridor",
)


def validate_palette_pair(
    color_a: str,
    color_b: str,
    *,
    allow_profit_loss: bool = False,
) -> tuple[bool, str]:
    pair = frozenset({color_a.strip().lower(), color_b.strip().lower()})
    if pair == frozenset({"green", "red"}) and allow_profit_loss:
        return True, "allowed_profit_loss_exception"
    if pair in BANNED_CLASH_PAIRS:
        return False, f"banned_clash_pair:{sorted(pair)}"
    return True, "ok"


def get_niche_color_system(niche: str) -> dict[str, Any]:
    key = (niche or "history").strip().lower()
    if key in NICHE_COLOR_SYSTEMS:
        return dict(NICHE_COLOR_SYSTEMS[key])
    for name, spec in NICHE_COLOR_SYSTEMS.items():
        if name in key:
            return dict(spec)
    return dict(NICHE_COLOR_SYSTEMS["history"])


def check_color_contrast_qa(image_path: str | Path) -> dict[str, Any]:
    """5-second grayscale contrast & shadow-detail QA check for scene/thumbnail stills."""
    p = Path(image_path)
    img = Image.open(p).convert("L")
    arr = np.asarray(img, dtype=np.float32)
    mean_luma = float(arr.mean())
    std_contrast = float(arr.std())
    crushed_black_pct = float((arr <= 4.0).mean() * 100.0)
    blown_white_pct = float((arr >= 250.0).mean() * 100.0)
    p95_p05 = float(np.percentile(arr, 95) - np.percentile(arr, 5))
    passed = std_contrast >= 22.0 and p95_p05 >= 80.0 and crushed_black_pct <= 75.0
    return {
        "file": p.name,
        "mean_luma": round(mean_luma, 2),
        "std_contrast": round(std_contrast, 2),
        "dynamic_range_p95_p05": round(p95_p05, 2),
        "crushed_black_pct": round(crushed_black_pct, 2),
        "blown_white_pct": round(blown_white_pct, 2),
        "pass": bool(passed),
    }


def file_md5(image_path: str | Path) -> str:
    h = hashlib.md5()
    with open(image_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_dhash(image_path: str | Path, hash_size: int = 8) -> int:
    img = Image.open(image_path).convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    arr = np.asarray(img, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = 0
    for b in diff.flatten():
        bits = (bits << 1) | int(bool(b))
    return bits


def dhash_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


class VisualBudgetGuard:
    """Protects the 40 RPD Helium+Hydrogen visual planning pool (max 4 blueprint calls)."""

    def __init__(self, *, max_blueprint_calls: int = 4, total_visual_rpd: int = 40) -> None:
        self.max_blueprint_calls = max_blueprint_calls
        self.total_visual_rpd = total_visual_rpd
        self.blueprint_calls_used = 0

    def reserve_blueprint_call(self) -> tuple[bool, int]:
        if self.blueprint_calls_used >= self.max_blueprint_calls:
            return False, self.total_visual_rpd - self.blueprint_calls_used
        self.blueprint_calls_used += 1
        return True, self.total_visual_rpd - self.blueprint_calls_used

    def remaining_for_scene_qa(self) -> int:
        return max(0, self.total_visual_rpd - self.blueprint_calls_used)


class UnifiedWorldLedger:
    """Cross-chapter anti-repeat ledger (MD5 + perceptual dHash + sliding-window styles)."""

    def __init__(self, *, window_size: int = 3, max_dhash_distance: int = 8, ledger_path: Path | None = None) -> None:
        self.window_size = window_size
        self.max_dhash_distance = max_dhash_distance
        self.ledger_path = Path(ledger_path) if ledger_path else None
        self.seen_md5: set[str] = set()
        self.seen_dhash: list[tuple[str, int]] = []
        self.recent_text_anims: list[str] = []
        self.recent_camera_moves: list[str] = []
        self.recent_map_styles: list[str] = []
        self.recent_metaphors: list[str] = []
        self.chapter_records: list[dict[str, Any]] = []

    def register_image(self, image_path: str | Path, *, scene_id: str) -> tuple[bool, str]:
        p = Path(image_path)
        md5 = file_md5(p)
        if md5 in self.seen_md5:
            return False, f"duplicate_md5:{md5[:10]}"
        dh = compute_dhash(p)
        for prev_scene, prev_dh in self.seen_dhash:
            dist = dhash_distance(dh, prev_dh)
            if dist <= self.max_dhash_distance:
                return False, f"duplicate_dhash:{prev_scene}:dist={dist}"
        self.seen_md5.add(md5)
        self.seen_dhash.append((scene_id, dh))
        return True, "unique"

    def _pick_non_repeating(self, pool: tuple[str, ...], recent: list[str], index: int) -> str:
        window = set(recent[-self.window_size:])
        for offset in range(len(pool)):
            cand = pool[(index + offset) % len(pool)]
            if cand not in window:
                recent.append(cand)
                return cand
        cand = pool[index % len(pool)]
        recent.append(cand)
        return cand

    def allocate_style_bundle(self, scene_id: str, index: int, *, is_map_scene: bool = False) -> dict[str, str]:
        bundle = {
            "scene_id": scene_id,
            "text_animation": self._pick_non_repeating(TEXT_ANIMATIONS, self.recent_text_anims, index),
            "camera_move": self._pick_non_repeating(CAMERA_MOVES, self.recent_camera_moves, index),
            "metaphor_family": self._pick_non_repeating(METAPHOR_FAMILIES, self.recent_metaphors, index),
            "map_style": self._pick_non_repeating(MAP_STYLES, self.recent_map_styles, index) if is_map_scene else "",
        }
        self.chapter_records.append(bundle)
        return bundle

    def save(self, path: Path | None = None) -> Path:
        target = Path(path) if path else self.ledger_path
        if target is None:
            raise ValueError("No ledger_path provided")
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": "3.6",
            "seen_md5_count": len(self.seen_md5),
            "seen_dhash_count": len(self.seen_dhash),
            "recent_text_anims": self.recent_text_anims,
            "recent_camera_moves": self.recent_camera_moves,
            "recent_map_styles": self.recent_map_styles,
            "recent_metaphors": self.recent_metaphors,
            "chapter_records": self.chapter_records,
        }
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return target


def lint_kinetic_text_and_bridges(html_or_text: str, *, max_words_per_block: int = 10) -> tuple[bool, list[str]]:
    """Blocks PPT-style paragraph walls inside on-screen visual text blocks."""
    issues: list[str] = []
    # Strip HTML tags conservatively for word-count inspection
    blocks = re.findall(r"<(?:p|div|span|h[1-6])[^>]*>(.*?)</(?:p|div|span|h[1-6])>", html_or_text, flags=re.S | re.I)
    if not blocks:
        blocks = [b.strip() for b in html_or_text.splitlines() if b.strip()]
    visible_count = 0
    for blk in blocks:
        plain = re.sub(r"<[^>]+>", " ", blk)
        words = [w for w in re.split(r"\s+", plain.strip()) if w]
        if not words:
            continue
        visible_count += 1
        if len(words) > max_words_per_block:
            issues.append(f"word_wall:{len(words)}_words_exceeds_{max_words_per_block}")
    if visible_count > 6:
        issues.append(f"too_many_simultaneous_blocks:{visible_count}")
    return len(issues) == 0, issues


@dataclass
class SceneVisualSpec:
    scene_id: str
    chapter_index: int
    stage: str
    narration_excerpt: str
    renderer_selected: str
    renderer_fallback: str | None
    renderer_reason: str
    color_system: dict[str, Any]
    style_bundle: dict[str, str]
    historical_constraints: list[str]
    confidence: float
    provenance: str


@dataclass
class VisualBlueprint:
    episode_id: str
    niche: str
    stage_count: int
    color_system: dict[str, Any]
    scenes: list[SceneVisualSpec] = field(default_factory=list)
    budget_remaining_after_blueprint: int = 0
    anti_template_passed: bool = True
    diversity_notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "episode_id": self.episode_id,
            "niche": self.niche,
            "stage_count": self.stage_count,
            "color_system": self.color_system,
            "budget_remaining_after_blueprint": self.budget_remaining_after_blueprint,
            "anti_template_passed": self.anti_template_passed,
            "diversity_notes": self.diversity_notes,
            "scenes": [asdict(s) for s in self.scenes],
        }


def build_hierarchical_blueprint(
    *,
    episode_id: str,
    niche: str,
    chapters: list[dict[str, Any]],
    world_ledger: UnifiedWorldLedger | None = None,
    budget_guard: VisualBudgetGuard | None = None,
    memory_ledger: VisualMemoryLedger | None = None,
    provenance_label: str = "phase36_deterministic_v2_context_bridge",
) -> VisualBlueprint:
    """Two-stage hierarchical visual blueprint linked to V2 context intelligence & renderers."""
    ledger = world_ledger or UnifiedWorldLedger()
    guard = budget_guard or VisualBudgetGuard()
    color_sys = get_niche_color_system(niche)
    anti_template = AntiTemplateDirector()

    # Two-stage split: Stage 1 (opening half), Stage 2 (closing half)
    mid = max(1, (len(chapters) + 1) // 2)
    stages = [("stage_1_setup", chapters[:mid]), ("stage_2_resolution", chapters[mid:])]

    scenes: list[SceneVisualSpec] = []
    diversity_notes: list[str] = []
    global_idx = 0

    for stage_name, stage_chapters in stages:
        if not stage_chapters:
            continue
        ok_budget, _ = guard.reserve_blueprint_call()
        if not ok_budget:
            diversity_notes.append(f"budget_guard_clamped:{stage_name}")
        for ch in stage_chapters:
            scene_id = str(ch.get("scene_id") or f"ch_{global_idx + 1:02d}")
            narration = str(ch.get("narration") or ch.get("text") or "").strip()
            ctx = analyze_narration_context(scene_id, narration)
            primary_r, fallback_r, reason = select_renderer(ctx)
            is_map = "geo" in str(primary_r.value).lower() or "map" in str(primary_r.value).lower()
            style_bundle = ledger.allocate_style_bundle(scene_id, global_idx, is_map_scene=is_map)

            constraints: list[str] = []
            if ctx.temporal_scope.label:
                constraints.append(f"era:{ctx.temporal_scope.label}")
            if ctx.location_name:
                constraints.append(f"location:{ctx.location_name}")
            if ctx.temporal_scope.disallowed_anachronisms:
                constraints.extend([f"forbid:{a}" for a in list(ctx.temporal_scope.disallowed_anachronisms)[:4]])

            # Cross-check with V2 AntiTemplateDirector without modifying frozen internals
            comp = anti_template.choose_composition(scene_id, primary_r, ctx, scene_index=global_idx)
            style_bundle["composition_variant"] = comp.composition_variant
            style_bundle["camera_class"] = comp.camera_class
            style_bundle["palette_mood"] = comp.palette_mood

            scenes.append(
                SceneVisualSpec(
                    scene_id=scene_id,
                    chapter_index=global_idx,
                    stage=stage_name,
                    narration_excerpt=" ".join(narration.split()[:18]),
                    renderer_selected=primary_r.value,
                    renderer_fallback=fallback_r.value if fallback_r else None,
                    renderer_reason=reason,
                    color_system=color_sys,
                    style_bundle=style_bundle,
                    historical_constraints=constraints,
                    confidence=0.92 if ctx.location_name or ctx.subject_entities else 0.78,
                    provenance=provenance_label,
                )
            )
            global_idx += 1

    audit = anti_template.audit()
    if memory_ledger is not None:
        diversity_notes.append(f"v2_memory_ledger_connected:records={len(getattr(memory_ledger, 'records', []))}")

    return VisualBlueprint(
        episode_id=episode_id,
        niche=niche,
        stage_count=sum(1 for _, sc in stages if sc),
        color_system=color_sys,
        scenes=scenes,
        budget_remaining_after_blueprint=guard.remaining_for_scene_qa(),
        anti_template_passed=bool(audit.passed),
        diversity_notes=diversity_notes,
    )


def parse_hex_rgb(hex_color: str | None, fallback: tuple[int, int, int] = (13, 13, 13)) -> tuple[int, int, int]:
    """Safely convert a `#RRGGBB` color-kit hex string into an RGB tuple."""
    if not hex_color or not isinstance(hex_color, str):
        return fallback
    h = hex_color.strip().lstrip("#")
    if len(h) != 6:
        return fallback
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return fallback


def compute_camera_transform(camera_move: str, frac: float) -> tuple[float, float, float]:
    """Map blueprint `camera_move` name to real `(zoom, fx, fy)` crop parameters."""
    f = max(0.0, min(1.0, float(frac)))
    ease = f * f * (3.0 - 2.0 * f)
    mv = (camera_move or "slow_dolly_push").strip().lower()
    if mv == "crane_pullback_reveal":
        return (1.18 - 0.14 * ease, 0.50, 0.50 + 0.03 * ease)
    if mv == "orbital_drift_left":
        return (1.08 + 0.05 * ease, 0.56 - 0.12 * ease, 0.48)
    if mv == "lateral_parallax_track":
        return (1.10, 0.42 + 0.16 * ease, 0.50)
    if mv == "top_down_relief_descent":
        return (1.03 + 0.16 * ease, 0.50, 0.44 + 0.08 * ease)
    if mv == "pan_across_corridor":
        return (1.12, 0.38 + 0.24 * ease, 0.52 - 0.04 * ease)
    if mv == "rack_focus_shift":
        return (1.06 + 0.09 * ease, 0.46 + 0.08 * ease, 0.48 + 0.04 * ease)
    if mv == "micro_zoom_hold":
        return (1.02 + 0.04 * ease, 0.50, 0.50)
    # Default: slow_dolly_push
    return (1.02 + 0.14 * ease, 0.48 + 0.04 * ease, 0.47)


def compute_kinetic_text_state(
    text_animation: str,
    local_time_sec: float,
    duration_sec: float = 1.0,
) -> tuple[float, int, int, float]:
    """Map blueprint `text_animation` to `(alpha_0_1, x_off_px, y_off_px, bar_progress)`."""
    t = max(0.0, float(local_time_sec))
    anim_in = max(0.0, min(1.0, t / 0.85))
    ease_out = 1.0 - (1.0 - anim_in) ** 3
    name = (text_animation or "kinetic_mask_rise").strip().lower()
    if name == "edge_slide_snap":
        return (ease_out, int(-64 * (1.0 - ease_out)), 0, ease_out)
    if name == "highlighter_sweep":
        return (min(1.0, t / 0.45), 0, 0, ease_out)
    if name == "scale_impact_settle":
        return (ease_out, 0, int(-16 * (1.0 - ease_out)), ease_out)
    if name == "split_baseline_stagger":
        return (ease_out, int(28 * (1.0 - ease_out)), int(18 * (1.0 - ease_out)), ease_out)
    if name == "tracking_compress_lock":
        return (ease_out, int(36 * (1.0 - ease_out)), 0, ease_out)
    if name == "cutout_paper_stamp":
        return (min(1.0, t / 0.35), 0, int(-24 * (1.0 - ease_out)), min(1.0, t / 0.55))
    # Default: kinetic_mask_rise
    return (ease_out, 0, int(36 * (1.0 - ease_out)), ease_out)


def _load_cinematic_font(size: int, *, serif: bool = False, bold: bool = True):
    from PIL import ImageFont
    candidates = (
        ["/usr/share/fonts/truetype/liberation2/LiberationSerif-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"]
        if serif
        else ["/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _apply_cinematic_atmosphere(img_rgb: Image.Image, mood_rgb: tuple[int, int, int], *, grain_strength: float = 4.5, vignette_strength: float = 0.52) -> Image.Image:
    """Apply subtle filmic S-curve contrast, radial depth vignette, and fine monochrome grain."""
    arr = np.asarray(img_rgb, dtype=np.float32) / 255.0
    # Gentle S-curve contrast keeping shadow detail above pure black
    arr = np.clip((arr - 0.5) * 1.12 + 0.5, 0.0, 1.0)
    # Subtle dark-cinema mood push in shadows only
    mood_arr = np.array(mood_rgb, dtype=np.float32) / 255.0
    shadow_mask = np.clip(1.0 - arr.mean(axis=2, keepdims=True), 0.0, 1.0) ** 1.6
    arr = arr * (1.0 - 0.22 * shadow_mask) + mood_arr * (0.22 * shadow_mask)

    # Radial vignette for lens depth
    h, w, _ = arr.shape
    yy, xx = np.ogrid[:h, :w]
    cy, cx = h * 0.48, w * 0.50
    dist = np.sqrt(((xx - cx) / (w * 0.58)) ** 2 + ((yy - cy) / (h * 0.62)) ** 2)
    vig = 1.0 - vignette_strength * np.clip(dist - 0.25, 0.0, 1.0) ** 1.5
    arr = arr * vig[:, :, None]

    # Deterministic fine monochrome film grain (no flat digital gradient banding)
    rng = np.random.default_rng(1453)
    grain = rng.normal(0.0, grain_strength / 255.0, size=(h, w, 1)).astype(np.float32)
    arr = np.clip(arr + grain, 0.0, 1.0)
    return Image.fromarray((arr * 255.0).astype(np.uint8), mode="RGB")


def render_blueprint_styled_frame(
    plate: Image.Image,
    *,
    scene_spec: dict[str, Any] | None,
    frac: float,
    local_time_sec: float,
    label_text: str,
    size: tuple[int, int] = (640, 360),
    kicker_text: str = "DOCUMENTARY RECONSTRUCTION",
) -> Image.Image:
    """Render a cinema-graded documentary frame driven directly by blueprint fields.

    Uses radial vignette, shadow-scoped mood grading, fine monochrome grain,
    serif/sans typography hierarchy, feathered dark-glass lower-third backing,
    and controlled hairline accent rules (zero boxy neon rectangles).
    """
    from PIL import ImageDraw

    w, h = size
    spec = scene_spec or {}
    color_sys = spec.get("color_system") or {}
    bundle = spec.get("style_bundle") or {}
    mood_rgb = parse_hex_rgb(color_sys.get("mood_60"), (10, 13, 18))
    subj_rgb = parse_hex_rgb(color_sys.get("subject_30"), (236, 232, 224))
    hook_rgb = parse_hex_rgb(color_sys.get("hook_10"), (56, 189, 248))  # Controlled cyan accent

    zoom, fx, fy = compute_camera_transform(str(bundle.get("camera_move", "slow_dolly_push")), frac)
    pw, ph = plate.size
    cw = max(1, int(pw / zoom))
    ch = max(1, int(ph / zoom))
    x0 = max(0, min(pw - cw, int(pw * fx - cw / 2)))
    y0 = max(0, min(ph - ch, int(ph * fy - ch / 2)))
    cropped = plate.convert("RGB").crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.Resampling.LANCZOS)
    graded = _apply_cinematic_atmosphere(cropped, mood_rgb).convert("RGBA")

    # Feathered lower-third gradient scrim for crisp readability (no hard rectangle box)
    scrim = np.zeros((h, w, 4), dtype=np.uint8)
    y_start = int(h * 0.56)
    ramp = np.linspace(0.0, 1.0, h - y_start) ** 1.4
    scrim[y_start:, :, 0] = mood_rgb[0]
    scrim[y_start:, :, 1] = mood_rgb[1]
    scrim[y_start:, :, 2] = mood_rgb[2]
    scrim[y_start:, :, 3] = (ramp * 205.0).astype(np.uint8)[:, None]
    graded = Image.alpha_composite(graded, Image.fromarray(scrim, mode="RGBA"))

    alpha_f, ox, oy, bar_p = compute_kinetic_text_state(
        str(bundle.get("text_animation", "kinetic_mask_rise")),
        local_time_sec,
    )
    a = int(250 * alpha_f)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    f_kicker = _load_cinematic_font(max(10, int(h * 0.032)), serif=False, bold=True)
    f_title = _load_cinematic_font(max(18, int(h * 0.072)), serif=True, bold=True)
    margin_x = int(w * 0.055)
    base_y = int(h * 0.72)
    bar_w = max(12, int(w * 0.14 * bar_p))

    od.rectangle((margin_x + ox, base_y - 10 + oy, margin_x + ox + bar_w, base_y - 7 + oy), fill=(*hook_rgb, a))
    od.text((margin_x + ox, base_y + 2 + oy), kicker_text.upper(), fill=(*hook_rgb, int(a * 0.92)), font=f_kicker)
    od.text((margin_x + ox, base_y + int(h * 0.052) + oy), label_text[:34], fill=(*subj_rgb, a), font=f_title)
    # Subtle 2px bottom progress hairline
    od.rectangle((0, h - 3, int(w * max(0.02, min(1.0, frac))), h), fill=(*hook_rgb, 210))
    return Image.alpha_composite(graded, ov).convert("RGB")
