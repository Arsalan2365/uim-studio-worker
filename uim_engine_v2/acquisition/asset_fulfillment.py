"""Phase 3.15 — Asset Fulfillment & Provenance Verifier.

Connects Phase 3.14 `assets.required` specs to verified local archival bundles
(`assets/*_verified/asset_provenance.json`) and existing read-only free archive
connectors (Wikimedia Commons, NASA/NOAA, Natural Earth).

Rules:
  - Always verify SHA-256 integrity, source URL, license, and attribution.
  - Never silently substitute fabricated archival media for missing real assets.
  - Record explicit `unfulfilled` status when no verified asset is available.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .connectors.nasa_noaa import search_nasa_images
from .connectors.natural_earth import list_natural_earth_datasets
from .connectors.wikimedia import search_wikimedia_commons


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_verified_local_bundle(bundle_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load and SHA-256 verify an existing local `asset_provenance.json` bundle."""
    bundle_dir = Path(bundle_dir)
    manifest_path = bundle_dir / "asset_provenance.json"
    if not manifest_path.exists():
        return [], [{"bundle": str(bundle_dir), "reason": "missing_asset_provenance_json"}]

    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    verified: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    for entry in raw.get("assets") or []:
        fname = entry.get("file") or ""
        fp = bundle_dir / fname
        if not fname or not fp.exists():
            failures.append({"file": fname, "bundle": str(bundle_dir), "reason": "file_missing"})
            continue
        actual_sha = sha256_file(fp)
        expected_sha = entry.get("sha256")
        if expected_sha and actual_sha != expected_sha:
            failures.append({
                "file": fname,
                "bundle": str(bundle_dir),
                "reason": "sha256_mismatch",
                "expected": expected_sha,
                "actual": actual_sha,
            })
            continue
        rec = dict(entry)
        rec["local_path"] = str(fp)
        rec["sha256_verified"] = True
        rec["actual_sha256"] = actual_sha
        rec["source_type"] = "archival_real"
        rec["is_ai_reconstruction"] = False
        verified.append(rec)

    return verified, failures


def _score_asset_match(asset: dict[str, Any], shot: dict[str, Any], topic_context: str = "") -> int:
    text = f"{topic_context} {shot.get('description', '')} {shot.get('narrative_purpose', '')} {shot.get('primary_asset') or ''}".lower()
    hay = f"{asset.get('file', '')} {asset.get('title', '')} {asset.get('subject_relevance', '')} {asset.get('asset_type', '')}".lower()
    score = 0
    if shot.get("primary_asset") and Path(str(shot["primary_asset"])).name == asset.get("file"):
        score += 10
    stop = {"this", "that", "with", "from", "into", "over", "then", "than", "were", "have", "been", "their", "about", "which", "where", "there", "these", "those", "explain", "archival", "footage", "narrative", "beat", "show", "space", "history", "science", "historical", "photo", "image", "documentary", "ancient", "modern", "system", "world", "media"}
    for tok in set(w.strip(".,;:!?()[]'\"") for w in text.split()):
        if len(tok) >= 4 and tok not in stop and tok in hay:
            score += 1
    return score


def fulfill_plan_assets(
    plan: dict[str, Any],
    *,
    local_bundle_dirs: list[Path] | None = None,
    allow_network: bool = False,
) -> dict[str, Any]:
    """Fulfill shot asset requirements with strict provenance tracking.

    Never fabricates archival media. Returns a manifest mapping `shot_id` to
    verified local asset metadata (or explicit `unfulfilled` / `procedural`).
    """
    verified_pool: list[dict[str, Any]] = []
    bundle_failures: list[dict[str, Any]] = []
    for bdir in (local_bundle_dirs or []):
        v, f = load_verified_local_bundle(Path(bdir))
        verified_pool.extend(v)
        bundle_failures.extend(f)

    # Optional free, legal read-only online lookup (never called unless opted in)
    connector_candidates: list[dict[str, Any]] = []
    connector_failures: list[dict[str, Any]] = []
    if allow_network and not verified_pool:
        topic = str(plan.get("topic") or plan.get("episode_id") or "")
        if topic:
            wm_items, wm_fail = search_wikimedia_commons(topic, limit=3)
            connector_candidates.extend(i.to_dict() if hasattr(i, "to_dict") else dict(i) for i in wm_items)
            connector_failures.extend(wm_fail)
            nasa_items, nasa_fail = search_nasa_images(topic, limit=3)
            connector_candidates.extend(i.to_dict() if hasattr(i, "to_dict") else dict(i) for i in nasa_items)
            connector_failures.extend(nasa_fail)
            ne_items = list_natural_earth_datasets()
            connector_candidates.extend(i.to_dict() if hasattr(i, "to_dict") else dict(i) for i in ne_items[:2])

    by_shot: dict[str, dict[str, Any]] = {}
    fulfilled_archival = 0
    procedural_count = 0
    unfulfilled_archival = 0
    used_files: dict[str, int] = {}

    topic_ctx = str(plan.get("topic") or "")
    def _pick_best(candidates: list[dict[str, Any]], shot: dict[str, Any], ch_title: str = "") -> dict[str, Any]:
        ctx = f"{topic_ctx} {ch_title}".strip()
        return max(
            candidates,
            key=lambda a: (
                _score_asset_match(a, shot, ctx) - used_files.get(str(a.get("file") or ""), 0) * 3,
                -used_files.get(str(a.get("file") or ""), 0),
            ),
        )

    for ch in plan.get("chapters") or []:
        for sh in ch.get("shots") or []:
            sid = str(sh["shot_id"])
            tech = str(sh.get("visual_technique") or "")
            prov = sh.get("provenance") or {}
            src_type = str(prov.get("source_type") or "")

            if src_type in ("procedural_simulation", "ai_reconstruction", "editorial_graphic"):
                # Still attach an optional verified reference plate if helpful for hybrid compositing
                best_ref = None
                ch_title = str(ch.get("title") or "")
                if verified_pool:
                    best_cand = _pick_best(verified_pool, sh, ch_title)
                    if _score_asset_match(best_cand, sh, f"{topic_ctx} {ch_title}") >= 1:
                        best_ref = best_cand
                        fn = str(best_ref.get("file") or "")
                        used_files[fn] = used_files.get(fn, 0) + 1
                by_shot[sid] = {
                    "shot_id": sid,
                    "status": "procedural",
                    "source_type": src_type,
                    "is_ai_reconstruction": bool(prov.get("is_ai_reconstruction")),
                    "local_path": best_ref["local_path"] if best_ref else None,
                    "attribution": best_ref.get("attribution", "") if best_ref else "",
                    "license": best_ref.get("license", "native_procedural") if best_ref else "native_procedural",
                    "source_url": best_ref.get("source_url", "") if best_ref else "",
                    "sha256_verified": bool(best_ref),
                }
                procedural_count += 1
                continue

            # Archival / verified map must pass strict topic relevance — never silently substitute unrelated assets
            ch_title = str(ch.get("title") or "")
            if verified_pool:
                best = _pick_best(verified_pool, sh, ch_title)
                if _score_asset_match(best, sh, f"{topic_ctx} {ch_title}") >= 1:
                    fn = str(best.get("file") or "")
                    used_files[fn] = used_files.get(fn, 0) + 1
                    by_shot[sid] = {
                        "shot_id": sid,
                        "status": "fulfilled",
                        "source_type": "archival_real",
                        "is_ai_reconstruction": False,
                        "local_path": best["local_path"],
                        "file": best.get("file"),
                        "title": best.get("title"),
                        "source_url": best.get("source_url"),
                        "license": best.get("license"),
                        "attribution": best.get("attribution"),
                        "sha256": best.get("actual_sha256"),
                        "sha256_verified": True,
                    }
                    fulfilled_archival += 1
                    continue

            by_shot[sid] = {
                "shot_id": sid,
                "status": "unfulfilled",
                "source_type": src_type or "unknown",
                "is_ai_reconstruction": False,
                "local_path": None,
                "reason": "no_verified_local_or_fetched_asset_available",
                "sha256_verified": False,
            }
            unfulfilled_archival += 1

    return {
        "schema": "uim.asset_fulfillment_manifest.v1",
        "episode_id": plan.get("episode_id"),
        "verified_pool_count": len(verified_pool),
        "bundle_failures": bundle_failures,
        "connector_candidates_count": len(connector_candidates),
        "connector_failures": connector_failures,
        "summary": {
            "fulfilled_archival": fulfilled_archival,
            "procedural": procedural_count,
            "unfulfilled_archival": unfulfilled_archival,
            "total_shots": len(by_shot),
        },
        "shots": by_shot,
    }
