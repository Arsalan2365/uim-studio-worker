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
import re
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

    h_fr, w_fr = arrays[0].shape[:2]
    body_slice = arrays[len(arrays) // 2][int(h_fr * 0.18):int(h_fr * 0.82), int(w_fr * 0.06):int(w_fr * 0.94)]
    body_gray = body_slice.mean(axis=2)
    empty_dark_ratio = float((body_gray < 28.0).mean()) if body_gray.size else 0.0
    if empty_dark_ratio > 0.88 and mean_edge < 3.2:
        defects.append("excessive_empty_space")

    return {
        "status": "PASS" if not defects else "FAIL",
        "defects": defects,
        "metrics": {
            "mean_luma": round(mean_luma, 2),
            "mean_std": round(mean_std, 2),
            "mean_edge_energy": round(mean_edge, 2),
            "mean_frame_delta": round(mean_delta, 3),
            "empty_dark_ratio": round(empty_dark_ratio, 3),
        },
    }


_UNSUPPORTED_LABEL_RE = re.compile(
    r"(?:\b\d{1,3}°\d{1,2}[′']|\band\s+its\s+role\b|\b(?:PHASE|SCALE)\s+[234]\b|[\u0370-\u03FF\u0400-\u04FF\u0590-\u05FF\u0600-\u06FF\u4E00-\u9FFF])",
    flags=re.I,
)
_DANGLING_TAIL_WORDS = frozenset({"a", "an", "the", "of", "in", "on", "at", "to", "for", "by", "with", "from", "and", "or", "but", "which", "who", "while", "its"})


def inspect_shot_editorial_and_continuity(
    shot: dict[str, Any],
    *,
    prev_shots: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Audit editorial text, framing repetition, transition repetition, and informational value."""
    defects: list[str] = []
    vb = shot.get("visual_brief") or {}
    headline = str(vb.get("headline_text") or "").strip()
    nodes = [str(n or "").strip() for n in (vb.get("callout_nodes") or []) if str(n or "").strip()]
    tr_name = str(vb.get("visual_treatment") or shot.get("treatment") or "")
    fvar = int(vb.get("camera_framing_variant") or 0)
    subj = str(vb.get("primary_subject") or "").strip().lower()
    trans_type = str((shot.get("transition") or {}).get("type") or "")

    # 1. Decorative-only check
    if not headline or not nodes:
        defects.append("decorative_only")

    # 2. Unsupported or placeholder labels
    blob = " | ".join([headline, str(vb.get("sub_label") or ""), *nodes])
    if _UNSUPPORTED_LABEL_RE.search(blob):
        defects.append("unsupported_label")

    # 3. Awkward typography / dangling mid-phrase truncation
    for phrase in nodes:
        words = phrase.rstrip(".,;:").split()
        if len(words) >= 3 and words[-1].lower() in _DANGLING_TAIL_WORDS:
            defects.append("awkward_typography")
            break

    # 4. Repeated framing / repetitive transition across recent shots
    prev = list(prev_shots or [])
    if prev:
        last_vb = (prev[-1].get("visual_brief") or {})
        last_tr = str(last_vb.get("visual_treatment") or prev[-1].get("treatment") or "")
        last_fv = int(last_vb.get("camera_framing_variant") or 0)
        last_subj = str(last_vb.get("primary_subject") or "").strip().lower()
        if tr_name and tr_name == last_tr and fvar == last_fv and subj == last_subj:
            defects.append("repeated_framing")
        motif_cur = str(vb.get("visual_motif") or "")
        if motif_cur in ("interlocking_gears", "stratified_layers") and sum(
            1 for ps in prev[-3:] if str((ps.get("visual_brief") or {}).get("visual_motif") or "") == motif_cur
        ) >= 2:
            defects.append("repeated_diagram_motif")
        recent_trans = [str((ps.get("transition") or {}).get("type") or "") for ps in prev[-2:]]
        if trans_type and len(recent_trans) == 2 and all(rt == trans_type for rt in recent_trans):
            defects.append("repetitive_transition")

    return defects


def build_repaired_visual_brief(shot: dict[str, Any], defects: list[str]) -> dict[str, Any]:
    """Produce a genuinely upgraded visual brief targeting the diagnosed defects."""
    from ..visual_intelligence.visual_brief_director import shorten_semantic_phrase, split_semantic_clauses

    brief = dict(shot.get("visual_brief") or {})
    old_tr = str(brief.get("visual_treatment") or "")
    needs_treatment_swap = any(
        d in defects for d in ("dark_or_blank_frame", "flat_low_contrast_card", "low_visual_richness", "static_freeze_detected", "repeated_framing")
    )
    new_tr = next((c for c in _REPAIR_TREATMENT_ORDER if c != old_tr), "exploded_diagram") if needs_treatment_swap else old_tr
    brief["visual_treatment"] = new_tr
    if "repeated_framing" in defects:
        brief["camera_framing_variant"] = int(brief.get("camera_framing_variant") or 0) + 1
    if any(d in defects for d in ("unsupported_label", "awkward_typography", "decorative_only")):
        excerpt = str(brief.get("narration_excerpt") or brief.get("topic") or "")
        brief["headline_text"] = shorten_semantic_phrase(str(brief.get("headline_text") or excerpt), max_chars=44)
        brief["callout_nodes"] = split_semantic_clauses(excerpt, max_clauses=4, max_chars=108) or [brief["headline_text"]]
    if needs_treatment_swap:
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
            gap = 20
            pad = 12
            header_h = 98
            strip_w = pad * 2 + tw * 2 + gap
            strip_h = header_h + th + pad
            strip = Image.new("RGB", (strip_w, strip_h), (14, 16, 22))
            left_x = pad
            right_x = pad + tw + gap
            strip.paste(before_frames[len(before_frames) // 2].resize((tw, th), Image.Resampling.LANCZOS), (left_x, header_h))
            strip.paste(after_frames[len(after_frames) // 2].resize((tw, th), Image.Resampling.LANCZOS), (right_x, header_h))
            d = ImageDraw.Draw(strip)

            def _load_f(sz: int, bold: bool = False) -> ImageFont.FreeTypeFont:
                fp = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
                if Path(fp).exists():
                    return ImageFont.truetype(fp, sz)
                return ImageFont.load_default()

            def _wrap_col(text: str, fnt: ImageFont.FreeTypeFont, max_w: int, max_lines: int = 2) -> list[str]:
                words = str(text).split()
                lines: list[str] = []
                cur = ""
                for w in words:
                    cand = f"{cur} {w}".strip()
                    tb = d.textbbox((0, 0), cand, font=fnt)
                    if (tb[2] - tb[0]) <= max_w or not cur:
                        cur = cand
                    else:
                        lines.append(cur)
                        cur = w
                        if len(lines) >= max_lines - 1:
                            break
                if cur:
                    lines.append(cur)
                return lines[:max_lines]

            f_title = _load_f(16, bold=True)
            f_meta = _load_f(13, bold=False)

            # Bounded panel headers + vertical divider so columns can never collide
            d.rounded_rectangle([(left_x, 8), (left_x + tw, header_h - 8)], radius=6, fill=(28, 18, 22), outline=(220, 95, 95), width=2)
            d.rounded_rectangle([(right_x, 8), (right_x + tw, header_h - 8)], radius=6, fill=(16, 28, 22), outline=(90, 215, 135), width=2)

            bm = before_eval.get("metrics") or {}
            am = after_eval.get("metrics") or {}
            b_title = f"BEFORE ({shot.get('shot_id')}) · {before_eval['status']}"
            b_defects = "Defects: " + ", ".join(before_eval.get("defects") or ["none"])
            b_metrics = f"luma={bm.get('mean_luma')}  std={bm.get('mean_std')}  edge={bm.get('mean_edge_energy')}  delta={bm.get('mean_frame_delta')}"

            a_title = f"AFTER REPAIR ({repaired_brief['visual_treatment']}) · {after_eval['status']}"
            a_note = f"Replaced '{old_tr}' -> '{repaired_brief['visual_treatment']}'"
            a_metrics = f"luma={am.get('mean_luma')}  std={am.get('mean_std')}  edge={am.get('mean_edge_energy')}  delta={am.get('mean_frame_delta')}"

            col_w = tw - 24
            d.text((left_x + 12, 14), _wrap_col(b_title, f_title, col_w, 1)[0], fill=(255, 130, 130), font=f_title)
            for li, ln in enumerate(_wrap_col(b_defects, f_meta, col_w, 2)):
                d.text((left_x + 12, 38 + li * 16), ln, fill=(242, 200, 200), font=f_meta)
            d.text((left_x + 12, 70), _wrap_col(b_metrics, f_meta, col_w, 1)[0], fill=(220, 215, 220), font=f_meta)

            d.text((right_x + 12, 14), _wrap_col(a_title, f_title, col_w, 1)[0], fill=(120, 245, 160), font=f_title)
            d.text((right_x + 12, 38), _wrap_col(a_note, f_meta, col_w, 1)[0], fill=(205, 240, 215), font=f_meta)
            d.text((right_x + 12, 70), _wrap_col(a_metrics, f_meta, col_w, 1)[0], fill=(220, 235, 225), font=f_meta)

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




def _sig_words(text: str) -> set[str]:
    stop = {"the", "and", "for", "with", "from", "that", "this", "into", "over", "under", "was", "were", "are", "have", "been", "has", "had", "its", "their", "about", "which", "where", "while", "also", "more", "than"}
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in stop}


def evaluate_visual_scene_quality(
    shot: dict[str, Any],
    frames: list[Image.Image],
    *,
    prev_shots: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate a rendered scene across all 10 documentary visual-quality criteria.

    Never allows a technically valid frame to pass solely because rendering succeeded.
    """
    frame_eval = inspect_shot_frames(frames, intentional_static=bool(shot.get("intentional_static")))
    editorial_defects = inspect_shot_editorial_and_continuity(shot, prev_shots=prev_shots)

    vb = shot.get("visual_brief") or {}
    nu = vb.get("narrative_understanding") or {}
    narr = str(vb.get("narration_excerpt") or shot.get("description") or "")
    headline = str(vb.get("headline_text") or "")
    nodes = [str(n or "") for n in (vb.get("callout_nodes") or [])]
    tr = str(vb.get("visual_treatment") or shot.get("treatment") or "")
    motif = str(vb.get("visual_motif") or "")
    metrics = frame_eval.get("metrics") or {}

    # 1. Communicates narration (semantic overlap between rendered text and narration)
    narr_toks = _sig_words(narr)
    vis_toks = _sig_words(" ".join([headline, *nodes]))
    rel_overlap = (len(narr_toks & vis_toks) / max(1, min(len(narr_toks), 12))) if narr_toks else 0.0
    communicates_narration = bool(rel_overlap >= 0.30 and headline and nodes)

    # 2. Action understandable
    has_action = bool(nu.get("actions") or nu.get("process_kind") != "abstract_concept")
    action_understandable = bool(tr != "kinetic_statement" or not has_action)

    # 3. Cause and effect visible when narration expresses causality
    cp = nu.get("causal_pair") or vb.get("causal_pair")
    if isinstance(cp, dict) and cp.get("cause") and cp.get("effect"):
        vis_low = " ".join([headline, *nodes]).lower()
        c_toks = _sig_words(str(cp["cause"]))
        e_toks = _sig_words(str(cp["effect"]))
        c_ok = (not c_toks) or any(t in vis_low for t in c_toks)
        e_ok = (not e_toks) or any(t in vis_low for t in e_toks)
        cause_effect_visible = bool(c_ok and e_ok)
    else:
        cause_effect_visible = True

    # 4. Composition supports story
    composition_supports_story = (
        "dark_or_blank_frame" not in frame_eval["defects"]
        and "excessive_empty_space" not in frame_eval["defects"]
        and "flat_low_contrast_card" not in frame_eval["defects"]
    )

    # 5. No unnecessary decoration
    no_unnecessary_decoration = (
        "decorative_only" not in editorial_defects
        and not (tr == "kinetic_statement" and nu.get("process_kind") in ("physical_process", "economic_system", "geographic_spatial"))
    )

    # 6. Non-repetitive (allowing purposeful motif continuity with distinct framing)
    has_continuity_rationale = bool(str(vb.get("motif_continuity_reason") or "").strip())
    non_repetitive = (
        "repeated_framing" not in editorial_defects
        and "repetitive_transition" not in editorial_defects
        and ("repeated_diagram_motif" not in editorial_defects or has_continuity_rationale)
    )

    # 7. Map and diagram accuracy
    non_year_nums = [
        m for m in (vb.get("key_metrics") or [])
        if not re.fullmatch(r"(?:1[0-9]{3}|20[0-2][0-9])", str(m).strip())
    ]
    map_and_diagram_accuracy = True
    if tr == "data_metric_chart" and len(non_year_nums) < 2:
        map_and_diagram_accuracy = False
    if motif == "cartographic_atlas" and tr != "real_geo_map" and not vb.get("allow_illustrative_geo_fallback"):
        map_and_diagram_accuracy = False

    # 8. Text readability
    text_density_words = sum(len(n.split()) for n in nodes) + len(headline.split())
    text_readability = (
        "unsupported_label" not in editorial_defects
        and "awkward_typography" not in editorial_defects
        and text_density_words <= 95
    )

    # 9. Purposeful motion
    purposeful_motion = (
        bool(shot.get("intentional_static"))
        or "static_freeze_detected" not in frame_eval["defects"]
    )

    # 10. Visually complete
    visually_complete = (
        frame_eval["status"] == "PASS"
        and float(metrics.get("mean_edge_energy") or 0.0) >= 1.8
    )

    checks = {
        "communicates_narration": communicates_narration,
        "action_understandable": action_understandable,
        "cause_effect_visible": cause_effect_visible,
        "composition_supports_story": composition_supports_story,
        "no_unnecessary_decoration": no_unnecessary_decoration,
        "non_repetitive": non_repetitive,
        "map_and_diagram_accuracy": map_and_diagram_accuracy,
        "text_readability": text_readability,
        "purposeful_motion": purposeful_motion,
        "visually_complete": visually_complete,
    }
    passed_cnt = sum(1 for v in checks.values() if v)
    score = round(passed_cnt / len(checks), 3)
    all_defects = list(dict.fromkeys([
        *frame_eval["defects"],
        *editorial_defects,
        *[f"failed_{k}" for k, v in checks.items() if not v],
    ]))

    return {
        "status": "PASS" if (passed_cnt == len(checks) and not frame_eval["defects"]) else "FAIL",
        "score": score,
        "narration_visual_relevance": round(min(1.0, rel_overlap), 3),
        "text_density_words": text_density_words,
        "checks": checks,
        "defects": all_defects,
        "frame_metrics": metrics,
    }


def build_structured_defect_records(
    *,
    shot_id: str,
    timestamp_sec: float,
    defects: list[str],
    old_treatment: str,
    new_treatment: str,
    resolved: bool,
) -> list[dict[str, Any]]:
    """Build structured, auditable defect records for every detected issue."""
    severity_map = {
        "dark_or_blank_frame": "critical",
        "no_frames_rendered": "critical",
        "static_freeze_detected": "high",
        "unsupported_label": "high",
        "flat_low_contrast_card": "high",
        "repeated_framing": "medium",
        "repetitive_transition": "medium",
        "awkward_typography": "medium",
        "low_visual_richness": "medium",
        "decorative_only": "high",
    }
    repair_map = {
        "dark_or_blank_frame": "Rebuild composition with verified luminance backdrop and active visual elements.",
        "static_freeze_detected": "Introduce continuous progress-driven temporal progression.",
        "repeated_framing": "Shift camera_framing_variant and/or switch visual composition.",
        "repetitive_transition": "Select a contrasting story-aware transition type.",
        "unsupported_label": "Sanitize labels and drop unsupported placeholder tokens.",
        "awkward_typography": "Reflow using complete semantic clauses and content-fitted card heights.",
        "decorative_only": "Attach narration-connected headline and structured callout nodes.",
    }
    records: list[dict[str, Any]] = []
    for d in defects:
        records.append({
            "scene_id": shot_id,
            "timestamp_sec": round(float(timestamp_sec), 2),
            "category": d,
            "severity": severity_map.get(d, "medium"),
            "root_cause": f"Detected '{d}' in shot '{shot_id}' using treatment '{old_treatment}'.",
            "evidence": f"automated_critic:{d}",
            "proposed_repair": repair_map.get(d, f"Switch treatment '{old_treatment}' -> '{new_treatment}'."),
            "expected_result": f"Clear, readable, narration-connected visual passing '{d}' check.",
            "post_repair_verified": bool(resolved),
        })
    return records
