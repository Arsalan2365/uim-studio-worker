"""Phase 3.10 Semantic Beat Graph.

Transforms chapter narration and verified evidence records into a structured,
topic-independent graph of semantic beats.

Strict grounding rules:
  - Extracts ONLY subjects, actions, dates, quantities, relationships, and
    cause/effect cues supported by narration text or evidence records.
  - NEVER invents physical events, coordinates, or measurements that are absent.
  - Falls back honestly to `action_category='narrative'` with lowered confidence
    and explicit uncertainty notes when semantic cues are sparse.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any

# Action classification patterns (universal across science, history, engineering, space, etc.)
_ACTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("border_change", re.compile(r"\b(border|boundary|frontier|annex\w*|expand\w*\s+territory|territor\w*\s+shift|empire\s+grew|receded|ceded)\b", re.I)),
    ("trajectory", re.compile(r"\b(orbit\w*|trajector\w*|launch\w*|flyby|probe|spacecraft|slingshot|aphelion|perihelion|km\s+from|million\s+km|light[- ]years?)\b", re.I)),
    ("movement", re.compile(r"\b(march\w*|advanc\w*|retreat\w*|voyage\w*|sail\w*|migrat\w*|cross\w*|route|corridor|expedition|fleet|army|troops|caravan|journey\w*)\b", re.I)),
    ("mechanism", re.compile(r"\b(gear\w*|piston\w*|valve\w*|shaft\w*|lever\w*|turbine\w*|engine|rotor|mesh\w*|rotat\w*|torque|assembly|mechanism|cutaway|wheel\w*|axle|spring)\b", re.I)),
    ("process", re.compile(r"\b(process|react\w*|synthesiz\w*|transform\w*|convert\w*|cycle|photosynthes\w*|decay|fus\w*|fission|circuit|signal|flow\w*|stage\s+\d|step\s+\d|mechanism of)\b", re.I)),
    ("comparison", re.compile(r"\b(compar\w*|versus|vs\.?|unlike|whereas|twice\s+as|three\s+times|larger\s+than|smaller\s+than|before\s+and\s+after|contrast\w*|more\s+than|less\s+than)\b", re.I)),
    ("discovery", re.compile(r"\b(discover\w*|uncover\w*|excavat\w*|recover\w*|archive\w*|manuscript|wreck|artifact|found\s+in|identif\w*|reveal\w*|document\w*)\b", re.I)),
    ("numerical", re.compile(r"\b(\d+(?:[.,]\d+)?\s*(?:%|percent|km|m|mm|cm|kg|g|tons?|years?|days?|hours?|seconds?|million|billion|thousand|hz|ghz|mhz|watts?|degrees?|°C|°F|au|light[- ]years?))\b", re.I)),
    ("chronology", re.compile(r"\b(in\s+\d{3,4}|by\s+\d{3,4}|\d{1,4}\s*(?:BCE|BC|CE|AD)|century|decade|timeline|meanwhile|eventually|thereafter)\b", re.I)),
]

_DATE_RE = re.compile(
    r"\b(\d{1,4}(?:\s*[–-]\s*\d{1,4})?\s*(?:BCE|BC|CE|AD)|(?:1[0-9]{3}|20[0-2][0-9]))\b",
    re.I,
)

_QUANTITY_RE = re.compile(
    r"(?P<raw>(?P<value>\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?P<unit>%|percent|km/s|km/h|m/s|km|mm|cm|m|kg|g|tons?|million|billion|thousand|years?|days?|hours?|seconds?|sec|rpm|hz|ghz|mhz|watts?|kw|mw|degrees?|°C|°F|AU|light[- ]years?|teeth|gears|units?|times))",
    re.I,
)

_SPATIAL_RE = re.compile(
    r"\b(from\s+[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?\s+to\s+[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?|across\s+the\s+[A-Z][a-zA-Z]+|inside\s+the\s+[a-zA-Z]+|between\s+[A-Z][a-zA-Z]+\s+and\s+[A-Z][a-zA-Z]+|beneath\s+the\s+[a-zA-Z]+|north\s+of|south\s+of|east\s+of|west\s+of)\b"
)

_CAUSE_EFFECT_RE = re.compile(
    r"(?P<cause>[^.;!?]{10,80}?)\s+(?:because|therefore|consequently|as\s+a\s+result|led\s+to|caused|triggered|enabled|forced)\s+(?P<effect>[^.;!?]{8,90})",
    re.I,
)

_PROPER_PHRASE_RE = re.compile(r"\b([A-Z][a-zA-Z0-9-]+(?:\s+[A-Z][a-zA-Z0-9-]+){0,2})\b")

_IGNORE_SUBJECTS = frozenset({
    "The", "This", "That", "These", "Those", "When", "While", "After", "Before",
    "During", "However", "Instead", "Eventually", "Meanwhile", "Inside", "Across",
    "Between", "In", "On", "At", "By", "For", "From", "With", "Without", "Yet",
})


@dataclass
class SemanticBeat:
    beat_id: str
    chapter_id: str
    beat_index: int
    text: str
    duration_sec: float
    subject: str | None = None
    action: str | None = None
    action_category: str = "narrative"
    object_affected: str | None = None
    spatial_relation: str | None = None
    time_date: str | None = None
    quantity: dict[str, Any] | None = None
    cause_effect: dict[str, str] | None = None
    narrative_purpose: str = "explain"
    visual_concept: str = "archival_context"
    evidence_refs: list[str] = field(default_factory=list)
    is_reconstruction: bool = False
    confidence: float = 0.4
    uncertainty_notes: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _split_narration_into_beats(text: str, target_duration_sec: float) -> list[tuple[str, float]]:
    """Split chapter narration into clean sentence beats with proportional durations."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", clean) if p.strip()]
    if not parts:
        parts = [clean]
    word_counts = [max(1, len(p.split())) for p in parts]
    total_words = sum(word_counts)
    total_dur = max(1.0, float(target_duration_sec))
    out: list[tuple[str, float]] = []
    for p, wc in zip(parts, word_counts):
        dur = max(1.5, total_dur * (wc / total_words))
        out.append((p, round(dur, 3)))
    return out


def _classify_action(text: str) -> tuple[str, str | None]:
    for category, pat in _ACTION_PATTERNS:
        m = pat.search(text)
        if m:
            return category, m.group(0).strip()
    return "narrative", None


def _extract_subject(text: str, fallback_title: str = "") -> str | None:
    for m in _PROPER_PHRASE_RE.finditer(text):
        cand = m.group(1).strip()
        first = cand.split()[0]
        if first in _IGNORE_SUBJECTS or len(cand) < 3:
            continue
        return cand
    if fallback_title.strip():
        return fallback_title.strip()
    return None


def _extract_quantity(text: str) -> dict[str, Any] | None:
    m = _QUANTITY_RE.search(text)
    if not m:
        return None
    val_str = m.group("value").replace(",", "")
    try:
        val = float(val_str)
    except ValueError:
        return None
    return {
        "raw": m.group("raw").strip(),
        "value": val,
        "unit": m.group("unit").strip(),
    }


def _extract_cause_effect(text: str) -> dict[str, str] | None:
    m = _CAUSE_EFFECT_RE.search(text)
    if not m:
        return None
    return {
        "cause": m.group("cause").strip(),
        "effect": m.group("effect").strip(),
    }


def _infer_narrative_purpose(index: int, total: int, action_category: str) -> str:
    if index == 0:
        return "establish"
    if index == total - 1 and total >= 3:
        return "conclude"
    mapping = {
        "discovery": "reveal",
        "comparison": "compare",
        "numerical": "quantify",
        "border_change": "escalate",
        "movement": "escalate",
        "trajectory": "explain",
        "mechanism": "explain",
        "process": "explain",
        "chronology": "establish",
    }
    return mapping.get(action_category, "explain")


def _match_evidence_refs(text: str, evidence: list[dict[str, Any]]) -> list[str]:
    if not evidence:
        return []
    tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", text)}
    matched: list[str] = []
    for ev in evidence:
        ev_text = f"{ev.get('title', '')} {ev.get('excerpt', '')} {ev.get('summary', '')}".lower()
        ev_tokens = set(re.findall(r"[a-z0-9]{4,}", ev_text))
        overlap = len(tokens & ev_tokens)
        if overlap >= 2:
            ref = str(ev.get("url") or ev.get("id") or ev.get("title") or "")
            if ref and ref not in matched:
                matched.append(ref)
    return matched


def _visual_concept_for(category: str) -> str:
    return {
        "movement": "route_progression",
        "border_change": "territory_transition",
        "mechanism": "mechanical_cutaway",
        "trajectory": "orbital_trajectory",
        "process": "system_diagram",
        "discovery": "archival_investigation",
        "comparison": "split_comparison",
        "numerical": "quantitative_scale",
        "chronology": "timeline_sequence",
        "narrative": "archival_context",
    }.get(category, "archival_context")


def extract_semantic_beat(
    *,
    beat_id: str,
    chapter_id: str,
    beat_index: int,
    total_beats: int,
    text: str,
    duration_sec: float,
    evidence: list[dict[str, Any]] | None = None,
    fallback_subject: str = "",
    structured_hint: dict[str, Any] | None = None,
) -> SemanticBeat:
    """Build one evidence-grounded SemanticBeat without inventing absent facts."""
    ev_list = list(evidence or [])
    hint = dict(structured_hint or {})

    action_cat, action_phrase = _classify_action(text)
    if hint.get("action_category"):
        action_cat = str(hint["action_category"])

    subject = str(hint["subject"]) if hint.get("subject") else _extract_subject(text, fallback_title=fallback_subject)
    spatial_m = _SPATIAL_RE.search(text)
    spatial_rel = str(hint["spatial_relation"]) if hint.get("spatial_relation") else (spatial_m.group(0).strip() if spatial_m else None)
    date_m = _DATE_RE.search(text)
    time_date = str(hint["time_date"]) if hint.get("time_date") else (date_m.group(1).strip() if date_m else None)
    quantity = hint.get("quantity") if isinstance(hint.get("quantity"), dict) else _extract_quantity(text)
    cause_effect = hint.get("cause_effect") if isinstance(hint.get("cause_effect"), dict) else _extract_cause_effect(text)
    object_affected = str(hint["object_affected"]) if hint.get("object_affected") else None

    refs = list(dict.fromkeys(list(hint.get("evidence_refs") or []) + _match_evidence_refs(text, ev_list)))
    uncertainty: list[str] = []

    if not refs:
        uncertainty.append("no_direct_evidence_match")
    if action_cat == "narrative":
        uncertainty.append("generic_narration_fallback")
    if action_cat == "movement" and not hint.get("waypoints"):
        uncertainty.append("route_coordinates_absent")
    if action_cat == "border_change" and not (hint.get("before_polygon") and hint.get("after_polygon")):
        uncertainty.append("boundary_geometry_absent")
    if action_cat == "mechanism":
        uncertainty.append("mechanical_motion_requires_reconstruction_disclosure")

    # Grounded confidence score: never inflate when evidence or structure is missing
    conf = 0.25
    if subject:
        conf += 0.15
    if action_cat != "narrative":
        conf += 0.15
    if refs:
        conf += 0.25
    if time_date or quantity or spatial_rel or cause_effect:
        conf += 0.15
    if not refs:
        conf = min(conf, 0.55)
    conf = round(max(0.1, min(0.95, conf)), 3)

    is_recon = bool(hint.get("is_reconstruction", action_cat in {"mechanism", "process", "trajectory"}))

    meta: dict[str, Any] = {}
    for k in (
        "waypoints", "route_label", "map_bounds", "before_polygon", "after_polygon",
        "components", "nodes", "edges", "timeline_events", "compare_items",
        "scale_items", "focus_point", "is_recurring_motif", "narrative_justification",
        "asset_id",
    ):
        if k in hint:
            meta[k] = hint[k]

    return SemanticBeat(
        beat_id=beat_id,
        chapter_id=chapter_id,
        beat_index=beat_index,
        text=text,
        duration_sec=duration_sec,
        subject=subject,
        action=action_phrase,
        action_category=action_cat,
        object_affected=object_affected,
        spatial_relation=spatial_rel,
        time_date=time_date,
        quantity=quantity,
        cause_effect=cause_effect,
        narrative_purpose=_infer_narrative_purpose(beat_index, total_beats, action_cat),
        visual_concept=_visual_concept_for(action_cat),
        evidence_refs=refs,
        is_reconstruction=is_recon,
        confidence=conf,
        uncertainty_notes=uncertainty,
        metadata=meta,
    )


def build_semantic_beat_graph(
    *,
    topic: str,
    category: str,
    chapters: list[dict[str, Any]],
    evidence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a complete JSON-serializable Semantic Beat Graph for an episode."""
    ev_list = list(evidence or [])
    beats: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []
    prev_id: str | None = None

    for ch in chapters:
        ch_id = str(ch.get("chapter_id") or "c01")
        ch_title = str(ch.get("title") or topic)
        ch_dur = float(ch.get("duration_sec") or 30.0)
        ch_hints = ch.get("semantic_hints") or []

        if isinstance(ch.get("beats"), list) and ch["beats"]:
            raw_beats = [
                (str(b.get("text") or ""), float(b.get("duration_sec") or max(2.0, ch_dur / len(ch["beats"]))), b)
                for b in ch["beats"]
            ]
        else:
            split = _split_narration_into_beats(str(ch.get("narration") or ""), ch_dur)
            raw_beats = [
                (t, d, (ch_hints[i] if i < len(ch_hints) and isinstance(ch_hints[i], dict) else {}))
                for i, (t, d) in enumerate(split)
            ]

        total = len(raw_beats)
        for idx, (text, dur, hint) in enumerate(raw_beats):
            bid = f"{ch_id}_b{idx + 1:02d}"
            sb = extract_semantic_beat(
                beat_id=bid,
                chapter_id=ch_id,
                beat_index=idx,
                total_beats=total,
                text=text,
                duration_sec=dur,
                evidence=ev_list,
                fallback_subject=ch_title,
                structured_hint=hint,
            )
            beats.append(sb.to_dict())
            if prev_id is not None:
                rel = "cause_effect" if sb.cause_effect else ("chronological" if sb.time_date else "sequence")
                edges.append({"from": prev_id, "to": bid, "relation": rel})
            prev_id = bid

    return {
        "schema": "phase310_semantic_beat_graph_v1",
        "topic": topic,
        "category": category,
        "beat_count": len(beats),
        "evidence_count": len(ev_list),
        "beats": beats,
        "edges": edges,
    }
