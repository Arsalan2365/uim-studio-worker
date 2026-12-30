"""Phase 3.14 — Production-Ready Documentary Scene Planner.

Connects existing Phase 3.10 semantic beat/action planners, Phase 3.11 cinematic
style profiles, Phase 3.12 Three.js scene IDs, and Phase 3.13.1 visual
intelligence preflight gates to emit complete, executable scene-level
documentary plans.

Zero Gemini API calls, zero TTS quota consumption, zero external dependencies,
and zero mutation of input episode plans.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import re
from typing import Any

from uim_engine_v2.cinematic.style_director import select_cinematic_style
from uim_engine_v2.visual_intelligence.preflight_gates import evaluate_plan_preflight
from uim_engine_v2.visual_intelligence.semantic_beat_graph import build_semantic_beat_graph
from uim_engine_v2.visual_intelligence.visual_action_planner import plan_visual_action

# Visual technique families required by Phase 3.14
VISUAL_TECHNIQUES: tuple[str, ...] = (
    "archival_footage",
    "map",
    "editorial_2d",
    "typography",
    "physical_simulation",
    "scene_3d",
)

# Exact scene IDs supported by Phase 3.12 Three.js POC (threejs_poc/render_poc.py)
PHASE312_THREEJS_SCENES: frozenset[str] = frozenset({
    "history",
    "space",
    "engineering",
    "science",
    "mystery",
})

# Story-beat lexical cues for selecting visual technique beyond fixed templates
_MAP_CUES_RE = re.compile(
    r"\b(island|sea|ocean|aegean|mediterranean|continent|route|map|coast|harbor|border|"
    r"territory|corridor|voyage|expedition|sail|launch\s+site|latitude|longitude|"
    r"strait|canal|isthmus|chokepoint|empire|mountain|andes|river|valley|basin|peninsula|"
    r"archipelago|shipping\s+lane|trade\s+route|frontier|region|"
    r"from\s+\w+\s+to\s+\w+|north\s+of|south\s+of|east\s+of|west\s+of|earth|jupiter|saturn)\b",
    re.I,
)
_SIMULATION_CUES_RE = re.compile(
    r"\b(wave|signal|frequency|radiation|infrared|spectrum|gravity|gravitational|slingshot|orbit|"
    r"trajectory|eclipse|cycle|heat|thermal|flux|interference|photon|magnetic|plasma|"
    r"velocity|acceleration|pulse|heartbeat|sound|resonance|solar\s+wind|"
    r"fluid|hydraulic|water\s+level|pressure|chamber|valve|lock|neutron|black\s+hole|"
    r"supernova|collapse|density|protein|ribosome|mrna|rna|dna|immune|antibody|cell|"
    r"vaccine|laser|wavelength|lithography|euv|ultraviolet|wafer|silicon|transistor)\b",
    re.I,
)
_THREE_D_CUES_RE = re.compile(
    r"\b(gear|mechanism|bronze|disc|plate|probe|spacecraft|telescope|mirror|shield|"
    r"column|temple|shipwreck|hull|architecture|stone|wheel|axle|tooth|teeth|"
    r"dial|pointer|needle|cleanroom|instrument|device|artifact|monument|wall|tower|"
    r"sluice|gate|turbine|chamber|photomask|lens|optical|engine|machine)\b",
    re.I,
)
_ARCHIVAL_CUES_RE = re.compile(
    r"\b(photograph|photo|archive|archival|manuscript|inscription|ledger|catalog|"
    r"document|letter|newspaper|museum|excavat|diver|recovered|recording|audio|"
    r"testimony|footage|blueprint|journal|chronicle|treaty|dispatch|report)\b",
    re.I,
)
_EDITORIAL_2D_CUES_RE = re.compile(
    r"\b(economy|economic|financial|currency|crisis|contagion|debt|inflation|market|bank|"
    r"reserve|capital|incentive|trade|policy|cascade|triggered|caused|because|consequence|"
    r"biography|born|career|legacy|algorithm|notes|published|vision|mathematician|pioneer|"
    r"compare|comparison|contrast|versus|unlike|timeline|era|reform|system|flow|supply|demand)\b",
    re.I,
)
_TYPOGRAPHY_CUES_RE = re.compile(
    r"\b(question|paradox|remember|message|legacy|promise|century|million|billion|"
    r"thousand|percent|%\b|years?\s+later|for\s+the\s+first\s+time)\b",
    re.I,
)
_NON_GEO_MICRO_RE = re.compile(
    r"\b(mrna|rna|dna|ribosome|protein|vaccine|immune|antibody|cell|molecule|enzyme|codon|nanometer|2nm|lithography|wafer)\b",
    re.I,
)

# Composition & shot-size cycles for dynamic rhythm when diversifying adjacent beats
_COMPOSITION_BY_TECHNIQUE: dict[str, tuple[str, ...]] = {
    "archival_footage": ("flat_lay_archival", "rule_of_thirds", "centered_subject", "foreground_frame"),
    "map": ("orthographic_focus", "leading_lines", "regional_anchor", "diagonal_route"),
    "editorial_2d": ("split_comparison", "grid_evidence", "asymmetric_callout", "timeline_rail"),
    "typography": ("clean_negative_space", "lower_third_thesis", "centered_minimal"),
    "physical_simulation": ("depth_layered_field", "diagonal_flow", "radial_origin", "rule_of_thirds"),
    "scene_3d": ("three_quarter_hero", "macro_detail_frame", "leading_lines", "rule_of_thirds"),
}

_SHOT_SIZE_BY_TECHNIQUE: dict[str, tuple[str, ...]] = {
    "archival_footage": ("medium", "closeup", "medium_wide"),
    "map": ("wide", "establishing", "medium_wide"),
    "editorial_2d": ("medium", "medium_wide", "wide"),
    "typography": ("medium", "wide"),
    "physical_simulation": ("wide", "medium_wide", "closeup"),
    "scene_3d": ("establishing", "macro", "medium_wide", "closeup"),
}

_TRANSITION_RULES: dict[str, str] = {
    "archival_footage": "dissolve",
    "map": "smooth_pan_wipe",
    "editorial_2d": "cut",
    "typography": "fade_through_dark",
    "physical_simulation": "match_cut",
    "scene_3d": "match_cut",
}

_TREATMENT_BY_TECHNIQUE: dict[str, tuple[str, ...]] = {
    "archival_footage": ("archival_hero_image", "document_examination", "full_frame_archival"),
    "map": ("map_route_overlay", "map_focus", "contextual_wipe"),
    "editorial_2d": ("annotated_evidence", "split_screen_compare", "timeline_construction", "diagram_assembly"),
    "typography": ("stat_card", "quote_card", "kinetic_thesis"),
    "physical_simulation": ("layered_parallax", "diagram_assembly", "subject_spotlight"),
    "scene_3d": ("detail_closeup_crop", "hero_establishing", "subject_spotlight"),
}

_MOTION_FALLBACK_BY_TECHNIQUE: dict[str, tuple[str, ...]] = {
    "scene_3d": ("macro_orbit_push", "slow_dolly_in", "lateral_parallax_track", "crane_reveal_tilt"),
    "archival_footage": ("archival_inspect_push", "lateral_document_pan", "tilt_detail_reveal"),
    "physical_simulation": ("orbital_arc", "field_flow_sweep", "harmonic_orbit_track"),
    "map": ("follow_route_pan", "boundary_reveal_zoom", "regional_track_push"),
    "editorial_2d": ("progressive_reveal_pan", "split_wipe_compare", "timeline_track_right"),
    "typography": ("counter_scale_push", "subtle_hold_drift"),
}

_MEANINGFUL_MOTION_MAP: dict[tuple[str, str], tuple[str, str]] = {
    ("map", "movement"): ("follow_route_pan", "Track narrative movement along the geographic corridor."),
    ("map", "border_change"): ("boundary_reveal_zoom", "Zoom into the shifting boundary region as narration names it."),
    ("map", "trajectory"): ("orbital_track_pan", "Follow the plotted trajectory path from origin to destination."),
    ("physical_simulation", "trajectory"): ("orbital_arc", "Track the physical body along its curved orbital path."),
    ("physical_simulation", "process"): ("field_flow_sweep", "Sweep across the simulation field as energy or signal propagates."),
    ("physical_simulation", "mechanism"): ("harmonic_orbit_track", "Follow coupled motion phases as components interact."),
    ("scene_3d", "mechanism"): ("macro_orbit_push", "Orbit and push into interlocking mechanical components."),
    ("scene_3d", "discovery"): ("slow_dolly_in", "Dolly inward to reveal the physical artifact in spatial context."),
    ("scene_3d", "trajectory"): ("orbital_arc", "Arc around the 3D craft/planet across the terminator."),
    ("archival_footage", "discovery"): ("archival_inspect_push", "Push steadily toward the focal historical detail referenced in narration."),
    ("archival_footage", "chronology"): ("pan_across_timeline", "Pan laterally across dated archival evidence."),
    ("editorial_2d", "comparison"): ("split_wipe_compare", "Wipe cleanly between the two compared subjects or eras."),
    ("editorial_2d", "chronology"): ("timeline_track_right", "Advance left-to-right along the chronological sequence."),
    ("editorial_2d", "process"): ("progressive_reveal_pan", "Pan across each functional stage as it is explained."),
    ("typography", "numerical"): ("counter_scale_push", "Subtle forward push reinforcing the scale of the narrated figure."),
}


def _map_phase312_scene(category: str, text: str) -> str | None:
    cat = (category or "").strip().lower()
    if cat in PHASE312_THREEJS_SCENES:
        return cat
    if any(k in cat for k in ("space", "astro", "cosmos", "planet", "orbit")):
        return "space"
    if any(k in cat for k in ("eng", "mech", "tech", "machine", "hardware")):
        return "engineering"
    if any(k in cat for k in ("sci", "phys", "chem", "bio", "opt", "quantum")):
        return "science"
    if any(k in cat for k in ("myst", "biog", "crime", "invest", "noir")):
        return "mystery"
    tl = text.lower()
    if any(k in tl for k in ("planet", "orbit", "spacecraft", "voyager", "jwst", "galaxy", "star")):
        return "space"
    if any(k in tl for k in ("gear", "mechanism", "rotor", "valve", "shaft", "turbine", "disc")):
        return "engineering"
    if any(k in tl for k in ("wave", "spectrum", "infrared", "radiation", "interference", "physics")):
        return "science"
    if any(k in tl for k in ("clue", "mystery", "unknown", "puzzle", "cipher", "secret")):
        return "mystery"
    return "history"


def _pick_non_repeating(candidates: tuple[str, ...], prev_value: str, idx: int) -> str:
    if not candidates:
        return ""
    # Prefer the beat-indexed candidate unless it duplicates the previous shot
    start = idx % len(candidates)
    for offset in range(len(candidates)):
        cand = candidates[(start + offset) % len(candidates)]
        if cand != prev_value:
            return cand
    return candidates[start]


def _select_visual_technique(
    beat: dict[str, Any],
    action: dict[str, Any],
    *,
    category: str,
    prev_technique: str,
    typography_count: int,
    max_typography_allowed: int,
    has_chapter_asset: bool,
    beat_index: int,
    technique_counts: dict[str, int] | None = None,
) -> tuple[str, str]:
    """Choose visual technique strictly from story-beat meaning, domain relevance, and anti-collapse diversity."""
    text = str(beat.get("text") or "")
    geo_text = re.sub(r"\bsea\s+level\b", "", text, flags=re.I)
    act_cat = str(beat.get("action_category") or "narrative")
    act_type = str(action.get("action_type") or "")
    cat_low = (category or "").strip().lower()
    counts = technique_counts or {}

    scores: dict[str, float] = {t: 0.0 for t in VISUAL_TECHNIQUES}

    # Strict geographic gate: never assign a map without genuine geographic cues
    has_geo_cue = bool(
        act_cat in ("movement", "border_change")
        or act_type in ("map_route_animation", "boundary_transition")
        or _MAP_CUES_RE.search(geo_text)
    )
    is_micro_bio_without_geo = bool(_NON_GEO_MICRO_RE.search(text)) and not bool(
        re.search(r"\b(country|continent|border|strait|canal|ocean|island|city|route|empire)\b", geo_text, re.I)
    )
    if has_geo_cue and not is_micro_bio_without_geo:
        if act_cat in ("movement", "border_change") or act_type in ("map_route_animation", "boundary_transition"):
            scores["map"] += 3.2
        if _MAP_CUES_RE.search(geo_text):
            scores["map"] += 2.0
        if cat_low in ("geography", "history"):
            scores["map"] += 0.4
    else:
        scores["map"] = -99.0

    if act_cat in ("trajectory", "process") or act_type == "trajectory_path_animation":
        scores["physical_simulation"] += 2.8
    if _SIMULATION_CUES_RE.search(text):
        scores["physical_simulation"] += 2.3
    if cat_low in ("science", "biology", "astronomy", "technology", "physics", "engineering"):
        scores["physical_simulation"] += 0.55

    if act_cat == "mechanism" or act_type == "mechanical_cutaway_motion":
        scores["scene_3d"] += 3.2
    if _THREE_D_CUES_RE.search(text):
        scores["scene_3d"] += 2.0
    if cat_low in ("space", "engineering", "technology"):
        scores["scene_3d"] += 0.5

    if act_cat == "discovery" or act_type == "archival_examine_reconstruct":
        scores["archival_footage"] += 2.6
    if _ARCHIVAL_CUES_RE.search(text):
        scores["archival_footage"] += 1.9
    if has_chapter_asset:
        scores["archival_footage"] += 0.5
    if cat_low in ("history", "biography", "economics"):
        scores["archival_footage"] += 0.35

    if act_cat in ("comparison", "chronology") or act_type in (
        "split_before_after_compare",
        "timeline_event_build",
        "diagram_progressive_assembly",
    ):
        scores["editorial_2d"] += 2.9
    if _EDITORIAL_2D_CUES_RE.search(text):
        scores["editorial_2d"] += 2.1
    if cat_low in ("economics", "biography", "politics", "history", "biology", "technology"):
        scores["editorial_2d"] += 0.6

    if (act_cat == "numerical" or act_type == "data_counter_scale") and typography_count < max_typography_allowed:
        scores["typography"] += 2.8
    if _TYPOGRAPHY_CUES_RE.search(text) and typography_count < max_typography_allowed:
        scores["typography"] += 1.5
    if cat_low in ("economics", "biography", "history") and typography_count < max_typography_allowed:
        scores["typography"] += 0.35

    # Progressive anti-collapse diversity penalty so no domain collapses to 1 technique
    if prev_technique in scores and scores[prev_technique] > -50.0:
        scores[prev_technique] -= 2.25
    for tech, cnt in counts.items():
        if tech in scores and scores[tech] > -50.0 and cnt >= 1:
            scores[tech] -= min(4.8, 1.35 * cnt)

    # Respect genre typography budget strictly
    if typography_count >= max_typography_allowed:
        scores["typography"] = -99.0

    # Deterministic tie-breaker preferring story-relevant variety (excluding gated techniques)
    eligible = [t for t in VISUAL_TECHNIQUES if scores[t] > -50.0] or ["editorial_2d"]
    best = max(eligible, key=lambda t: (round(scores[t], 4), -((VISUAL_TECHNIQUES.index(t) - beat_index) % len(VISUAL_TECHNIQUES))))
    reason = f"Selected '{best}' from action_category='{act_cat}', action_type='{act_type}', category='{cat_low}' (score={scores[best]:.2f})."
    return best, reason


def _build_asset_requirements(
    technique: str,
    beat: dict[str, Any],
    chapter: dict[str, Any],
    threejs_scene_id: str | None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Define explicit asset requirements and distinguish real archival vs AI reconstruction."""
    ch_asset = chapter.get("asset_file")
    sec_assets = list(chapter.get("secondary_assets") or [])
    subject = str(beat.get("subject") or chapter.get("title") or "documentary subject")
    refs = list(beat.get("evidence_refs") or [])

    if technique == "archival_footage":
        return [
            {
                "role": "primary",
                "asset_class": "archival_media",
                "source_type": "archival_real",
                "is_ai_reconstruction": False,
                "required_file": ch_asset,
                "query_hint": f"{subject} archival photograph or primary artifact",
                "evidence_refs": refs,
                "license_preference": "public_domain_or_cc",
            }
        ], (str(ch_asset) if ch_asset else None)

    if technique == "map":
        return [
            {
                "role": "primary",
                "asset_class": "map_vector",
                "source_type": "verified_map",
                "is_ai_reconstruction": False,
                "required_file": None,
                "query_hint": f"Natural Earth / verified basemap covering {subject}",
                "evidence_refs": refs,
                "license_preference": "public_domain",
            }
        ], (str(sec_assets[0]) if sec_assets else (str(ch_asset) if ch_asset else None))

    if technique == "physical_simulation":
        return [
            {
                "role": "primary",
                "asset_class": "physical_simulation",
                "source_type": "procedural_simulation",
                "is_ai_reconstruction": False,
                "required_file": None,
                "query_hint": f"Procedural physical simulation model for {subject}",
                "evidence_refs": refs,
                "license_preference": "native_procedural",
            }
        ], None

    if technique == "scene_3d":
        return [
            {
                "role": "primary",
                "asset_class": "procedural_3d",
                "source_type": "ai_reconstruction",
                "is_ai_reconstruction": True,
                "threejs_scene_id": threejs_scene_id,
                "required_file": None,
                "query_hint": f"3D scene reconstruction ({threejs_scene_id}) depicting {subject}",
                "evidence_refs": refs,
                "license_preference": "native_threejs_or_phase311",
            }
        ], (str(ch_asset) if ch_asset else None)

    if technique == "typography":
        return [
            {
                "role": "primary",
                "asset_class": "typography_plate",
                "source_type": "editorial_graphic",
                "is_ai_reconstruction": False,
                "required_file": None,
                "query_hint": f"Editorial kinetic typography plate for: {beat.get('text', '')[:60]}",
                "evidence_refs": refs,
                "license_preference": "native_editorial",
            }
        ], None

    # editorial_2d
    return [
        {
            "role": "primary",
            "asset_class": "editorial_2d",
            "source_type": "editorial_graphic",
            "is_ai_reconstruction": False,
            "required_file": ch_asset,
            "query_hint": f"Annotated 2D schematic or comparison plate for {subject}",
            "evidence_refs": refs,
            "license_preference": "native_editorial",
        }
    ], (str(ch_asset) if ch_asset else None)


def _normalize_episode_chapters(episode: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read chapters and evidence cleanly from either chapters[] or legacy scenes[] episodes."""
    raw_evidence = list(episode.get("sources") or episode.get("evidence") or [])
    evidence: list[dict[str, Any]] = []
    for i, ev in enumerate(raw_evidence):
        if isinstance(ev, dict):
            evidence.append(ev)
        elif isinstance(ev, str) and ev.strip():
            evidence.append({
                "id": f"src_{i + 1:02d}",
                "title": ev.strip().split("/")[-1].replace("_", " "),
                "url": ev.strip(),
                "summary": ev.strip(),
            })
    raw_chapters = episode.get("chapters")
    if isinstance(raw_chapters, list) and raw_chapters:
        norm = []
        for i, ch in enumerate(raw_chapters):
            if not isinstance(ch, dict):
                continue
            c = dict(ch)
            c.setdefault("chapter_id", f"c{i + 1:02d}")
            c["duration_sec"] = float(c.get("duration_sec") or c.get("target_duration_sec") or 30.0)
            norm.append(c)
        return norm, evidence

    raw_scenes = episode.get("scenes")
    if isinstance(raw_scenes, list) and raw_scenes:
        norm = []
        for i, sc in enumerate(raw_scenes):
            if not isinstance(sc, dict):
                continue
            norm.append({
                "chapter_id": str(sc.get("scene_id") or f"c{i + 1:02d}"),
                "title": str(sc.get("title") or sc.get("badge") or f"Scene {i + 1}"),
                "narration": str(sc.get("narration") or sc.get("text") or ""),
                "duration_sec": float(sc.get("duration_sec") or sc.get("target_duration_sec") or 30.0),
                "asset_file": sc.get("asset_file"),
                "renderer": sc.get("archetype") or sc.get("renderer"),
            })
        return norm, evidence

    return [], evidence


def build_executable_scene_plan(
    episode: dict[str, Any],
    *,
    run_preflight: bool = True,
    creative_memory: Any | None = None,
) -> dict[str, Any]:
    """Generate a complete, executable scene-level documentary plan.

    Connects semantic beat extraction, evidence-gated visual actions, Phase 3.11
    cinematic style profiles, Phase 3.12 Three.js scene mapping, and optional
    shadow-mode Phase 3.13.1 visual intelligence preflight evaluation.
    """
    ep = copy.deepcopy(episode)
    episode_id = str(ep.get("episode_id") or "untitled_episode")
    topic = str(ep.get("title") or ep.get("topic") or episode_id)
    category = str(ep.get("category") or ep.get("genre") or ep.get("niche_id") or "history").strip().lower()

    chapters, evidence = _normalize_episode_chapters(ep)
    if not chapters:
        return {
            "schema": "uim.executable_scene_plan.v1",
            "episode_id": episode_id,
            "topic": topic,
            "category": category,
            "target_duration_sec": float(ep.get("target_duration_sec") or 0.0),
            "chapters": [],
            "coverage_summary": {"scene_count": 0, "techniques_used": {}},
            "preflight_report": None,
        }

    # Build Phase 3.10 semantic beat graph across all chapters
    beat_graph = build_semantic_beat_graph(
        topic=topic,
        category=category,
        chapters=chapters,
        evidence=evidence,
    )
    beats_by_chapter: dict[str, list[dict[str, Any]]] = {}
    for b in beat_graph.get("beats", []):
        beats_by_chapter.setdefault(str(b.get("chapter_id")), []).append(b)

    total_beats = sum(len(v) for v in beats_by_chapter.values())
    # Conservative typography ceiling (max 20% of scenes)
    max_typo = max(1, int(total_beats * 0.20))
    typography_count = 0

    prev_technique = ""
    prev_treatment = ""
    prev_shot_size = ""
    prev_composition = ""
    prev_transition = ""
    prev_motion = ""

    planned_chapters: list[dict[str, Any]] = []
    technique_counts: dict[str, int] = {}
    provenance_counts: dict[str, int] = {}
    threejs_scene_counts: dict[str, int] = {}
    global_idx = 0

    for ch in chapters:
        cid = str(ch["chapter_id"])
        ch_beats = beats_by_chapter.get(cid, [])
        ch_shots: list[dict[str, Any]] = []
        has_ch_asset = bool(ch.get("asset_file") or ch.get("secondary_assets"))

        for bi, beat in enumerate(ch_beats):
            action = plan_visual_action(beat).to_dict()
            text = str(beat.get("text") or "")
            act_cat = str(beat.get("action_category") or "narrative")

            technique, selection_reason = _select_visual_technique(
                beat,
                action,
                category=category,
                prev_technique=prev_technique,
                typography_count=typography_count,
                max_typography_allowed=max_typo,
                has_chapter_asset=has_ch_asset,
                beat_index=global_idx,
                technique_counts=technique_counts,
            )
            if technique == "typography":
                typography_count += 1

            treatment = _pick_non_repeating(_TREATMENT_BY_TECHNIQUE[technique], prev_treatment, global_idx)
            shot_size = _pick_non_repeating(_SHOT_SIZE_BY_TECHNIQUE[technique], prev_shot_size, global_idx)
            composition = _pick_non_repeating(_COMPOSITION_BY_TECHNIQUE[technique], prev_composition, global_idx)

            # Transition selection respecting pacing variety
            base_trans = _TRANSITION_RULES[technique]
            if bi == 0 and global_idx == 0:
                trans_type = "fade_in"
            elif base_trans == prev_transition:
                trans_type = "cut" if base_trans != "cut" else "dissolve"
            else:
                trans_type = base_trans

            # Phase 3.11 cinematic style compatibility
            style = select_cinematic_style(category, str(beat.get("subject") or ""), text)
            threejs_scene_id = _map_phase312_scene(category, text) if technique == "scene_3d" else None

            # Meaningful motion derived from story beat & technique (avoiding monotonous consecutive repeats)
            mapped = _MEANINGFUL_MOTION_MAP.get((technique, act_cat))
            if mapped and mapped[0] != prev_motion:
                motion_profile, motion_desc = mapped
            else:
                palette = _MOTION_FALLBACK_BY_TECHNIQUE.get(technique, (style.camera_motion,))
                motion_profile = _pick_non_repeating(palette, prev_motion, global_idx)
                motion_desc = (
                    mapped[1]
                    if mapped
                    else f"Guide viewer attention to {beat.get('subject') or 'the primary subject'} via {motion_profile}."
                )
            intentional_static = False
            static_reason = ""
            if (
                technique == "archival_footage"
                and treatment == "document_examination"
                and any(k in text.lower() for k in ("inscription", "manuscript", "ledger", "letter", "catalog"))
            ):
                motion_profile = "static"
                intentional_static = True
                static_reason = "Contemplative hold so viewer can read primary archival inscription/document."
                motion_desc = static_reason

            # Assets & evidence provenance (archival_real vs ai_reconstruction vs simulation vs graphic)
            asset_reqs, primary_asset = _build_asset_requirements(technique, beat, ch, threejs_scene_id)
            primary_req = asset_reqs[0]
            source_type = primary_req["source_type"]
            is_ai_recon = bool(primary_req["is_ai_reconstruction"])

            if is_ai_recon:
                disclosure = style.disclosure_tag
            elif source_type == "procedural_simulation":
                disclosure = "PROCEDURAL PHYSICAL VISUALIZATION"
            else:
                disclosure = ""

            # Choose concrete render backend aligned with description & technique
            if technique == "scene_3d":
                render_backend = "threejs" if threejs_scene_id in PHASE312_THREEJS_SCENES else "cinematic_cpu"
            elif technique == "physical_simulation":
                render_backend = "cinematic_cpu"
            elif technique == "map":
                render_backend = "geo_map_engine"
            elif technique == "archival_footage":
                render_backend = "archival_composite"
            else:
                render_backend = "editorial_2d_compositor"

            narrative_purpose = (
                f"{str(beat.get('narrative_purpose') or 'explain').capitalize()} "
                f"'{beat.get('subject') or ch.get('title') or topic}' via {technique} "
                f"({act_cat} beat)."
            )

            shot_id = f"{cid}_s{bi + 1:02d}"
            shot = {
                "shot_id": shot_id,
                "scene_id": shot_id,
                "chapter_id": cid,
                "beat_id": beat.get("beat_id"),
                "duration_sec": round(float(beat.get("duration_sec") or 4.0), 3),
                "visual_technique": technique,
                "selection_reason": selection_reason,
                "treatment": treatment,
                "shot_size": shot_size,
                "composition": composition,
                "motion_profile": motion_profile,
                "motion_description": motion_desc,
                "intentional_static": intentional_static,
                "static_reason": static_reason,
                "camera": {
                    "movement": motion_profile,
                    "shot_size": shot_size,
                    "focal_length_mm": style.focal_length_mm,
                    "aperture_f": style.aperture_f,
                },
                "transition": {
                    "type": trans_type,
                    "duration_sec": 0.4 if trans_type != "cut" else 0.0,
                },
                "narrative_purpose": narrative_purpose,
                "description": text,
                "primary_asset": primary_asset,
                "assets": {
                    "required": asset_reqs,
                    "has_local_primary": bool(primary_asset),
                },
                "evidence_refs": list(beat.get("evidence_refs") or []),
                "provenance": {
                    "source_type": source_type,
                    "is_ai_reconstruction": is_ai_recon,
                    "evidence_status": action.get("evidence_status"),
                    "evidence_refs": list(beat.get("evidence_refs") or []),
                    "disclosure_tag": disclosure,
                },
                "visual_action": action,
                "render_backend": render_backend,
                "renderer_compat": {
                    "phase311": {
                        "style_category": style.category,
                        "render_method": style.render_method,
                        "environment_id": style.environment_id,
                        "light_rig_id": style.light_rig_id,
                        "color_grade_id": style.color_grade_id,
                        "primary_material": style.primary_material,
                        "accent_material": style.accent_material,
                    },
                    "phase312": {
                        "threejs_supported": threejs_scene_id is not None,
                        "threejs_scene_id": threejs_scene_id,
                        "render_backend": render_backend,
                    },
                },
            }
            ch_shots.append(shot)

            technique_counts[technique] = technique_counts.get(technique, 0) + 1
            provenance_counts[source_type] = provenance_counts.get(source_type, 0) + 1
            if threejs_scene_id:
                threejs_scene_counts[threejs_scene_id] = threejs_scene_counts.get(threejs_scene_id, 0) + 1

            prev_technique = technique
            prev_treatment = treatment
            prev_shot_size = shot_size
            prev_composition = composition
            prev_transition = trans_type
            prev_motion = motion_profile
            global_idx += 1

        planned_chapters.append({
            "chapter_id": cid,
            "title": str(ch.get("title") or cid),
            "target_duration_sec": round(sum(s["duration_sec"] for s in ch_shots), 3),
            "shots": ch_shots,
        })

    total_planned_dur = round(sum(c["target_duration_sec"] for c in planned_chapters), 3)
    plan: dict[str, Any] = {
        "schema": "uim.executable_scene_plan.v1",
        "episode_id": episode_id,
        "topic": topic,
        "category": category,
        "target_duration_sec": total_planned_dur,
        "chapters": planned_chapters,
        "coverage_summary": {
            "chapter_count": len(planned_chapters),
            "scene_count": global_idx,
            "techniques_used": technique_counts,
            "techniques_distinct_count": len(technique_counts),
            "provenance_breakdown": provenance_counts,
            "phase312_threejs_scenes": threejs_scene_counts,
            "ai_reconstruction_scenes": provenance_counts.get("ai_reconstruction", 0),
            "archival_real_scenes": provenance_counts.get("archival_real", 0),
            "typography_ratio": round(typography_count / max(1, global_idx), 3),
        },
        "preflight_report": None,
    }

    # Wire Phase 3.10 continuity_planner + Phase 4 VisualBriefDirector + TransitionDirector
    from ..cinematic.transition_director import TransitionDirector, audit_episode_transitions
    from ..visual_intelligence.continuity_planner import plan_shot_continuity
    from ..visual_intelligence.visual_brief_director import VisualBriefDirector

    for ch in plan["chapters"]:
        ch_shots = ch.get("shots") or []
        actions = [s.get("visual_action") or {} for s in ch_shots]
        cont_records = plan_shot_continuity(actions, beats=beats_by_chapter.get(ch["chapter_id"], []))
        for sh, crecord in zip(ch_shots, cont_records):
            sh["continuity"] = crecord

    from ..visual_intelligence.creative_memory import audit_episode_repetition

    VisualBriefDirector(memory=creative_memory).attach_episode_briefs(plan)
    TransitionDirector().attach_episode_transitions(plan)
    plan["transition_audit"] = audit_episode_transitions(plan)
    plan["repetition_audit"] = audit_episode_repetition(plan)
    if creative_memory is not None:
        creative_memory.record_episode_plan(plan)

    if run_preflight:
        # Honest shadow-mode preflight evaluation — never alters or forces verdicts
        plan["preflight_report"] = evaluate_plan_preflight(plan)

    return plan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build Phase 3.14 executable scene-level documentary plan.")
    ap.add_argument("--episode", type=Path, required=True, help="Path to episode JSON.")
    ap.add_argument("--out", type=Path, default=None, help="Optional output JSON path.")
    args = ap.parse_args(argv)

    ep_data = json.loads(args.episode.read_text(encoding="utf-8"))
    plan = build_executable_scene_plan(ep_data, run_preflight=True)
    rendered = json.dumps(plan, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
