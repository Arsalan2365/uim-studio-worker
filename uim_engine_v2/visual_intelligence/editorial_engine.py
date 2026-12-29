"""Universal Documentary Visual Intelligence & Anti-Slideshow Editorial Engine (Phase 3.8.3).

Transforms narration text, chapter metadata, and verified archival asset provenance
into a structured, visually diverse ShotManifest with 12 editorial treatments,
8 topic-aware editorial strategies, an anti-repetition reuse ledger, and a
14-gate anti-slideshow QA evaluator.

Strict honesty rules:
  - Missing provenance, missing assets, or unverified frames produce HOLD or FAIL,
    never auto-PASS.
  - A sequence of repetitive full-screen slow-zoom photographs FAILS QA.
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any

EDITORIAL_TREATMENTS: tuple[str, ...] = (
    "full_frame_archival",
    "detail_closeup_crop",
    "layered_parallax",
    "annotated_evidence",
    "document_examination",
    "map_route_overlay",
    "split_screen_compare",
    "timeline_construction",
    "diagram_assembly",
    "multi_image_evidence",
    "subject_spotlight",
    "contextual_wipe",
)

MOTION_PROFILES: tuple[str, ...] = (
    "push_in",
    "pull_out",
    "pan_left",
    "pan_right",
    "tilt_up",
    "diagonal_track",
    "parallax_drift",
    "scan_sweep",
    "reveal_wipe",
    "node_progression",
    "focus_rack",
    "split_divider",
)

# 8 topic-aware editorial strategies defining preferred treatment sequences
EDITORIAL_STRATEGIES: dict[str, dict[str, Any]] = {
    "space_astronomy": {
        "label": "Space & Astronomy",
        "preferred_treatments": [
            "subject_spotlight",
            "map_route_overlay",
            "diagram_assembly",
            "detail_closeup_crop",
            "annotated_evidence",
            "timeline_construction",
            "multi_image_evidence",
            "contextual_wipe",
        ],
        "preferred_motions": ["parallax_drift", "diagonal_track", "node_progression", "push_in", "pan_right"],
        "pacing_sec": (5.0, 9.5),
    },
    "ancient_medieval_history": {
        "label": "Ancient & Medieval History",
        "preferred_treatments": [
            "document_examination",
            "map_route_overlay",
            "layered_parallax",
            "timeline_construction",
            "annotated_evidence",
            "detail_closeup_crop",
            "full_frame_archival",
        ],
        "preferred_motions": ["scan_sweep", "pan_left", "parallax_drift", "node_progression", "tilt_up"],
        "pacing_sec": (5.5, 10.5),
    },
    "modern_history": {
        "label": "Modern History",
        "preferred_treatments": [
            "full_frame_archival",
            "document_examination",
            "split_screen_compare",
            "timeline_construction",
            "multi_image_evidence",
            "annotated_evidence",
            "contextual_wipe",
        ],
        "preferred_motions": ["push_in", "scan_sweep", "split_divider", "node_progression", "pan_right"],
        "pacing_sec": (4.5, 9.0),
    },
    "science": {
        "label": "Science & Discovery",
        "preferred_treatments": [
            "diagram_assembly",
            "detail_closeup_crop",
            "split_screen_compare",
            "annotated_evidence",
            "timeline_construction",
            "subject_spotlight",
            "layered_parallax",
        ],
        "preferred_motions": ["push_in", "split_divider", "focus_rack", "node_progression", "parallax_drift"],
        "pacing_sec": (4.5, 9.0),
    },
    "engineering_tech": {
        "label": "Engineering & Technology",
        "preferred_treatments": [
            "diagram_assembly",
            "detail_closeup_crop",
            "annotated_evidence",
            "split_screen_compare",
            "document_examination",
            "contextual_wipe",
            "multi_image_evidence",
        ],
        "preferred_motions": ["focus_rack", "pan_right", "split_divider", "scan_sweep", "reveal_wipe"],
        "pacing_sec": (4.5, 8.5),
    },
    "geography_env": {
        "label": "Geography & Environment",
        "preferred_treatments": [
            "map_route_overlay",
            "split_screen_compare",
            "layered_parallax",
            "multi_image_evidence",
            "detail_closeup_crop",
            "timeline_construction",
        ],
        "preferred_motions": ["diagonal_track", "split_divider", "pan_left", "parallax_drift", "pull_out"],
        "pacing_sec": (5.0, 9.5),
    },
    "mystery_investigation": {
        "label": "Mystery & Investigation",
        "preferred_treatments": [
            "document_examination",
            "annotated_evidence",
            "multi_image_evidence",
            "subject_spotlight",
            "detail_closeup_crop",
            "contextual_wipe",
            "map_route_overlay",
        ],
        "preferred_motions": ["scan_sweep", "push_in", "focus_rack", "reveal_wipe", "pan_left"],
        "pacing_sec": (4.0, 8.5),
    },
    "biography": {
        "label": "Biography",
        "preferred_treatments": [
            "full_frame_archival",
            "document_examination",
            "layered_parallax",
            "timeline_construction",
            "subject_spotlight",
            "multi_image_evidence",
        ],
        "preferred_motions": ["pull_out", "scan_sweep", "parallax_drift", "node_progression", "tilt_up"],
        "pacing_sec": (5.0, 10.0),
    },
}

_CATEGORY_ALIASES: dict[str, str] = {
    "space": "space_astronomy",
    "astronomy": "space_astronomy",
    "space_astronomy": "space_astronomy",
    "ancient_history": "ancient_medieval_history",
    "medieval_history": "ancient_medieval_history",
    "ancient_medieval_history": "ancient_medieval_history",
    "history": "modern_history",
    "modern_history": "modern_history",
    "science": "science",
    "engineering": "engineering_tech",
    "technology": "engineering_tech",
    "engineering_tech": "engineering_tech",
    "geography": "geography_env",
    "environment": "geography_env",
    "geography_env": "geography_env",
    "mystery": "mystery_investigation",
    "investigation": "mystery_investigation",
    "mystery_investigation": "mystery_investigation",
    "biography": "biography",
}


MAX_AV_DRIFT_SEC = 0.10
DEFAULT_CHARON_WPM = 120.0


def estimate_word_budget(target_duration_sec: float, words_per_minute: float = DEFAULT_CHARON_WPM) -> dict[str, int]:
    """Estimate target narration word count calibrated to actual TTS speaking rate."""
    target = max(1, int(round((max(5.0, target_duration_sec) / 60.0) * words_per_minute)))
    low = max(1, int(round(target * 0.96)))
    high = max(low + 1, int(round(target * 1.04)))
    return {"target_words": target, "min_words": low, "max_words": high, "assumed_wpm": int(round(words_per_minute))}


def check_chapter_asset_isolation(
    shots: list["EditorialShot"],
    allowed_by_chapter: dict[str, set[str]],
) -> dict[str, Any]:
    """Verify every shot only uses assets explicitly assigned/approved for its chapter."""
    violations: list[dict[str, Any]] = []
    for sh in shots:
        allowed = allowed_by_chapter.get(sh.chapter_id, set())
        used = ([sh.primary_asset] if sh.primary_asset else []) + list(sh.secondary_assets)
        for u in used:
            if u not in allowed:
                violations.append({"shot_id": sh.shot_id, "chapter_id": sh.chapter_id, "unauthorized_asset": u})
    return {"isolated": len(violations) == 0, "violation_count": len(violations), "violations": violations}


def resolve_editorial_strategy(category: str) -> dict[str, Any]:
    key = _CATEGORY_ALIASES.get(str(category or "").strip().lower(), "science")
    return {"strategy_key": key, **EDITORIAL_STRATEGIES[key]}


@dataclass
class EditorialShot:
    shot_id: str
    chapter_id: str
    beat_index: int
    start_sec: float
    end_sec: float
    duration_sec: float
    narration_excerpt: str
    visual_intent: str
    treatment: str
    motion_profile: str
    transition: str
    primary_asset: str | None
    secondary_assets: list[str] = field(default_factory=list)
    asset_type: str = "archival"
    provenance_verified: bool = False
    asset_sha256: str | None = None
    source_attribution: str = ""
    disclosure: str = "real_archival_or_agency_media"
    focal_point: tuple[float, float] = (0.5, 0.5)
    composition_key: str = ""
    is_static: bool = False
    overlay_spec: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AssetReuseLedger:
    """Tracks asset and composition reuse across shots to prevent slideshow repetition."""

    asset_uses: dict[str, int] = field(default_factory=dict)
    composition_history: list[str] = field(default_factory=list)
    treatment_history: list[str] = field(default_factory=list)
    motion_history: list[str] = field(default_factory=list)

    def record(self, asset: str | None, treatment: str, motion: str, composition_key: str) -> None:
        if asset:
            self.asset_uses[asset] = self.asset_uses.get(asset, 0) + 1
        self.treatment_history.append(treatment)
        self.motion_history.append(motion)
        self.composition_history.append(composition_key)

    def last_treatment(self) -> str | None:
        return self.treatment_history[-1] if self.treatment_history else None

    def last_motion(self) -> str | None:
        return self.motion_history[-1] if self.motion_history else None

    def last_composition(self) -> str | None:
        return self.composition_history[-1] if self.composition_history else None


def _split_narration_into_beats(narration: str, target_beats: int) -> list[str]:
    clean = re.sub(r"\s+", " ", narration or "").strip()
    if not clean:
        return ["Visual transition beat."]
    raw_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
    if len(raw_sents) <= 1:
        words = clean.split()
        if len(words) < 12 or target_beats <= 1:
            return [clean]
        chunk_sz = max(6, math.ceil(len(words) / target_beats))
        return [" ".join(words[i : i + chunk_sz]) for i in range(0, len(words), chunk_sz)]
    if len(raw_sents) <= target_beats:
        return raw_sents
    # Group sentences cleanly into target_beats buckets
    buckets: list[list[str]] = [[] for _ in range(target_beats)]
    for i, sent in enumerate(raw_sents):
        buckets[min(target_beats - 1, int(i * target_beats / len(raw_sents)))].append(sent)
    return [" ".join(b) for b in buckets if b]


def _infer_visual_intent(excerpt: str, default_intent: str = "evidence") -> str:
    low = excerpt.lower()
    if any(k in low for k in ("map", "trajectory", "route", "orbit", "billion", "miles", "kilometer", "solar system", "interstellar", "edge", "heliopause")):
        return "geographic_or_trajectory"
    if any(k in low for k in ("1977", "1979", "1980", "1990", "2012", "year", "decade", "timeline", "launched", "passed", "reached")):
        return "chronology"
    if any(k in low for k in ("diagram", "antenna", "magnetometer", "plasma", "copper", "gold", "etched", "instrument", "system", "record", "pulsar")):
        return "technical_anatomy"
    if any(k in low for k in ("compare", "both", "versus", "unlike", "between", "while", "twin", "pair")):
        return "comparison"
    if any(k in low for k in ("document", "etched", "cover", "inscribed", "diagram", "message", "greeting", "sounds", "archive")):
        return "document_study"
    if any(k in low for k in ("detail", "close", "spot", "ring", "beam", "dot", "pixel", "fragile", "speck")):
        return "detail_inspection"
    return default_intent


def _pick_treatment_for_intent(
    intent: str,
    strategy: dict[str, Any],
    ledger: AssetReuseLedger,
    has_multiple_assets: bool,
    beat_idx: int,
    chapter_override: str | None = None,
) -> str:
    intent_map: dict[str, list[str]] = {
        "geographic_or_trajectory": ["map_route_overlay", "layered_parallax", "annotated_evidence"],
        "chronology": ["timeline_construction", "contextual_wipe", "multi_image_evidence"],
        "technical_anatomy": ["diagram_assembly", "annotated_evidence", "detail_closeup_crop"],
        "comparison": ["split_screen_compare", "multi_image_evidence", "contextual_wipe"],
        "document_study": ["document_examination", "detail_closeup_crop", "annotated_evidence"],
        "detail_inspection": ["detail_closeup_crop", "subject_spotlight", "annotated_evidence"],
        "evidence": strategy["preferred_treatments"],
    }
    candidates = list(intent_map.get(intent, strategy["preferred_treatments"]))
    # Append full strategy pool so we always have non-repeating fallbacks
    for t in strategy["preferred_treatments"]:
        if t not in candidates:
            candidates.append(t)
    if chapter_override and chapter_override in EDITORIAL_TREATMENTS and beat_idx == 0:
        candidates.insert(0, chapter_override)

    last_t = ledger.last_treatment()
    for t in candidates:
        if t in ("split_screen_compare", "multi_image_evidence") and not has_multiple_assets:
            continue
        if t != last_t:
            return t
    return "layered_parallax" if last_t != "layered_parallax" else "subject_spotlight"


def _pick_motion_for_treatment(treatment: str, ledger: AssetReuseLedger, beat_idx: int) -> str:
    mapping = {
        "full_frame_archival": ["push_in", "pull_out", "pan_right"],
        "detail_closeup_crop": ["focus_rack", "push_in", "pan_left"],
        "layered_parallax": ["parallax_drift", "diagonal_track"],
        "annotated_evidence": ["pan_right", "focus_rack", "pull_out"],
        "document_examination": ["scan_sweep", "tilt_up"],
        "map_route_overlay": ["diagonal_track", "node_progression"],
        "split_screen_compare": ["split_divider", "pan_left"],
        "timeline_construction": ["node_progression", "pan_right"],
        "diagram_assembly": ["focus_rack", "parallax_drift"],
        "multi_image_evidence": ["pan_right", "pull_out"],
        "subject_spotlight": ["push_in", "focus_rack"],
        "contextual_wipe": ["reveal_wipe", "pan_left"],
    }
    choices = mapping.get(treatment, list(MOTION_PROFILES))
    last_m = ledger.last_motion()
    rotated = choices[beat_idx % len(choices) :] + choices[: beat_idx % len(choices)]
    for m in rotated:
        if m != last_m:
            return m
    return rotated[0]


def _pick_focal_point(beat_idx: int, treatment: str) -> tuple[float, float]:
    if treatment == "detail_closeup_crop":
        pts = [(0.42, 0.44), (0.58, 0.46), (0.46, 0.56), (0.54, 0.38)]
        return pts[beat_idx % len(pts)]
    if treatment == "subject_spotlight":
        pts = [(0.50, 0.46), (0.45, 0.50), (0.55, 0.48)]
        return pts[beat_idx % len(pts)]
    return (0.5, 0.5)


def build_chapter_shot_manifest(
    *,
    chapter_id: str,
    chapter_spec: dict[str, Any],
    category: str,
    duration_sec: float,
    provenance_by_file: dict[str, dict[str, Any]],
    ledger: AssetReuseLedger | None = None,
    previous_asset: str | None = None,
) -> list[EditorialShot]:
    """Build a varied, pacing-weighted shot manifest for one documentary chapter."""
    if ledger is None:
        ledger = AssetReuseLedger()
    strategy = resolve_editorial_strategy(category)
    min_p, max_p = strategy["pacing_sec"]
    avg_p = (min_p + max_p) * 0.5
    target_beats = max(2, min(8, int(round(max(duration_sec, 6.0) / avg_p))))

    narration = str(chapter_spec.get("narration", "")).strip()
    excerpts = _split_narration_into_beats(narration, target_beats)

    # Weight durations naturally by excerpt word count (prevents uniform robotic pacing!)
    word_counts = [max(4, len(e.split())) for e in excerpts]
    total_w = float(sum(word_counts))
    durations: list[float] = []
    for i, wc in enumerate(word_counts):
        if i == len(word_counts) - 1:
            rem = max(1.0, round(duration_sec - sum(durations), 3))
            durations.append(rem)
        else:
            raw_d = duration_sec * (wc / total_w)
            durations.append(round(max(2.0, min(raw_d, duration_sec * 0.65)), 3))

    # Build candidate verified asset pool for this chapter
    chapter_assets: list[str] = []
    primary = chapter_spec.get("asset_file")
    if primary:
        chapter_assets.append(str(primary))
    for extra in chapter_spec.get("secondary_assets", []):
        if extra and str(extra) not in chapter_assets:
            chapter_assets.append(str(extra))
    # Phase 3.8.4: Strictly no global fallback rotation — chapter isolation enforced.

    has_multi = len(chapter_assets) >= 2
    explicit_treatments = chapter_spec.get("editorial_treatments") or []
    shots: list[EditorialShot] = []
    cursor = 0.0

    for idx, (excerpt, sdur) in enumerate(zip(excerpts, durations)):
        intent = _infer_visual_intent(excerpt)
        override = explicit_treatments[idx] if idx < len(explicit_treatments) else None
        treatment = _pick_treatment_for_intent(
            intent=intent,
            strategy=strategy,
            ledger=ledger,
            has_multiple_assets=has_multi,
            beat_idx=idx,
            chapter_override=override,
        )
        motion = _pick_motion_for_treatment(treatment, ledger, idx)
        transition = "contextual_wipe" if idx > 0 and idx % 3 == 0 else ("cross_dissolve" if idx > 0 else "fade_in")

        asset_file = chapter_assets[0] if chapter_assets else None
        secondary: list[str] = []
        if treatment in ("split_screen_compare", "contextual_wipe") and has_multi:
            prev_a = previous_asset if (idx == 0 and previous_asset and previous_asset in chapter_assets and previous_asset != asset_file) else chapter_assets[1 % len(chapter_assets)]
            secondary = [prev_a]
        elif treatment == "multi_image_evidence" and len(chapter_assets) >= 3:
            secondary = [chapter_assets[1], chapter_assets[2]]
        elif idx >= 1 and len(chapter_assets) >= 2 and idx % 2 == 1:
            # Rotate primary asset on alternating beats inside multi-beat chapters
            alt = chapter_assets[1 + ((idx // 2) % max(1, len(chapter_assets) - 1))]
            asset_file = alt

        prov = provenance_by_file.get(asset_file, {}) if asset_file else {}
        prov_ok = bool(prov.get("verified") is True and prov.get("sha256") and prov.get("source_url") and prov.get("license"))
        attr = str(prov.get("attribution") or (f"Credit: {prov.get('creator_provider', 'Unknown')}" if prov else ""))
        comp_key = f"{treatment}|{asset_file or 'none'}|{motion}"

        overlay_spec = {
            "eyebrow": chapter_spec.get("eyebrow", category.replace("_", " ").upper()),
            "title": chapter_spec.get("title", ""),
            "subtitle": chapter_spec.get("subtitle", ""),
            "source_badge": attr or chapter_spec.get("source_badge", ""),
            "milestones": chapter_spec.get("milestones", []),
            "map_labels": chapter_spec.get("map_labels", []),
            "callouts": chapter_spec.get("callouts", []),
            "cards": chapter_spec.get("cards", []),
            "beat_excerpt": excerpt,
        }

        shot = EditorialShot(
            shot_id=f"{chapter_id}_s{idx + 1:02d}",
            chapter_id=chapter_id,
            beat_index=idx,
            start_sec=round(cursor, 3),
            end_sec=round(cursor + sdur, 3),
            duration_sec=round(sdur, 3),
            narration_excerpt=excerpt,
            visual_intent=intent,
            treatment=treatment,
            motion_profile=motion,
            transition=transition,
            primary_asset=asset_file,
            secondary_assets=secondary,
            asset_type=str(prov.get("asset_type", "archival")),
            provenance_verified=prov_ok,
            asset_sha256=prov.get("sha256"),
            source_attribution=attr,
            disclosure=str(prov.get("disclosure", "real_archival_or_agency_media")),
            focal_point=_pick_focal_point(idx, treatment),
            composition_key=comp_key,
            is_static=False,
            overlay_spec=overlay_spec,
        )
        shots.append(shot)
        ledger.record(asset_file, treatment, motion, comp_key)
        cursor += sdur

    return shots


def evaluate_anti_slideshow_qa(
    *,
    episode_id: str,
    shots: list[EditorialShot],
    black_frames: int | None = None,
    freeze_segments_d1: int | None = None,
    true_freeze_segments: int | None = None,
    av_drift_sec: float | None = None,
    max_av_drift_sec: float = MAX_AV_DRIFT_SEC,
    contact_sheet_inspected: bool = False,
    semantic_review_passed: bool | None = None,
    is_live_production_render: bool = False,
) -> dict[str, Any]:
    """Evaluate all 14 strict anti-slideshow editorial QA gates.

    Never auto-PASSes missing evidence: unmeasured gates return HOLD or FAIL.
    """
    n = len(shots)
    gates: list[dict[str, Any]] = []

    def _add(name: str, status: str, value: Any, threshold: str, detail: str) -> None:
        gates.append({
            "gate": name,
            "status": status,  # PASS | HOLD | FAIL
            "measured_value": value,
            "threshold": threshold,
            "detail": detail,
        })

    if n == 0:
        _add("shot_manifest_present", "FAIL", 0, ">= 1 shot", "Empty shot manifest.")
        return {"episode_id": episode_id, "overall_status": "FAIL", "passed_count": 0, "hold_count": 0, "fail_count": 1, "gates": gates}

    # 1. Static shot ratio
    static_ratio = sum(1 for s in shots if s.is_static) / n
    _add(
        "1_static_shot_ratio",
        "PASS" if static_ratio <= 0.15 else "FAIL",
        round(static_ratio, 3),
        "<= 0.15",
        f"{sum(1 for s in shots if s.is_static)}/{n} shots marked static.",
    )

    # 2. Repetitive motion ratio (consecutive identical motion profiles)
    consec_same_motion = sum(1 for i in range(1, n) if shots[i].motion_profile == shots[i - 1].motion_profile)
    rep_motion_ratio = consec_same_motion / max(1, n - 1)
    _add(
        "2_repetitive_motion_ratio",
        "PASS" if rep_motion_ratio <= 0.10 else "FAIL",
        round(rep_motion_ratio, 3),
        "<= 0.10",
        f"{consec_same_motion} consecutive identical motion pairs out of {max(1, n - 1)}.",
    )

    # 3. Duplicate consecutive primary asset detection
    consec_dup_asset = sum(
        1 for i in range(1, n)
        if shots[i].primary_asset and shots[i].primary_asset == shots[i - 1].primary_asset
        and shots[i].treatment == shots[i - 1].treatment
    )
    _add(
        "3_duplicate_asset_detection",
        "PASS" if consec_dup_asset == 0 else "FAIL",
        consec_dup_asset,
        "0 identical consecutive asset+treatment",
        f"{consec_dup_asset} consecutive identical asset+treatment pairs.",
    )

    # 4. Consecutive composition similarity
    consec_same_comp = sum(1 for i in range(1, n) if shots[i].composition_key and shots[i].composition_key == shots[i - 1].composition_key)
    _add(
        "4_consecutive_composition_similarity",
        "PASS" if consec_same_comp == 0 else "FAIL",
        consec_same_comp,
        "0 consecutive identical compositions",
        f"{consec_same_comp} repeated consecutive composition keys.",
    )

    # 5. Visual treatment diversity
    unique_treatments = sorted({s.treatment for s in shots})
    min_req = min(5, n) if n >= 5 else min(2, n)
    _add(
        "5_visual_treatment_diversity",
        "PASS" if len(unique_treatments) >= min_req else "FAIL",
        len(unique_treatments),
        f">= {min_req} distinct treatments",
        f"Treatments used: {unique_treatments}",
    )

    # 6. Semantic narration-to-visual relevance (requires human/VLM inspection)
    if semantic_review_passed is True:
        _add("6_semantic_narration_relevance", "PASS", True, "Verified", "Semantic relevance verified.")
    elif semantic_review_passed is False:
        _add("6_semantic_narration_relevance", "FAIL", False, "Verified", "Semantic relevance failed review.")
    else:
        _add("6_semantic_narration_relevance", "HOLD", "NOT_MEASURED", "Human/VLM review required", "Automated pipeline cannot certify semantic beauty without visual inspection.")

    # 7. Visual continuity (valid transitions between consecutive shots)
    bad_trans = sum(1 for i in range(1, n) if not shots[i].transition)
    _add(
        "7_visual_continuity",
        "PASS" if bad_trans == 0 else "FAIL",
        bad_trans,
        "0 missing transitions",
        "Every shot cut specifies an explicit continuity transition.",
    )

    # 8. Shot duration diversity (std dev > 0.35s prevents robotic fixed-length slideshow)
    durs = [s.duration_sec for s in shots]
    mean_d = sum(durs) / n
    std_d = math.sqrt(sum((d - mean_d) ** 2 for d in durs) / n)
    _add(
        "8_shot_duration_diversity",
        "PASS" if (n < 3 or std_d >= 0.35) else "FAIL",
        round(std_d, 3),
        ">= 0.35s std dev",
        f"Mean shot={mean_d:.2f}s, min={min(durs):.2f}s, max={max(durs):.2f}s, std={std_d:.2f}s.",
    )

    # 9. Motion quality (non-empty approved motion profiles)
    invalid_motions = [s.motion_profile for s in shots if s.motion_profile not in MOTION_PROFILES]
    _add(
        "9_motion_quality",
        "PASS" if not invalid_motions else "FAIL",
        len(invalid_motions),
        "0 invalid motion profiles",
        f"Distinct motions used: {len({s.motion_profile for s in shots})}.",
    )

    # 10. Text / annotation readability (contact sheet visual inspection gate)
    if contact_sheet_inspected:
        _add("10_text_annotation_readability", "PASS", True, "Inspected", "Contact sheet inspected for readability.")
    else:
        _add("10_text_annotation_readability", "HOLD", False, "Contact sheet inspection required", "Pending post-render visual inspection.")

    # 11. Evidence provenance completeness
    prov_ratio = sum(1 for s in shots if s.provenance_verified) / n
    _add(
        "11_evidence_provenance_completeness",
        "PASS" if prov_ratio >= 1.0 else "FAIL",
        round(prov_ratio, 3),
        "== 1.000",
        f"{sum(1 for s in shots if s.provenance_verified)}/{n} shots linked to SHA-256 verified provenance.",
    )

    # 12. AI reconstruction disclosure
    missing_disc = sum(1 for s in shots if not s.disclosure)
    _add(
        "12_ai_reconstruction_disclosure",
        "PASS" if missing_disc == 0 else "FAIL",
        missing_disc,
        "0 undisclosed shots",
        "Every shot declares explicit media/reconstruction disclosure.",
    )

    # 13. Black / truly frozen frames (scene-aware when available; raw freeze_d1 reported transparently)
    eff_freeze = true_freeze_segments if true_freeze_segments is not None else freeze_segments_d1
    if not is_live_production_render or (black_frames is None or eff_freeze is None):
        _add("13_black_and_frozen_frames", "HOLD", {"black": black_frames, "true_freeze": true_freeze_segments, "raw_freeze_d1": freeze_segments_d1}, "black==0, true_freeze==0", "Awaiting rendered MP4 motion & FFmpeg inspection.")
    elif black_frames == 0 and eff_freeze == 0:
        _add("13_black_and_frozen_frames", "PASS", {"black": 0, "true_freeze": eff_freeze, "raw_freeze_d1": freeze_segments_d1}, "black==0, true_freeze==0", "Zero black frames and zero truly frozen segments (scene-aware check).")
    else:
        _add("13_black_and_frozen_frames", "FAIL", {"black": black_frames, "true_freeze": eff_freeze, "raw_freeze_d1": freeze_segments_d1}, "black==0, true_freeze==0", "Detected black or genuinely frozen segments in rendered MP4.")

    # 14. A/V sync (single MAX_AV_DRIFT_SEC threshold)
    if not is_live_production_render or av_drift_sec is None:
        _add("14_av_sync", "HOLD", av_drift_sec, f"<= {max_av_drift_sec:.2f}s drift", "Awaiting FFprobe A/V stream check.")
    elif av_drift_sec <= max_av_drift_sec:
        _add("14_av_sync", "PASS", av_drift_sec, f"<= {max_av_drift_sec:.2f}s drift", f"Measured drift={av_drift_sec:.4f}s.")
    else:
        _add("14_av_sync", "FAIL", av_drift_sec, f"<= {max_av_drift_sec:.2f}s drift", f"Measured drift={av_drift_sec:.4f}s exceeds {max_av_drift_sec:.2f}s.")

    pass_c = sum(1 for g in gates if g["status"] == "PASS")
    hold_c = sum(1 for g in gates if g["status"] == "HOLD")
    fail_c = sum(1 for g in gates if g["status"] == "FAIL")
    overall = "FAIL" if fail_c > 0 else ("HOLD" if hold_c > 0 else "PASS")

    return {
        "episode_id": episode_id,
        "overall_status": overall,
        "passed_count": pass_c,
        "hold_count": hold_c,
        "fail_count": fail_c,
        "total_gates": len(gates),
        "unique_treatments": unique_treatments,
        "unique_motions": sorted({s.motion_profile for s in shots}),
        "gates": gates,
    }
