#!/usr/bin/env python3
"""Fail-closed publication gate for the canonical final QA manifest.

This validates recorded production evidence. It does not claim to prove semantic
narration-to-visual fidelity; the current QA schema lacks per-shot semantic proof.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main(path: str) -> int:
    qa_path = Path(path)
    try:
        qa = json.loads(qa_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[VISUAL-QA GATE: FAIL] missing/invalid QA JSON: {exc}", file=sys.stderr)
        return 2

    errors: list[str] = []
    if qa.get("status") != "PASS":
        errors.append(f"engine QA status={qa.get('status')!r}")

    chapters = qa.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        errors.append("chapter QA records missing")
        chapters = []

    dispatched_total = 0
    inspected_total = 0
    for chapter in chapters:
        chapter_id = chapter.get("chapter_id", "<unknown>")
        if chapter.get("status") != "PASS":
            errors.append(f"{chapter_id}: chapter status={chapter.get('status')!r}")

        dispatch = chapter.get("dispatch_log") or []
        dispatched_total += len(dispatch)
        critic = chapter.get("visual_critic") or {}
        inspected = int(critic.get("shots_inspected", 0) or 0)
        inspected_total += inspected
        if not critic.get("enabled"):
            errors.append(f"{chapter_id}: visual critic disabled")
        if inspected < len(dispatch):
            errors.append(f"{chapter_id}: critic coverage {inspected}/{len(dispatch)}")
        defects = critic.get("defect_records") or []
        if defects:
            errors.append(f"{chapter_id}: unresolved critic defects={len(defects)}")

        for shot in dispatch:
            shot_id = shot.get("shot_id", "<unknown>")
            asset_status = str(shot.get("asset_status", "")).lower()
            if asset_status in {"unfulfilled", "failed", "missing"}:
                errors.append(f"{chapter_id}/{shot_id}: asset_status={asset_status}")
            note = str(shot.get("dispatch_note", "")).lower()
            if any(term in note for term in (
                "unresolved coordinates", "coordinates unresolved",
                "location unresolved", "geocode failed",
            )):
                errors.append(f"{chapter_id}/{shot_id}: geographic resolution failed")

        fulfillment = chapter.get("fulfillment_summary") or {}
        unfulfilled = int(fulfillment.get("unfulfilled_archival", 0) or 0)
        if unfulfilled:
            errors.append(f"{chapter_id}: unfulfilled_archival={unfulfilled}")

    summary = qa.get("visual_critic_summary") or {}
    summary_inspected = int(summary.get("shots_inspected", 0) or 0)
    if summary_inspected < dispatched_total:
        errors.append(f"episode critic coverage {summary_inspected}/{dispatched_total}")

    if errors:
        for error in errors:
            print(f"[VISUAL-QA GATE: FAIL] {error}", file=sys.stderr)
        print("[VISUAL-QA GATE] publication blocked")
        return 1

    print(
        f"[VISUAL-QA GATE: PASS] chapters={len(chapters)} "
        f"shots={dispatched_total} inspected={inspected_total}"
    )
    print(
        "[VISUAL-QA GATE: LIMITATION] This gate cannot prove "
        "narration-to-visual semantic fidelity."
    )
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: semantic_qa_gate.py QA.json")
    raise SystemExit(main(sys.argv[1]))
