"""Phase 4 Universal Narration-to-Visual Brief Director (`uim.visual_brief.v1`).

Translates any documentary narration beat into a 17-field executable visual brief
strictly from narrative meaning, domain-agnostically (history, science, engineering,
space, astronomy, mystery, ocean, human/societal — zero topic hardcoding).
Enforces scene-level visual diversity and consults CreativeMemoryStore.
"""

from __future__ import annotations

import re
from typing import Any

from .creative_memory import CreativeMemoryStore

NARRATIVE_MODES = (
    "mechanism_reveal",
    "chronological_shift",
    "geographic_context",
    "comparative_contrast",
    "cause_and_effect",
    "quantitative_scale",
    "archival_evidence",
    "human_story",
    "cosmic_scale",
    "thesis_statement",
)

VISUAL_TREATMENTS = (
    "exploded_diagram",
    "timeline_progression",
    "real_geo_map",
    "comparative_split_graphic",
    "cause_effect_flow",
    "scale_comparison_graphic",
    "data_metric_chart",
    "archival_plate_composite",
    "atmospheric_scene_plate",
    "kinetic_statement",
)

_MODE_TO_TREATMENT_CANDIDATES: dict[str, tuple[str, ...]] = {
    "mechanism_reveal": ("exploded_diagram", "cause_effect_flow", "scale_comparison_graphic"),
    "chronological_shift": ("timeline_progression", "archival_plate_composite", "atmospheric_scene_plate"),
    "geographic_context": ("real_geo_map", "atmospheric_scene_plate", "scale_comparison_graphic"),
    "comparative_contrast": ("comparative_split_graphic", "data_metric_chart", "cause_effect_flow"),
    "cause_and_effect": ("cause_effect_flow", "exploded_diagram", "timeline_progression"),
    "quantitative_scale": ("data_metric_chart", "scale_comparison_graphic", "exploded_diagram"),
    "archival_evidence": ("archival_plate_composite", "atmospheric_scene_plate", "timeline_progression"),
    "human_story": ("atmospheric_scene_plate", "timeline_progression", "comparative_split_graphic"),
    "cosmic_scale": ("scale_comparison_graphic", "exploded_diagram", "atmospheric_scene_plate"),
    "thesis_statement": ("kinetic_statement", "atmospheric_scene_plate", "cause_effect_flow"),
}

_PALETTE_BY_CATEGORY: dict[str, dict[str, tuple[int, int, int]]] = {
    "history": {"bg": (18, 16, 14), "accent": (228, 178, 78), "secondary": (152, 186, 212), "ink": (244, 238, 224)},
    "science": {"bg": (12, 19, 28), "accent": (78, 206, 218), "secondary": (236, 184, 86), "ink": (238, 244, 250)},
    "engineering": {"bg": (15, 18, 24), "accent": (235, 162, 66), "secondary": (96, 186, 226), "ink": (242, 240, 232)},
    "space": {"bg": (8, 11, 22), "accent": (112, 188, 255), "secondary": (246, 194, 88), "ink": (240, 245, 255)},
    "mystery": {"bg": (14, 13, 20), "accent": (214, 152, 86), "secondary": (146, 164, 212), "ink": (240, 235, 226)},
    "human": {"bg": (20, 16, 15), "accent": (224, 150, 82), "secondary": (162, 192, 176), "ink": (246, 240, 230)},
}


def _extract_numbers_and_years(text: str) -> list[str]:
    found = re.findall(r"\b(?:\d{1,4}(?:,\d{3})*(?:\.\d+)?(?:\s?(?:%|km|mi|m|mm|cm|kg|tons?|years?|bce|bc|ad|ce|million|billion|kelvin|°c|°f|hz|nm))?)\b", text, flags=re.I)
    dedup: list[str] = []
    for item in found:
        cleaned = item.strip()
        if cleaned and cleaned not in dedup:
            dedup.append(cleaned)
    return dedup[:5]


def _extract_key_entities(text: str, fallback: str) -> list[str]:
    caps = re.findall(r"\b[A-Z][a-zA-Z0-9\-]{2,}(?:\s+[A-Z][a-zA-Z0-9\-]{2,})?\b", text)
    stop = {"The", "This", "That", "When", "Where", "While", "After", "Before", "Because", "However", "Instead", "Across", "Inside", "During", "Within"}
    out: list[str] = []
    for c in caps:
        if c not in stop and c not in out:
            out.append(c)
    if not out and fallback:
        out.append(fallback)
    return out[:4]


def classify_narrative_mode(text: str, visual_technique: str = "", category: str = "") -> str:
    low = text.lower()
    if visual_technique == "map" or any(k in low for k in ("island", "sea", "coast", "ocean", "route", "migrated", "miles", "kilometers", "continent", "region", "mountain", "valley")):
        return "geographic_context"
    if any(k in low for k in ("gear", "mechanism", "ribosome", "protein", "mirror", "shield", "circuit", "engine", "valve", "lens", "axle", "shaft", "assembly", "inside")):
        return "mechanism_reveal"
    if any(k in low for k in ("versus", "unlike", "compared", "whereas", "however", "difference", "before and after", "contrast")):
        return "comparative_contrast"
    if any(k in low for k in ("because", "triggered", "caused", "consequence", "chain reaction", "led to", "resulted", "therefore")):
        return "cause_and_effect"
    if any(k in low for k in ("orbit", "lagrange", "galaxy", "infrared", "light-year", "planet", "solar", "eclipse", "telescope")):
        return "cosmic_scale"
    if re.search(r"\b(1\d{3}|20\d{2}|\d+\s*(bce|bc|ce|ad|century|decades?))\b", low):
        return "chronological_shift"
    if len(_extract_numbers_and_years(text)) >= 2 or any(k in low for k in ("percent", "%", "million", "billion", "degrees", "temperature", "ratio")):
        return "quantitative_scale"
    if visual_technique == "archival_footage" or any(k in low for k in ("wreck", "artifact", "photograph", "fragment", "manuscript", "expedition", "discovered", "excavat")):
        return "archival_evidence"
    if any(k in low for k in ("families", "farmers", "people", "survivors", "workers", "community", "children", "migration", "village")):
        return "human_story"
    return "thesis_statement"


class VisualBriefDirector:
    """Produces 17-field `uim.visual_brief.v1` briefs with strict diversity enforcement."""

    SCHEMA = "uim.visual_brief.v1"

    def __init__(self, memory: CreativeMemoryStore | None = None) -> None:
        self.memory = memory

    def build_shot_brief(
        self,
        *,
        shot: dict[str, Any],
        topic: str,
        category: str,
        chapter_title: str,
        recent_treatments: list[str],
        has_verified_plate: bool = False,
    ) -> dict[str, Any]:
        text = str(shot.get("description") or "").strip()
        technique = str(shot.get("visual_technique") or "editorial_2d")
        mode = classify_narrative_mode(text, visual_technique=technique, category=category)
        candidates = list(_MODE_TO_TREATMENT_CANDIDATES.get(mode, ("atmospheric_scene_plate", "exploded_diagram")))

        # Enforce scene-level diversity: never allow 2 identical consecutive treatments or 3 in last 3 shots
        overused = self.memory.overused_treatments() if self.memory else set()
        prev1 = recent_treatments[-1] if recent_treatments else ""
        prev2 = recent_treatments[-2] if len(recent_treatments) >= 2 else ""

        chosen = candidates[0]
        if technique == "map":
            chosen = "real_geo_map"
        elif technique == "archival_footage" and has_verified_plate and prev1 != "archival_plate_composite":
            chosen = "archival_plate_composite"
        else:
            for cand in candidates:
                if cand == "archival_plate_composite" and not has_verified_plate:
                    continue
                if cand != prev1 and not (cand == prev2 and cand in overused):
                    chosen = cand
                    break
            else:
                for fallback in VISUAL_TREATMENTS:
                    if fallback in ("archival_plate_composite", "real_geo_map"):
                        continue
                    if fallback != prev1 and fallback != prev2:
                        chosen = fallback
                        break

        entities = _extract_key_entities(text, fallback=chapter_title or topic)
        metrics = _extract_numbers_and_years(text)
        palette = _PALETTE_BY_CATEGORY.get(category.lower(), _PALETTE_BY_CATEGORY["history"])

        # Extract concise cinematic headline (strictly separate from subtitles)
        words = [w for w in text.replace("\n", " ").split() if w]
        headline = " ".join(entities[:2]) if entities else (chapter_title or topic)
        if len(headline) > 42:
            headline = headline[:39].rstrip() + "..."
        sub_label = " · ".join(metrics[:2]) if metrics else f"{mode.replace('_', ' ').upper()}"
        if len(sub_label) > 48:
            sub_label = sub_label[:45].rstrip() + "..."

        # Structured callout nodes from narration clauses (never generic filler)
        clauses = [c.strip(" ,;.") for c in re.split(r"[,;.]|\band\b|\bwhile\b|\bwhich\b", text) if len(c.strip()) >= 10]
        callout_nodes = [c[:52] for c in clauses[:4]] or [text[:52] or topic]

        require_verified_asset = bool(chosen == "archival_plate_composite")

        return {
            "schema": self.SCHEMA,
            "shot_id": str(shot.get("shot_id") or ""),
            "topic": topic,
            "category": category,
            "narrative_mode": mode,
            "visual_treatment": chosen,
            "visual_thesis": f"Illustrate '{headline}' ({mode.replace('_', ' ')}) aligned with narration.",
            "primary_subject": entities[0] if entities else (chapter_title or topic),
            "secondary_entities": entities[1:],
            "key_metrics": metrics,
            "headline_text": headline,
            "sub_label": sub_label,
            "callout_nodes": callout_nodes,
            "palette": {k: list(v) for k, v in palette.items()},
            "camera_motion": str(shot.get("motion_profile") or "gentle_push"),
            "subtitle_safe_zone_bottom_pct": 18,
            "require_verified_asset": require_verified_asset,
            "narration_excerpt": text,
        }

    def attach_episode_briefs(self, plan: dict[str, Any]) -> dict[str, Any]:
        topic = str(plan.get("topic") or "Documentary")
        category = str(plan.get("category") or "history")
        recent: list[str] = []
        for ch in plan.get("chapters") or []:
            ch_title = str(ch.get("title") or ch.get("chapter_id") or topic)
            for sh in ch.get("shots") or []:
                has_plate = bool(sh.get("primary_asset") or (sh.get("assets") or {}).get("has_local_primary"))
                brief = self.build_shot_brief(
                    shot=sh,
                    topic=topic,
                    category=category,
                    chapter_title=ch_title,
                    recent_treatments=recent,
                    has_verified_plate=has_plate,
                )
                sh["visual_brief"] = brief
                recent.append(brief["visual_treatment"])
        return plan
