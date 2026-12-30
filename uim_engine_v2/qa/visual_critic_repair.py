"""Phase 4 Autonomous Visual Critic, Targeted Repair & Reinspection Engine.

Inspects actual rendered start/mid/end RGB frames of every shot (reusing
`qa/freeze_analyzer.py`), diagnoses concrete visual defects (blank/dark cards,
static freeze, low visual richness, low contrast), generates a repaired
`visual_brief`, re-renders ONLY the failing shot, re-inspects the repaired
frames, records the repair in `CreativeMemoryStore`, and saves before-and-after
visual proof contact strips.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..qa.freeze_analyzer import analyze_frame_arrays
from ..visual_intelligence.creative_memory import CreativeMemoryStore

_REPAIR_TREATMENT_ORDER = (
    "exploded_diagram",
    "timeline_progression",
    "cause_effect_flow",
    "comparative_split_graphic",
    "scale_comparison_graphic",
    "data_metric_chart",
)


def inspect_shot_frames(
    frames: list[Image.Image],
    *,
    intentional_static: bool = False,
) -> dict[str, Any]:
    """Inspect rendered RGB frames (start/mid/end) for real visual quality defects."""
    if not frames:
        return {"status": "FAIL", "defects": ["no_frames_rendered"], "metrics": {}}

    arrays = [np.asarray(im.convert("RGB"), dtype=np.uint8) for im in frames]
    freeze_stats = analyze_frame_arrays(arrays)

    lumas = [float(a.mean()) for a in arrays]
    stds = [float(a.std()) for a in arrays]
    # Sobel-like gradient energy proxy for visual richness
    edge_energies = []
    for a in arrays:
        gray = a.mean(axis=2)
        gx = np.abs(np.diff(gray, axis=1)).mean()
        gy = np.abs(np.diff(gray, axis=0)).mean()
        edge_energies.append(float(gx + gy))

    mean_luma = sum(lumas) / len(lumas)
    mean_std = sum(stds) / len(stds)
    mean_edge = sum(edge_energies) / len(edge_energies)
    pair_deltas = [
        float(np.abs(arrays[i].astype(np.int16) - arrays[i - 1].astype(np.int16)).mean())
        for i in range(1, len(arrays))
    ]
    mean_delta = float(freeze_stats.get("mean_frame_delta") or freeze_stats.get("mean_delta") or (sum(pair_deltas) / max(1, len(pair_deltas))))

    defects: list[str] = []
    if mean_luma < 14.0:
        defects.append("dark_or_blank_frame")
    if mean_std < 12.0:
        defects.append("flat_low_contrast_card")
    if mean_edge < 1.8:
        defects.append("low_visual_richness")
    if not intentional_static and len(arrays) >= 2 and mean_delta < 0.25:
        defects.append("static_freeze_detected")

    return {
        "status": "PASS" if not defects else "FAIL",
        "defects": defects,
        "metrics": {
            "mean_luma": round(mean_luma, 2),
            "mean_std": round(mean_std, 2),
            "mean_edge_energy": round(mean_edge, 2),
            "mean_frame_delta": round(mean_delta, 3),
        },
    }


def build_repaired_visual_brief(shot: dict[str, Any], defects: list[str]) -> dict[str, Any]:
    """Produce a genuinely upgraded visual brief targeting the diagnosed defects."""
    brief = dict(shot.get("visual_brief") or {})
    old_tr = str(brief.get("visual_treatment") or "")
    new_tr = next((c for c in _REPAIR_TREATMENT_ORDER if c != old_tr), "exploded_diagram")
    brief["visual_treatment"] = new_tr
    brief["require_verified_asset"] = False
    # Boost backdrop luminance/contrast slightly if dark_or_blank_frame was flagged
    pal = dict(brief.get("palette") or {})
    if "dark_or_blank_frame" in defects or "flat_low_contrast_card" in defects:
        pal["bg"] = [22, 28, 40]
        pal["accent"] = [242, 188, 82]
        pal["secondary"] = [104, 198, 238]
        pal["ink"] = [248, 245, 238]
        brief["palette"] = pal
    brief["repair_history"] = list(brief.get("repair_history") or []) + [
        {"defects": list(defects), "from_treatment": old_tr, "to_treatment": new_tr}
    ]
    return brief


class VisualCriticRepairEngine:
    """Runs real frame inspection, targeted single-shot repair, reinspection, and proof capture."""

    def __init__(self, memory: CreativeMemoryStore | None = None) -> None:
        self.memory = memory

    def inspect_and_repair_shot(
        self,
        *,
        episode_id: str,
        shot: dict[str, Any],
        render_sample_fn: Callable[[dict[str, Any]], list[Image.Image]],
        proof_out_path: Path | None = None,
    ) -> dict[str, Any]:
        before_frames = render_sample_fn(shot)
        before_eval = inspect_shot_frames(
            before_frames,
            intentional_static=bool(shot.get("intentional_static")),
        )
        if before_eval["status"] == "PASS":
            return {
                "shot_id": shot.get("shot_id"),
                "repaired": False,
                "before": before_eval,
                "after": before_eval,
                "proof_path": None,
            }

        old_tr = str((shot.get("visual_brief") or {}).get("visual_treatment") or shot.get("treatment") or "")
        repaired_shot = dict(shot)
        repaired_brief = build_repaired_visual_brief(shot, before_eval["defects"])
        repaired_shot["visual_brief"] = repaired_brief
        repaired_shot["treatment"] = repaired_brief["visual_treatment"]

        after_frames = render_sample_fn(repaired_shot)
        after_eval = inspect_shot_frames(
            after_frames,
            intentional_static=bool(repaired_shot.get("intentional_static")),
        )

        # Mutate caller's shot in-place only if repair genuinely improved it
        resolved = after_eval["status"] == "PASS"
        if resolved:
            shot["visual_brief"] = repaired_brief
            shot["treatment"] = repaired_brief["visual_treatment"]

        saved_proof: str | None = None
        if proof_out_path is not None and before_frames and after_frames:
            proof_out_path = Path(proof_out_path)
            proof_out_path.parent.mkdir(parents=True, exist_ok=True)
            tw, th = 640, 360
            strip = Image.new("RGB", (tw * 2 + 24, th + 64), (14, 16, 22))
            strip.paste(before_frames[len(before_frames) // 2].resize((tw, th), Image.Resampling.LANCZOS), (8, 52))
            strip.paste(after_frames[len(after_frames) // 2].resize((tw, th), Image.Resampling.LANCZOS), (tw + 16, 52))
            d = ImageDraw.Draw(strip)
            f = ImageFont.load_default()
            d.text((12, 12), f"BEFORE ({shot.get('shot_id')}): FAIL {before_eval['defects']} | {before_eval['metrics']}", fill=(255, 120, 120), font=f)
            d.text((tw + 20, 12), f"AFTER REPAIR ({repaired_brief['visual_treatment']}): {after_eval['status']} | {after_eval['metrics']}", fill=(120, 245, 160), font=f)
            strip.save(proof_out_path)
            saved_proof = str(proof_out_path)

        if self.memory is not None:
            self.memory.record_qa_repair(
                episode_id=episode_id,
                shot_id=str(shot.get("shot_id") or ""),
                defects=before_eval["defects"],
                old_treatment=old_tr,
                new_treatment=repaired_brief["visual_treatment"],
                resolved=resolved,
            )

        return {
            "shot_id": shot.get("shot_id"),
            "repaired": True,
            "resolved": resolved,
            "old_treatment": old_tr,
            "new_treatment": repaired_brief["visual_treatment"],
            "before": before_eval,
            "after": after_eval,
            "proof_path": saved_proof,
        }
