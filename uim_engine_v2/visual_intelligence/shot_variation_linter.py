"""Phase 3.13 — Pre-Render Shot Variation & Generic-Phrase Linter (Shadow Mode).

Clean-room native implementation inspecting shot-size runs, camera movement
repeats, composition repeats, generic filler phrases (word-boundary safe and
deduplicated per chapter-level inherited narration), duplicate visual metaphors,
repetitive treatments, and transition monotony.

Explicitly respects recurring narrative motifs, callbacks, and intentional
static/repeated beats so legitimate cinematic choices are not falsely penalized.
"""

from __future__ import annotations

from collections import Counter
import re
from typing import Any

from .slideshow_risk import normalize_plan_shots

# Word-boundary regexes prevent false positives like "thermodynamic" -> "dynamic"
GENERIC_PHRASES: tuple[str, ...] = (
    "in today's world",
    "cutting-edge",
    "state-of-the-art",
    "next-generation",
    "sleek design",
    "elegant solution",
    "a beautiful",
    "a person",
    "a professional",
    "breathtaking",
    "stunning",
    "amazing",
    "incredible",
    "vibrant",
    "seamless",
    "revolutionary",
    "innovative",
    "powerful",
    "dynamic",
    "futuristic",
)

_GENERIC_PATTERNS = tuple(
    (phrase, re.compile(rf"(?<![a-zA-Z0-9-]){re.escape(phrase)}(?![a-zA-Z0-9-])", re.IGNORECASE))
    for phrase in GENERIC_PHRASES
)


def _clamp(val: float, lo: float = 0.0, hi: float = 5.0) -> float:
    return max(lo, min(hi, float(val)))


def _verdict(score: float) -> str:
    if score < 1.5:
        return "strong"
    if score < 2.8:
        return "acceptable"
    if score < 4.0:
        return "revise"
    return "high_risk"


def _find_consecutive_runs(
    shots: list[dict[str, Any]],
    field: str,
    *,
    min_run: int = 3,
    ignore_values: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    ignores = ignore_values or {"", "unspecified", "none"}
    findings: list[dict[str, Any]] = []
    exemptions: list[str] = []
    n = len(shots)
    i = 0
    while i < n:
        val = str(shots[i].get(field) or "").strip().lower()
        if val in ignores:
            i += 1
            continue
        j = i + 1
        while j < n and str(shots[j].get(field) or "").strip().lower() == val:
            j += 1
        run_len = j - i
        if run_len >= min_run:
            group = shots[i:j]
            motif_count = sum(1 for s in group if s["is_motif"])
            if motif_count >= run_len - 1:
                exemptions.append(
                    f"Exempted {run_len} consecutive {field}='{val}' ({group[0]['shot_id']}..{group[-1]['shot_id']}) as intentional motif."
                )
            else:
                findings.append({
                    "rule": f"consecutive_{field}",
                    "value": val,
                    "run_length": run_len,
                    "shot_ids": [s["shot_id"] for s in group],
                    "reason": f"{run_len} consecutive shots share {field}='{val}' without motif justification.",
                    "suggestion": f"Break up this {run_len}-shot {field} run for stronger visual rhythm.",
                })
        i = j
    return findings, exemptions


def lint_shot_variation(plan: Any, *, genre: str | None = None) -> dict[str, Any]:
    """Run shadow-mode shot variation and generic-phrase lint against a plan."""
    detected_genre, shots, notes = normalize_plan_shots(plan)
    eff_genre = (genre or detected_genre or "default").strip().lower()

    if not shots:
        return {
            "gate": "shot_variation_linter",
            "mode": "shadow",
            "blocking": False,
            "genre": eff_genre,
            "shot_count": 0,
            "variation_score": 5.0,
            "verdict": "high_risk",
            "warnings": [],
            "exemptions": notes,
            "generic_phrase_hits": [],
            "suggestions": ["Provide a valid plan with non-empty 'chapters' or 'scenes'."],
        }

    warnings: list[dict[str, Any]] = []
    exemptions: list[str] = list(notes)
    score_acc = 0.0

    # 1. Consecutive identical shot sizes, camera movements, compositions, treatments, transitions
    for field, min_run, penalty in (
        ("shot_size", 3, 1.0),
        ("motion", 3, 0.9),
        ("composition", 3, 0.9),
        ("treatment", 3, 1.1),
        ("transition", 4, 0.7),
    ):
        found, ex = _find_consecutive_runs(shots, field, min_run=min_run)
        warnings.extend(found)
        exemptions.extend(ex)
        score_acc += len(found) * penalty

    # 2. Dominant non-motif treatment share (>= 4 shots)
    n = len(shots)
    non_motif_tr = [s["treatment"] for s in shots if not s["is_motif"] and s["treatment"] != "unspecified"]
    if n >= 4 and non_motif_tr:
        tr_counts = Counter(non_motif_tr)
        top_tr, top_c = tr_counts.most_common(1)[0]
        share = top_c / len(non_motif_tr)
        if share > 0.50:
            warnings.append({
                "rule": "dominant_treatment_share",
                "value": top_tr,
                "shot_ids": [s["shot_id"] for s in shots if s["treatment"] == top_tr and not s["is_motif"]],
                "reason": f"Treatment '{top_tr}' accounts for {top_c}/{len(non_motif_tr)} ({share:.0%}) non-motif shots.",
                "suggestion": "Diversify visual treatments (close-up, map/diagram, document scan, hero wide).",
            })
            score_acc += (share - 0.45) * 4.0

    # 3. Generic filler phrases (word-boundary safe; deduplicated per inherited chapter narration)
    generic_hits: list[dict[str, Any]] = []
    chapter_inherited_hits: dict[str, dict[str, Any]] = {}
    for s in shots:
        text = s["description"]
        if not text:
            continue
        matched: list[str] = []
        for phrase, pat in _GENERIC_PATTERNS:
            if pat.search(text):
                matched.append(phrase)
        if not matched:
            continue

        if s.get("inherited_narration"):
            cid = s["chapter_id"]
            bucket = chapter_inherited_hits.setdefault(cid, {
                "chapter_id": cid,
                "phrases": [],
                "shot_ids": [],
            })
            for ph in matched:
                if ph not in bucket["phrases"]:
                    bucket["phrases"].append(ph)
            if s["shot_id"] not in bucket["shot_ids"]:
                bucket["shot_ids"].append(s["shot_id"])
        else:
            generic_hits.append({
                "shot_id": s["shot_id"],
                "scope": "shot",
                "phrases": matched,
                "suggestion": "Replace vague praise/filler with concrete physical subjects, lighting, or action.",
            })
            warnings.append({
                "rule": "generic_phrase",
                "scope": "shot",
                "value": ", ".join(matched),
                "shot_ids": [s["shot_id"]],
                "reason": f"Generic phrase(s) detected: {', '.join(matched)}.",
                "suggestion": "Describe concrete visual entities, framing, or evidence-grounded action instead.",
            })

    for cid, bucket in chapter_inherited_hits.items():
        phrases = bucket["phrases"]
        affected_ids = bucket["shot_ids"]
        generic_hits.append({
            "shot_id": affected_ids[0],
            "chapter_id": cid,
            "scope": "chapter_narration",
            "affected_shot_ids": affected_ids,
            "phrases": phrases,
            "suggestion": "Review phrase once in chapter narration; deduplicated across synthesized treatment slots.",
        })
        warnings.append({
            "rule": "generic_phrase",
            "scope": "chapter_narration",
            "chapter_id": cid,
            "value": ", ".join(phrases),
            "shot_ids": affected_ids,
            "reason": (
                f"Generic phrase(s) in chapter '{cid}' narration: {', '.join(phrases)} "
                f"(deduplicated across {len(affected_ids)} synthesized treatment slot(s))."
            ),
            "suggestion": "Describe concrete visual entities, framing, or evidence-grounded action instead.",
        })
        if len(affected_ids) > 1:
            exemptions.append(
                f"Deduplicated inherited chapter narration hit(s) ({', '.join(phrases)}) "
                f"across {len(affected_ids)} synthesized slots in chapter '{cid}'."
            )

    if generic_hits:
        score_acc += min(2.2, len(generic_hits) * 0.55)

    # 4. Duplicate visual metaphors (non-motif)
    metaphor_map: dict[str, list[str]] = {}
    for s in shots:
        m = s["metaphor"]
        if not m:
            continue
        if s["is_motif"]:
            exemptions.append(
                f"Exempted recurring visual metaphor '{m}' on {s['shot_id']} (intentional motif)."
            )
            continue
        metaphor_map.setdefault(m, []).append(s["shot_id"])
    for m, ids in metaphor_map.items():
        if len(ids) >= 2:
            warnings.append({
                "rule": "duplicate_visual_metaphor",
                "value": m,
                "shot_ids": ids,
                "reason": f"Visual metaphor '{m}' reused across {len(ids)} non-motif shots.",
                "suggestion": "Mark intentional motif_id/is_motif=true or introduce a distinct visual metaphor.",
            })
            score_acc += 0.65

    # 5. Repeated transition monotony (single transition > 75% across >= 5 explicit transitions)
    explicit_trans = [s["transition"] for s in shots if s["transition"]]
    if len(explicit_trans) >= 5:
        tc = Counter(explicit_trans)
        top_t, top_tc = tc.most_common(1)[0]
        if (top_tc / len(explicit_trans)) > 0.75:
            # Exempt hard cuts in fast documentary styles when noted via continuity
            exemptions.append(
                f"Note: transition '{top_t}' used in {top_tc}/{len(explicit_trans)} shots (check whether deliberate pacing)."
            )
            warnings.append({
                "rule": "transition_monotony",
                "value": top_t,
                "shot_ids": [s["shot_id"] for s in shots if s["transition"] == top_t],
                "reason": f"Transition '{top_t}' dominates {top_tc}/{len(explicit_trans)} explicit transitions.",
                "suggestion": "Mix cuts with motivated dissolves, match cuts, or chapter wipes where appropriate.",
            })
            score_acc += 0.55

    final_score = _clamp(score_acc)
    suggestions = list(dict.fromkeys(w["suggestion"] for w in warnings))

    return {
        "gate": "shot_variation_linter",
        "mode": "shadow",
        "blocking": False,
        "genre": eff_genre,
        "shot_count": n,
        "variation_score": round(final_score, 2),
        "verdict": _verdict(final_score),
        "warnings": warnings,
        "exemptions": exemptions,
        "generic_phrase_hits": generic_hits,
        "suggestions": suggestions,
    }
