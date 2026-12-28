"""Narration-first Beat Analyzer & Visual-Memory-Aware Scene Planner."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..visual_memory import TreatmentSignature, VisualMemoryLedger
from .niche_profiles import NicheProfile, get_niche_profile


_ARCHETYPE_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    (
        "geographic_theater",
        ("peninsula", "sea of", "ocean", "current", "map", "border", "coast", "river", "bosphorus", "golden horn", "inlet", "island", "strait"),
    ),
    (
        "architectural_cutaway",
        ("wall", "moat", "parapet", "tower", "cannon", "fortress", "bridge", "dome", "cross-section", "engine", "mechanism", "cutaway"),
    ),
    (
        "archival_document",
        ("letter", "decree", "treaty", "manuscript", "ledger", "record", "archive", "telegram", "diary", "witness", "newspaper"),
    ),
    (
        "scientific_diagram",
        ("orbit", "planet", "radiation", "pressure", "molecule", "atom", "gravity", "spectrum", "temperature", "velocity", "depth"),
    ),
    (
        "kinetic_thesis",
        ("not simply", "this is the story", "thesis", "fifty-three", "permanently rewired", "came down to", "question is", "turning point"),
    ),
]


def infer_archetype_from_narration(text: str, niche: NicheProfile, fallback_index: int = 0) -> str:
    low = (text or "").lower()
    best_arch = None
    best_hits = 0
    for arch, kws in _ARCHETYPE_KEYWORDS:
        hits = sum(1 for kw in kws if kw in low)
        if hits > best_hits:
            best_hits = hits
            best_arch = arch
    if best_arch:
        return best_arch
    prefs = niche.preferred_archetypes
    return prefs[fallback_index % len(prefs)]


def split_narration_into_beats(text: str, start_sec: float, duration_sec: float, *, max_words_per_beat: int = 12) -> list[dict[str, Any]]:
    """Split scene narration into contiguous, word-proportional caption beats covering [start_sec, start_sec + duration_sec]."""
    words = text.split()
    if not words:
        return [{"beat_index": 0, "text": "", "start_sec": round(start_sec, 3), "end_sec": round(start_sec + duration_sec, 3)}]

    # Group words preserving sentence boundaries where natural
    chunks: list[str] = []
    cur: list[str] = []
    for w in words:
        cur.append(w)
        ends_sent = w.endswith((".", "!", "?", "—", ":"))
        if len(cur) >= max_words_per_beat or (ends_sent and len(cur) >= 5):
            chunks.append(" ".join(cur))
            cur = []
    if cur:
        if chunks and len(cur) <= 3:
            chunks[-1] = chunks[-1] + " " + " ".join(cur)
        else:
            chunks.append(" ".join(cur))

    total_words = sum(len(c.split()) for c in chunks)
    cursor = start_sec
    beats: list[dict[str, Any]] = []
    for idx, ch in enumerate(chunks):
        wc = len(ch.split())
        if idx == len(chunks) - 1:
            end_t = start_sec + duration_sec
        else:
            end_t = cursor + duration_sec * (wc / total_words)
        beats.append(
            {
                "beat_index": idx,
                "text": ch,
                "word_count": wc,
                "start_sec": round(cursor, 3),
                "end_sec": round(end_t, 3),
            }
        )
        cursor = end_t
    return beats


def extract_key_numbers(text: str) -> list[str]:
    return re.findall(r"\b(?:[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?|fourteen fifty-three|fifty-three|twenty-two|eight thousand|sixty-foot|forty-foot)\b", text, flags=re.IGNORECASE)


@dataclass
class PlannedScene:
    scene_id: str
    narration_text: str
    start_sec: float
    duration_sec: float
    archetype: str
    treatment: TreatmentSignature
    evidence_badge: str
    beats: list[dict[str, Any]] = field(default_factory=list)
    key_numbers: list[str] = field(default_factory=list)
    memory_meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "narration_text": self.narration_text,
            "start_sec": round(self.start_sec, 3),
            "duration_sec": round(self.duration_sec, 3),
            "end_sec": round(self.start_sec + self.duration_sec, 3),
            "archetype": self.archetype,
            "treatment": self.treatment.to_dict(),
            "evidence_badge": self.evidence_badge,
            "beats": self.beats,
            "key_numbers": self.key_numbers,
            "memory_meta": self.memory_meta,
        }


def plan_documentary(
    *,
    video_id: str,
    title: str,
    niche_id: str,
    scenes_input: list[dict[str, Any]],
    ledger: VisualMemoryLedger,
    asset_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Build a narration-first, Visual-Memory-aware scene manifest compatible with Remotion & FFmpeg."""
    niche = get_niche_profile(niche_id)
    used_treatments: list[TreatmentSignature] = []
    planned: list[PlannedScene] = []
    t_cursor = 0.0

    for idx, sc in enumerate(scenes_input):
        sid = str(sc["scene_id"])
        text = str(sc["text"]).strip()
        dur = float(sc["duration_sec"])
        arch = sc.get("archetype") or infer_archetype_from_narration(text, niche, fallback_index=idx)
        badge = str(sc.get("badge") or f"{niche.badge_prefix} · SYNTHETIC VISUAL")
        treatment, meta = ledger.select_treatment(
            arch,
            within_video_used=used_treatments,
            editorial_required=bool(sc.get("editorial_required", True)),
            seed_offset=idx,
        )
        used_treatments.append(treatment)
        beats = split_narration_into_beats(text, t_cursor, dur)
        planned.append(
            PlannedScene(
                scene_id=sid,
                narration_text=text,
                start_sec=t_cursor,
                duration_sec=dur,
                archetype=arch,
                treatment=treatment,
                evidence_badge=badge,
                beats=beats,
                key_numbers=extract_key_numbers(text),
                memory_meta=meta,
            )
        )
        t_cursor += dur

    within_audit = ledger.audit_within_video(used_treatments)
    cross_audit = ledger.audit_cross_video(used_treatments, asset_ids=asset_ids)

    return {
        "schema": "uim.beta_scene_manifest.v1",
        "video_id": video_id,
        "title": title,
        "niche": niche.niche_id,
        "niche_display_name": niche.display_name,
        "palette": {
            "bg": niche.bg_hex,
            "accent": niche.accent_hex,
            "secondary": niche.secondary_hex,
            "text": niche.text_hex,
        },
        "total_duration_sec": round(t_cursor, 3),
        "scenes": [p.to_dict() for p in planned],
        "visual_memory": {
            "within_video": within_audit,
            "cross_video": cross_audit,
        },
    }
