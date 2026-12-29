"""Phase 3.13 — Pre-Render Slideshow Risk Scorer (Shadow Mode, Clean-Room).

Evaluates documentary episode/scene plans across six dimensions before rendering
to detect accidental slideshow behavior while respecting intentional static holds,
contemplative archival beats, recurring visual motifs, and genre conventions.

All scores range from 0.0 (lowest risk / strongest) to 5.0 (highest risk).
Never mutates input plans and never blocks rendering in shadow mode.
"""

from __future__ import annotations

from collections import Counter
import re
from typing import Any

# Genre-aware static/text tolerance (lower = stricter)
GENRE_PROFILES: dict[str, dict[str, float]] = {
    "history": {"static_tolerance": 0.45, "text_tolerance": 0.30, "motion_min_ratio": 0.45},
    "science": {"static_tolerance": 0.30, "text_tolerance": 0.35, "motion_min_ratio": 0.60},
    "space": {"static_tolerance": 0.25, "text_tolerance": 0.25, "motion_min_ratio": 0.65},
    "mystery": {"static_tolerance": 0.40, "text_tolerance": 0.25, "motion_min_ratio": 0.50},
    "engineering": {"static_tolerance": 0.25, "text_tolerance": 0.30, "motion_min_ratio": 0.65},
    "default": {"static_tolerance": 0.35, "text_tolerance": 0.30, "motion_min_ratio": 0.55},
}

_TEXT_HEAVY_TREATMENTS = frozenset({
    "kinetic_thesis",
    "text_card",
    "title_card",
    "quote_card",
    "stat_card",
    "callout_only",
    "typography_hero",
    "editorial_card",
})

_DECORATIVE_ONLY_MARKERS = (
    "abstract background",
    "generic background",
    "decorative pattern",
    "geometric filler",
    "ambient gradient",
    "placeholder",
    "stock filler",
)

_CINEMATIC_CLAIM_RE = re.compile(
    r"\b(cinematic|photorealistic|3d\s+flythrough|orbital\s+flythrough|volumetric|ray[\s-]?traced|imax|hollywood|unreal\s+engine|blender\s+cycles)\b",
    re.IGNORECASE,
)

_STATIC_INTENT_MARKERS = (
    "hold",
    "pause",
    "stillness",
    "contemplat",
    "document",
    "manuscript",
    "inscription",
    "archival",
    "letter",
    "diagram",
    "evidence",
)


def _clamp(val: float, lo: float = 0.0, hi: float = 5.0) -> float:
    return max(lo, min(hi, float(val)))


_VERDICT_ORDER = ("strong", "acceptable", "revise", "high_risk")


def _verdict_from_score(avg: float) -> str:
    if avg < 2.0:
        return "strong"
    if avg < 3.0:
        return "acceptable"
    if avg < 4.0:
        return "revise"
    return "high_risk"


def _severity_aware_verdict(
    avg: float,
    dimensions: dict[str, dict[str, Any]],
) -> tuple[str, str, bool, str, float, str]:
    """Prevent arithmetic-mean masking when a single dimension fails severely.

    Keeps the raw unweighted mean verdict visible alongside any floor imposed
    by the highest-scoring risk dimension.
    """
    raw_verdict = _verdict_from_score(avg)
    if not dimensions:
        return raw_verdict, raw_verdict, False, "", 0.0, f"average={avg:.2f}"

    max_dim_name, max_dim_obj = max(
        dimensions.items(), key=lambda kv: float(kv[1].get("score", 0.0))
    )
    max_score = float(max_dim_obj.get("score", 0.0))

    guard_verdict = "strong"
    guard_threshold = None
    if max_score >= 4.5:
        guard_verdict = "high_risk"
        guard_threshold = 4.5
    elif max_score >= 3.5:
        guard_verdict = "revise"
        guard_threshold = 3.5
    elif max_score >= 2.5:
        guard_verdict = "acceptable"
        guard_threshold = 2.5

    if _VERDICT_ORDER.index(guard_verdict) > _VERDICT_ORDER.index(raw_verdict):
        return (
            guard_verdict,
            raw_verdict,
            True,
            max_dim_name,
            round(max_score, 2),
            f"max_dimension_guard: {max_dim_name}={max_score:.2f} (>= {guard_threshold:.1f}) overrides average={avg:.2f} ({raw_verdict}).",
        )
    return (
        raw_verdict,
        raw_verdict,
        False,
        max_dim_name,
        round(max_score, 2),
        f"average={avg:.2f} (max_dimension: {max_dim_name}={max_score:.2f}).",
    )


def normalize_plan_shots(plan: Any) -> tuple[str, list[dict[str, Any]], list[str]]:
    """Extract normalized shot records from UIM canonical plans, episodes, or scene lists.

    Tracks whether each record came from an explicit shot, a synthesized chapter
    editorial treatment slot, a chapter-level fallback, or a legacy scene list,
    and whether its narration text was inherited from the parent chapter.
    Handles malformed inputs gracefully without raising.
    """
    notes: list[str] = []
    if not isinstance(plan, dict):
        return "default", [], ["Plan is not a JSON object."]

    raw_genre = str(
        plan.get("category")
        or plan.get("genre")
        or plan.get("niche_id")
        or "default"
    ).strip().lower()
    if raw_genre not in GENRE_PROFILES:
        for key in GENRE_PROFILES:
            if key != "default" and key in raw_genre:
                raw_genre = key
                break
        else:
            raw_genre = "default"

    shots: list[dict[str, Any]] = []
    chapters = plan.get("chapters")
    scenes = plan.get("scenes")

    if isinstance(chapters, list) and chapters:
        for ci, ch in enumerate(chapters):
            if not isinstance(ch, dict):
                notes.append(f"Skipped non-object chapter at index {ci}.")
                continue
            cid = str(ch.get("chapter_id") or f"c{ci + 1:02d}")
            ch_shots = ch.get("shots")
            if isinstance(ch_shots, list) and ch_shots:
                for si, sh in enumerate(ch_shots):
                    if not isinstance(sh, dict):
                        notes.append(f"Skipped non-object shot at {cid}[{si}].")
                        continue
                    shots.append(
                        _normalize_single_shot(
                            sh,
                            cid,
                            f"{cid}_s{si + 1:02d}",
                            ch,
                            source_kind="explicit_shot",
                            inherited_narration=False,
                        )
                    )
            else:
                # Episode-level chapter plan without shot subdivision yet
                treatments = ch.get("editorial_treatments") or []
                if isinstance(treatments, list) and treatments:
                    dur = float(ch.get("target_duration_sec") or 0.0) / max(1, len(treatments))
                    for ti, tr in enumerate(treatments):
                        synth = {
                            "shot_id": f"{cid}_t{ti + 1:02d}",
                            "treatment": tr,
                            "duration_sec": dur,
                            "title": ch.get("title", ""),
                            "subtitle": ch.get("subtitle", ""),
                            "eyebrow": ch.get("eyebrow", ""),
                            "beat_excerpt": ch.get("narration", ""),
                            "primary_asset": ch.get("asset_file"),
                            "renderer": ch.get("renderer"),
                        }
                        shots.append(
                            _normalize_single_shot(
                                synth,
                                cid,
                                synth["shot_id"],
                                ch,
                                source_kind="synthesized_treatment",
                                inherited_narration=bool(ch.get("narration")),
                            )
                        )
                else:
                    shots.append(
                        _normalize_single_shot(
                            ch,
                            cid,
                            cid,
                            ch,
                            source_kind="chapter_fallback",
                            inherited_narration=False,
                        )
                    )
    elif isinstance(scenes, list) and scenes:
        for si, sc in enumerate(scenes):
            if not isinstance(sc, dict):
                notes.append(f"Skipped non-object scene at index {si}.")
                continue
            sid = str(sc.get("scene_id") or f"s{si + 1:02d}")
            shots.append(
                _normalize_single_shot(
                    sc,
                    sid,
                    sid,
                    sc,
                    source_kind="scene",
                    inherited_narration=False,
                )
            )
    else:
        notes.append("Plan contains no 'chapters' or 'scenes' list.")

    return raw_genre, shots, notes


def _normalize_single_shot(
    raw: dict[str, Any],
    chapter_id: str,
    fallback_id: str,
    parent: dict[str, Any],
    *,
    source_kind: str = "explicit_shot",
    inherited_narration: bool = False,
) -> dict[str, Any]:
    cam = raw.get("camera") if isinstance(raw.get("camera"), dict) else {}
    cont = raw.get("continuity") if isinstance(raw.get("continuity"), dict) else {}
    trans = raw.get("transition") if isinstance(raw.get("transition"), dict) else {}

    treatment = str(
        raw.get("treatment")
        or raw.get("archetype")
        or raw.get("renderer")
        or parent.get("renderer")
        or "unspecified"
    ).strip().lower()

    motion = str(
        raw.get("motion_profile")
        or raw.get("motion")
        or cam.get("movement")
        or ""
    ).strip().lower()

    shot_size = str(
        raw.get("shot_size")
        or cam.get("shot_size")
        or cam.get("framing")
        or ""
    ).strip().lower()

    description = " ".join(
        str(x or "")
        for x in (
            raw.get("description"),
            raw.get("visual_concept"),
            raw.get("subtitle"),
            raw.get("beat_excerpt"),
            raw.get("text"),
            raw.get("narration"),
        )
    ).strip()

    intent = str(
        raw.get("narrative_purpose")
        or raw.get("shot_intent")
        or raw.get("intent")
        or (raw.get("visual_action") or {}).get("action_type")
        if isinstance(raw.get("visual_action"), dict)
        else raw.get("narrative_purpose") or raw.get("shot_intent") or ""
    ).strip()

    is_motif = bool(
        raw.get("is_motif")
        or raw.get("motif_id")
        or cont.get("motif_id")
        or cont.get("callback_to")
        or raw.get("intentional_repetition")
    )
    intentional_static = bool(
        raw.get("intentional_static")
        or raw.get("static_reason")
        or (
            motion in ("static", "locked_off", "hold", "none")
            and any(k in description.lower() for k in _STATIC_INTENT_MARKERS)
        )
        or (
            treatment in ("document_examination", "archival_hero_image", "map_focus")
            and motion in ("static", "locked_off", "hold")
        )
    )

    evidence_refs = raw.get("evidence_refs") or parent.get("evidence_refs") or []
    if not isinstance(evidence_refs, list):
        evidence_refs = []

    has_asset = bool(
        raw.get("primary_asset")
        or raw.get("asset_file")
        or parent.get("asset_file")
        or raw.get("secondary_assets")
        or raw.get("assets")
    )

    render_backend = str(
        raw.get("render_backend")
        or raw.get("renderer")
        or parent.get("renderer")
        or ""
    ).strip().lower()

    transition_type = str(
        trans.get("type")
        or raw.get("transition_type")
        or (raw.get("transition") if isinstance(raw.get("transition"), str) else "")
        or ""
    ).strip().lower()

    composition = str(
        raw.get("composition")
        or raw.get("layout")
        or ""
    ).strip().lower()

    metaphor = str(raw.get("visual_metaphor") or "").strip().lower()

    return {
        "shot_id": str(raw.get("shot_id") or raw.get("scene_id") or fallback_id),
        "chapter_id": chapter_id,
        "source_kind": source_kind,
        "inherited_narration": inherited_narration,
        "motion_missing": motion == "",
        "motion_state": (
            "missing"
            if motion == ""
            else (
                "explicit_static"
                if motion in ("none", "static", "locked_off", "hold")
                else "meaningful_motion"
            )
        ),
        "treatment": treatment,
        "motion": motion,
        "shot_size": shot_size,
        "composition": composition,
        "transition": transition_type,
        "metaphor": metaphor,
        "description": description,
        "intent": intent,
        "eyebrow": str(raw.get("eyebrow") or "").strip(),
        "title": str(raw.get("title") or "").strip(),
        "duration_sec": float(raw.get("duration_sec") or raw.get("target_duration_sec") or 0.0),
        "is_motif": is_motif,
        "motif_id": str(raw.get("motif_id") or cont.get("motif_id") or "").strip(),
        "intentional_static": intentional_static,
        "has_asset": has_asset,
        "has_evidence": bool(evidence_refs or raw.get("badge") or raw.get("source_badge") or parent.get("source_badge")),
        "render_backend": render_backend,
        "has_visual_action": isinstance(raw.get("visual_action"), dict),
    }


def assess_plan_completeness(plan: Any) -> dict[str, Any]:
    """Audit structural plan granularity separately from slideshow risk scoring.

    Distinguishes explicit shot-level plans, chapter-level plans with editorial
    treatments, sparse chapter-only plans, and legacy scene lists without
    mutating the input plan or influencing slideshow risk scores.
    """
    _, shots, notes = normalize_plan_shots(plan)
    if not isinstance(plan, dict) or not shots:
        return {
            "granularity": "empty",
            "chapter_count": 0,
            "explicit_shot_count": 0,
            "synthesized_treatment_count": 0,
            "chapter_fallback_count": 0,
            "scene_count": 0,
            "normalized_unit_count": 0,
            "total_duration_sec": 0.0,
            "avg_sec_per_unit": 0.0,
            "motion_metadata_present_count": 0,
            "motion_metadata_missing_count": 0,
            "notes": notes or ["Plan contains no chapters or scenes."],
        }

    kind_counts = Counter(s["source_kind"] for s in shots)
    explicit_count = kind_counts.get("explicit_shot", 0)
    synth_count = kind_counts.get("synthesized_treatment", 0)
    fallback_count = kind_counts.get("chapter_fallback", 0)
    scene_count = kind_counts.get("scene", 0)

    chapters = plan.get("chapters") if isinstance(plan.get("chapters"), list) else []
    chapter_count = sum(1 for c in chapters if isinstance(c, dict))

    if explicit_count > 0 and synth_count == 0 and fallback_count == 0:
        granularity = "shot_level"
    elif scene_count > 0 and chapter_count == 0:
        granularity = "scene_list"
    elif synth_count > 0 and explicit_count == 0 and fallback_count == 0:
        granularity = "chapter_with_treatments"
    elif fallback_count > 0 and explicit_count == 0 and synth_count == 0:
        granularity = "chapter_only"
    else:
        granularity = "mixed"

    sum_unit_dur = sum(float(s["duration_sec"] or 0.0) for s in shots)
    top_dur = float(plan.get("target_duration_sec") or 0.0)
    total_dur = sum_unit_dur if sum_unit_dur > 0.0 else top_dur
    avg_sec = (total_dur / len(shots)) if (total_dur > 0.0 and shots) else 0.0

    motion_missing = sum(1 for s in shots if s["motion_missing"])
    motion_present = len(shots) - motion_missing

    audit_notes: list[str] = list(notes)
    if granularity == "chapter_only":
        audit_notes.append(
            f"Chapter-only plan ({chapter_count} chapter(s), 0 explicit shots, 0 editorial_treatments): "
            f"normalizer emits 1 record per chapter (avg {avg_sec:.1f}s/unit)."
        )
    elif granularity == "chapter_with_treatments":
        audit_notes.append(
            f"Chapter-level plan with editorial_treatments ({chapter_count} chapter(s) -> "
            f"{synth_count} synthesized slots, 0 explicit shots, avg {avg_sec:.1f}s/slot)."
        )
    elif granularity == "scene_list":
        audit_notes.append(
            f"Legacy scene-list schema ({scene_count} scene(s), 0 chapters, avg {avg_sec:.1f}s/scene)."
        )
    elif granularity == "mixed":
        audit_notes.append(
            f"Mixed granularity: explicit_shots={explicit_count}, "
            f"synthesized_treatments={synth_count}, chapter_fallbacks={fallback_count}."
        )

    if motion_missing == len(shots):
        audit_notes.append(
            "No motion_profile/camera.movement metadata present in any unit; "
            "motion dimension reflects missing metadata rather than confirmed static holds."
        )
    elif motion_missing > 0:
        audit_notes.append(
            f"Motion metadata omitted on {motion_missing}/{len(shots)} unit(s)."
        )

    return {
        "granularity": granularity,
        "chapter_count": chapter_count,
        "explicit_shot_count": explicit_count,
        "synthesized_treatment_count": synth_count,
        "chapter_fallback_count": fallback_count,
        "scene_count": scene_count,
        "normalized_unit_count": len(shots),
        "total_duration_sec": round(total_dur, 2),
        "avg_sec_per_unit": round(avg_sec, 2),
        "motion_metadata_present_count": motion_present,
        "motion_metadata_missing_count": motion_missing,
        "notes": audit_notes,
    }


def score_slideshow_risk(plan: Any, *, genre: str | None = None) -> dict[str, Any]:
    """Compute 6-dimension slideshow risk report in non-blocking shadow mode."""
    detected_genre, shots, notes = normalize_plan_shots(plan)
    eff_genre = (genre or detected_genre or "default").strip().lower()
    profile = GENRE_PROFILES.get(eff_genre, GENRE_PROFILES["default"])

    if not shots:
        return {
            "gate": "slideshow_risk_scorer",
            "mode": "shadow",
            "blocking": False,
            "genre": eff_genre,
            "shot_count": 0,
            "average_score": 5.0,
            "verdict": "high_risk",
            "dimensions": {},
            "problem_shots": [],
            "per_scene": [],
            "false_positive_indicators": notes,
            "suggestions": ["Provide a valid plan containing non-empty 'chapters' or 'scenes'."],
        }

    n = len(shots)
    fp_indicators: list[str] = list(notes)
    per_scene_issues: dict[str, list[dict[str, Any]]] = {s["shot_id"]: [] for s in shots}
    per_scene_scores: dict[str, float] = {s["shot_id"]: 0.0 for s in shots}

    def flag(shot_id: str, dim: str, reason: str, suggestion: str, penalty: float) -> None:
        per_scene_issues[shot_id].append({
            "dimension": dim,
            "reason": reason,
            "suggestion": suggestion,
            "penalty": round(penalty, 2),
        })
        per_scene_scores[shot_id] += penalty

    # 1. Repetitive visual treatments (motif-aware)
    non_motif_treatments = [s["treatment"] for s in shots if not s["is_motif"]]
    tr_counts = Counter(non_motif_treatments)
    top_share = (tr_counts.most_common(1)[0][1] / max(1, len(non_motif_treatments))) if tr_counts else 0.0
    consecutive_runs = 0
    for i in range(1, n):
        if shots[i]["treatment"] == shots[i - 1]["treatment"] and shots[i]["treatment"] != "unspecified":
            if shots[i]["is_motif"] or shots[i - 1]["is_motif"]:
                fp_indicators.append(
                    f"Exempted repeated treatment '{shots[i]['treatment']}' on {shots[i]['shot_id']} (intentional motif/callback)."
                )
            else:
                consecutive_runs += 1
                flag(
                    shots[i]["shot_id"],
                    "repetitive_visual_treatments",
                    f"Repeats treatment '{shots[i]['treatment']}' consecutively without motif marker.",
                    "Alternate with a close-up, map/diagram beat, or archival document examination.",
                    1.0,
                )
    dim1_score = _clamp(
        (max(0.0, top_share - 0.35) * 6.0 if n >= 4 else 0.0) + min(2.5, consecutive_runs * 0.85)
    )

    # 2. Decorative visuals without narrative purpose
    deco_hits = 0
    for s in shots:
        desc_l = s["description"].lower()
        is_deco_text = any(m in desc_l for m in _DECORATIVE_ONLY_MARKERS)
        ungrounded = (not s["has_asset"]) and (not s["has_visual_action"]) and (not s["has_evidence"])
        if is_deco_text:
            deco_hits += 1
            flag(
                s["shot_id"],
                "decorative_visuals",
                "Description signals decorative/filler imagery instead of evidence-backed subject matter.",
                "Bind the shot to a specific archival plate, map region, or mechanism tied to narration.",
                1.5,
            )
        elif ungrounded and not s["is_motif"]:
            deco_hits += 0.6
            flag(
                s["shot_id"],
                "decorative_visuals",
                "No primary asset, visual action, or evidence reference attached.",
                "Attach a verified source asset or semantic visual action before rendering.",
                1.0,
            )
    dim2_score = _clamp((deco_hits / n) * 5.0)

    # 3. Insufficient meaningful motion (distinguishes missing vs explicit_static vs meaningful_motion)
    uncertainty_warnings: list[str] = []
    unexempted_static = 0.0
    motion_meta_missing = 0
    explicit_static_count = 0
    meaningful_motion_count = 0
    intentional_static_count = 0
    for s in shots:
        m_state = s["motion_state"]
        if m_state == "missing":
            motion_meta_missing += 1
            continue
        if s["intentional_static"]:
            intentional_static_count += 1
            fp_indicators.append(
                f"Exempted static framing on {s['shot_id']} (intentional contemplative/archival hold)."
            )
            continue
        if m_state == "explicit_static":
            explicit_static_count += 1
            unexempted_static += 1.0
            flag(
                s["shot_id"],
                "insufficient_meaningful_motion",
                f"Explicit static motion profile '{s['motion']}' without intentional-static justification.",
                "Assign a narrative camera/subject action or mark intentional_static=true with reason.",
                1.1,
            )
        else:
            meaningful_motion_count += 1

    evaluated_motion_count = n - motion_meta_missing
    motion_evidence_coverage = evaluated_motion_count / n if n > 0 else 0.0
    if motion_meta_missing > 0:
        uncertainty_warnings.append(
            f"Motion metadata missing on {motion_meta_missing}/{n} shot(s); "
            "treated as uncertainty (no automatic slideshow-risk penalty)."
        )

    if evaluated_motion_count > 0:
        static_ratio = unexempted_static / evaluated_motion_count
        dim3_score = _clamp(max(0.0, static_ratio - (profile["static_tolerance"] * 0.25)) * 5.0)
        dim3_status = "evaluated" if motion_meta_missing == 0 else "partial_evidence"
    else:
        dim3_score = 0.0
        dim3_status = "uncertain"

    motion_state_counts = {
        "missing": motion_meta_missing,
        "explicit_static": explicit_static_count,
        "meaningful_motion": meaningful_motion_count,
        "intentional_static": intentional_static_count,
    }

    # 4. Weak or missing shot intent
    weak_intent = 0
    for s in shots:
        has_any_intent = bool(s["intent"] or s["has_visual_action"] or (s["eyebrow"] and s["title"]))
        if not has_any_intent and len(s["description"].split()) < 6:
            weak_intent += 1
            flag(
                s["shot_id"],
                "weak_shot_intent",
                "Missing narrative purpose, visual action, and framing description.",
                "Specify what the viewer should notice and why this shot advances the argument.",
                1.2,
            )
    dim4_score = _clamp((weak_intent / n) * 5.0)

    # 5. Excessive typography dependence
    text_shots = [s for s in shots if s["treatment"] in _TEXT_HEAVY_TREATMENTS]
    text_ratio = len(text_shots) / n
    for s in text_shots:
        if text_ratio > profile["text_tolerance"]:
            flag(
                s["shot_id"],
                "excessive_typography_dependence",
                f"Text-heavy treatment '{s['treatment']}' contributes to {text_ratio:.0%} text-first shots (genre budget {profile['text_tolerance']:.0%}).",
                "Replace with visual evidence, cutaway, map, or animated demonstration.",
                0.9,
            )
    dim5_score = _clamp(max(0.0, (text_ratio - profile["text_tolerance"]) / max(0.2, 1.0 - profile["text_tolerance"])) * 5.0)

    # 6. Unsupported cinematic or visual claims
    unsupported_claims = 0
    for s in shots:
        if _CINEMATIC_CLAIM_RE.search(s["description"]):
            supported = (
                s["render_backend"] in ("threejs", "cinematic_cpu", "blender", "3d_world", "hybrid_cinematic")
                or "3d" in s["render_backend"]
                or "cinematic" in s["render_backend"]
            )
            if not supported:
                unsupported_claims += 1
                flag(
                    s["shot_id"],
                    "unsupported_cinematic_claims",
                    f"Narration/visual plan claims cinematic/3D treatment while render_backend is '{s['render_backend'] or 'unspecified'}'.",
                    "Route to a 3D/cinematic backend or revise description to match actual 2D treatment.",
                    1.3,
                )
    dim6_score = _clamp((unsupported_claims / n) * 5.0 * 1.5)

    dimensions = {
        "repetitive_visual_treatments": {
            "score": round(dim1_score, 2),
            "explanation": f"Top non-motif treatment share={top_share:.0%}, consecutive identical runs={consecutive_runs}.",
        },
        "decorative_visuals": {
            "score": round(dim2_score, 2),
            "explanation": f"Weighted decorative/ungrounded shots={deco_hits:.1f}/{n}.",
        },
        "insufficient_meaningful_motion": {
            "score": round(dim3_score, 2),
            "status": dim3_status,
            "explanation": (
                f"Unexempted explicit_static={int(unexempted_static)}/{evaluated_motion_count} evaluated "
                f"(meaningful_motion={meaningful_motion_count}, intentional_static={intentional_static_count}, "
                f"missing_metadata={motion_meta_missing} [uncertainty only, unpenalized])."
            ),
        },
        "weak_shot_intent": {
            "score": round(dim4_score, 2),
            "explanation": f"Shots lacking intent/framing/action={weak_intent}/{n}.",
        },
        "excessive_typography_dependence": {
            "score": round(dim5_score, 2),
            "explanation": f"Text-heavy shots={len(text_shots)}/{n} ({text_ratio:.0%} vs {eff_genre} tolerance {profile['text_tolerance']:.0%}).",
        },
        "unsupported_cinematic_claims": {
            "score": round(dim6_score, 2),
            "explanation": f"Shots claiming cinematic/3D without matching backend={unsupported_claims}/{n}.",
        },
    }

    avg_score = sum(d["score"] for d in dimensions.values()) / len(dimensions)
    verdict, raw_avg_verdict, guard_triggered, max_dim_name, max_dim_score, verdict_reason = (
        _severity_aware_verdict(avg_score, dimensions)
    )
    has_uncertainty = bool(uncertainty_warnings)
    if has_uncertainty and verdict == "strong":
        verdict = "uncertain"
        verdict_reason = (
            f"uncertainty: missing motion metadata on {motion_meta_missing}/{n} shot(s); "
            "cannot certify plan 'strong' without motion evidence."
        )
    per_scene = [
        {
            "shot_id": s["shot_id"],
            "chapter_id": s["chapter_id"],
            "risk_score": round(_clamp(per_scene_scores[s["shot_id"]]), 2),
            "intentional_static": s["intentional_static"],
            "is_motif": s["is_motif"],
            "issues": per_scene_issues[s["shot_id"]],
        }
        for s in shots
    ]
    problem_shots = [p["shot_id"] for p in per_scene if p["risk_score"] >= 1.5]

    suggestions: list[str] = []
    if dim1_score >= 2.0:
        suggestions.append("Increase treatment variety across non-motif beats.")
    if dim2_score >= 2.0:
        suggestions.append("Attach evidence-backed assets or semantic visual actions to ungrounded shots.")
    if dim3_score >= 2.0:
        suggestions.append("Specify meaningful camera/subject motion or explicitly mark intentional_static holds.")
    if motion_meta_missing > 0:
        suggestions.append("Populate motion_profile or camera.movement metadata to remove motion-evaluation uncertainty.")
    if dim4_score >= 2.0:
        suggestions.append("Add narrative_purpose or visual_action metadata to under-specified shots.")
    if dim5_score >= 2.0:
        suggestions.append("Convert excess text-first cards into visual evidence or diagram beats.")
    if dim6_score >= 1.5:
        suggestions.append("Align cinematic/3D wording with the actual render backend assigned.")

    return {
        "gate": "slideshow_risk_scorer",
        "mode": "shadow",
        "blocking": False,
        "genre": eff_genre,
        "shot_count": n,
        "average_score": round(avg_score, 2),
        "raw_average_verdict": raw_avg_verdict,
        "max_dimension_name": max_dim_name,
        "max_dimension_score": max_dim_score,
        "severity_guard_triggered": guard_triggered,
        "has_uncertainty": has_uncertainty,
        "uncertainty_warnings": uncertainty_warnings,
        "motion_evidence_coverage": round(motion_evidence_coverage, 2),
        "motion_state_counts": motion_state_counts,
        "verdict": verdict,
        "verdict_reason": verdict_reason,
        "dimensions": dimensions,
        "problem_shots": problem_shots,
        "per_scene": per_scene,
        "false_positive_indicators": fp_indicators,
        "suggestions": suggestions,
    }
