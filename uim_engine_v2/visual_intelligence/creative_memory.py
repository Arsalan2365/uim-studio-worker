"""Phase 4 Persistent Creative Memory Store (`uim.creative_memory.v1`).

Records episode-level themes separately from shot-level visual treatments,
motifs, compositions, camera motions, framing variants, transitions, QA
failures, and successful shot repairs on persistent storage so the studio
avoids lazy visual repetition and learns from past visual defects.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


class CreativeMemoryStore:
    """JSON-backed persistent creative memory store."""

    SCHEMA = "uim.creative_memory.v1"

    def __init__(self, store_path: Path | None = None) -> None:
        if store_path is None:
            store_path = Path(__file__).resolve().parents[3] / "creative_memory.json"
        self.store_path = Path(store_path)
        self.data = self._load()

    def _default(self) -> dict[str, Any]:
        return {
            "schema": self.SCHEMA,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "episodes": [],
            "episode_theme_counts": {},
            "treatment_counts": {},
            "motif_counts": {},
            "composition_counts": {},
            "camera_motion_counts": {},
            "framing_variant_counts": {},
            "transition_counts": {},
            "color_lighting_counts": {},
            "text_density_history": [],
            "established_visuals": [],
            "used_excerpts": [],
            "used_headlines": [],
            "qa_failures": [],
            "successful_repairs": [],
        }

    def _load(self) -> dict[str, Any]:
        if self.store_path.exists():
            try:
                raw = json.loads(self.store_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and raw.get("schema") == self.SCHEMA:
                    # Backfill newly tracked keys cleanly for older v1 stores
                    defaults = self._default()
                    for k, v in defaults.items():
                        raw.setdefault(k, v)
                    return raw
            except Exception:
                pass
        return self._default()

    def save(self) -> Path:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.data["updated_at"] = datetime.now(timezone.utc).isoformat()
        tmp = self.store_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.store_path)
        return self.store_path

    def overused_treatments(self, threshold_ratio: float = 0.35) -> set[str]:
        counts = self.data.get("treatment_counts") or {}
        total = sum(int(v) for v in counts.values())
        if total < 6:
            return set()
        return {k for k, v in counts.items() if (int(v) / total) >= threshold_ratio}

    def overused_motifs(self, threshold_ratio: float = 0.45) -> set[str]:
        counts = self.data.get("motif_counts") or {}
        total = sum(int(v) for v in counts.values())
        if total < 6:
            return set()
        return {k for k, v in counts.items() if (int(v) / total) >= threshold_ratio}

    def overused_compositions(self, threshold_ratio: float = 0.40) -> set[str]:
        counts = self.data.get("composition_counts") or {}
        total = sum(int(v) for v in counts.values())
        if total < 6:
            return set()
        return {k for k, v in counts.items() if (int(v) / total) >= threshold_ratio}

    def has_recent_excerpt(self, excerpt: str) -> bool:
        norm = " ".join(str(excerpt or "").lower().split())[:120]
        if not norm:
            return False
        recent = self.data.get("used_excerpts") or []
        return norm in recent[-40:]

    def record_episode_plan(self, plan: dict[str, Any]) -> None:
        ep_id = str(plan.get("episode_id") or "").strip()
        episodes = self.data.setdefault("episodes", [])
        if ep_id and any(str(ep.get("episode_id") or "").strip() == ep_id for ep in episodes):
            return

        ep_theme_counts = self.data.setdefault("episode_theme_counts", {})
        t_counts = self.data.setdefault("treatment_counts", {})
        m_counts = self.data.setdefault("motif_counts", {})
        comp_counts = self.data.setdefault("composition_counts", {})
        cam_counts = self.data.setdefault("camera_motion_counts", {})
        fv_counts = self.data.setdefault("framing_variant_counts", {})
        tr_counts = self.data.setdefault("transition_counts", {})
        cl_counts = self.data.setdefault("color_lighting_counts", {})
        td_hist = self.data.setdefault("text_density_history", [])
        est_vis = self.data.setdefault("established_visuals", [])
        used_ex = self.data.setdefault("used_excerpts", [])
        used_hl = self.data.setdefault("used_headlines", [])

        treatments_used: list[str] = []
        motifs_used: list[str] = []
        compositions_used: list[str] = []
        episode_theme = str(plan.get("episode_theme") or "").strip()

        for ch in plan.get("chapters") or []:
            for sh in ch.get("shots") or []:
                vb = sh.get("visual_brief") or {}
                if not episode_theme:
                    episode_theme = str(vb.get("episode_theme") or "").strip()
                tr_name = str(vb.get("visual_treatment") or sh.get("treatment") or "")
                if tr_name:
                    t_counts[tr_name] = int(t_counts.get(tr_name, 0)) + 1
                    treatments_used.append(tr_name)
                motif = str(vb.get("visual_motif") or "")
                if motif:
                    m_counts[motif] = int(m_counts.get(motif, 0)) + 1
                    motifs_used.append(motif)
                # Track composition key (treatment + narrative_mode + framing variant)
                mode = str(vb.get("narrative_mode") or "")
                fvar = int(vb.get("camera_framing_variant") or 0)
                if tr_name:
                    comp_key = f"{tr_name}:{mode}" if mode else tr_name
                    comp_counts[comp_key] = int(comp_counts.get(comp_key, 0)) + 1
                    compositions_used.append(comp_key)
                    fv_key = f"{tr_name}#v{fvar}"
                    fv_counts[fv_key] = int(fv_counts.get(fv_key, 0)) + 1
                cam = str(vb.get("camera_motion") or sh.get("motion_profile") or "")
                if cam:
                    cam_counts[cam] = int(cam_counts.get(cam, 0)) + 1
                ex_norm = " ".join(str(vb.get("narration_excerpt") or "").lower().split())[:120]
                if ex_norm and ex_norm not in used_ex:
                    used_ex.append(ex_norm)
                hl_norm = " ".join(str(vb.get("headline_text") or "").lower().split())[:64]
                if hl_norm and hl_norm not in used_hl:
                    used_hl.append(hl_norm)
                trans = str((sh.get("transition") or {}).get("type") or "")
                if trans:
                    tr_counts[trans] = int(tr_counts.get(trans, 0)) + 1
                pal = vb.get("palette") or {}
                bg_rgb = pal.get("bg")
                acc_rgb = pal.get("accent")
                if bg_rgb and acc_rgb:
                    cl_key = f"bg:{bg_rgb}|acc:{acc_rgb}"
                    cl_counts[cl_key] = int(cl_counts.get(cl_key, 0)) + 1
                td_w = int(vb.get("text_density_words") or 0)
                if td_w > 0:
                    td_hist.append(td_w)
                subj = str(vb.get("primary_subject") or "").strip()
                if subj and subj not in est_vis:
                    est_vis.append(subj)

        if episode_theme:
            ep_theme_counts[episode_theme] = int(ep_theme_counts.get(episode_theme, 0)) + 1

        # Bound history lists for compact persistent storage
        self.data["used_excerpts"] = used_ex[-120:]
        self.data["used_headlines"] = used_hl[-120:]
        self.data["text_density_history"] = td_hist[-200:]
        self.data["established_visuals"] = est_vis[-160:]
        episodes.append({
            "episode_id": ep_id,
            "topic": str(plan.get("topic") or ""),
            "category": str(plan.get("category") or ""),
            "episode_theme": episode_theme,
            "shot_count": len(treatments_used),
            "distinct_treatments": sorted(set(treatments_used)),
            "distinct_motifs": sorted(set(motifs_used)),
            "distinct_compositions": sorted(set(compositions_used)),
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        })
        self.save()

    def record_qa_repair(
        self,
        *,
        episode_id: str,
        shot_id: str,
        defects: list[str],
        old_treatment: str,
        new_treatment: str,
        resolved: bool,
    ) -> None:
        entry = {
            "episode_id": episode_id,
            "shot_id": shot_id,
            "defects": list(defects),
            "old_treatment": old_treatment,
            "new_treatment": new_treatment,
            "resolved": bool(resolved),
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        self.data.setdefault("qa_failures", []).append(entry)
        if resolved:
            self.data.setdefault("successful_repairs", []).append(entry)
        self.save()


def visual_similarity_score(brief_a: dict[str, Any], brief_b: dict[str, Any]) -> dict[str, Any]:
    """Measure true visual similarity between two shots beyond technique name alone."""
    dr_a = brief_a.get("decision_record") or {}
    dr_b = brief_b.get("decision_record") or {}
    layers_a = set(dr_a.get("composition_layers") or [])
    layers_b = set(dr_b.get("composition_layers") or [])
    layer_jaccard = (len(layers_a & layers_b) / len(layers_a | layers_b)) if (layers_a or layers_b) else 0.0

    same_motif = 1.0 if str(brief_a.get("visual_motif") or "") == str(brief_b.get("visual_motif") or "") else 0.0
    same_cam = 1.0 if str(brief_a.get("camera_motion") or "") == str(brief_b.get("camera_motion") or "") else 0.0
    same_mode = 1.0 if str(brief_a.get("narrative_mode") or "") == str(brief_b.get("narrative_mode") or "") else 0.0
    same_fv = 1.0 if int(brief_a.get("camera_framing_variant") or 0) == int(brief_b.get("camera_framing_variant") or 0) else 0.0

    score = round(0.40 * layer_jaccard + 0.25 * same_motif + 0.15 * same_cam + 0.10 * same_mode + 0.10 * same_fv, 3)
    return {
        "similarity_score": score,
        "visually_repetitive": score >= 0.78,
        "same_technique": str(brief_a.get("visual_treatment") or "") == str(brief_b.get("visual_treatment") or ""),
        "layer_overlap": round(layer_jaccard, 3),
    }
def audit_episode_repetition(plan: dict[str, Any]) -> dict[str, Any]:
    """Audit an episode plan for repeated layouts, reused framing, repeated diagram motifs,
    repeated transitions, and unnecessary text cards."""
    shots = [sh for ch in (plan.get("chapters") or []) for sh in (ch.get("shots") or [])]
    if not shots:
        return {"passed": True, "issues": [], "metrics": {"shot_count": 0}}

    issues: list[dict[str, Any]] = []
    layout_counts: dict[str, int] = {}
    motif_counts: dict[str, int] = {}
    framing_keys: dict[str, list[str]] = {}
    text_card_shots: list[str] = []
    prev_layout = ""
    prev_trans: list[str] = []

    for sh in shots:
        sid = str(sh.get("shot_id") or "")
        vb = sh.get("visual_brief") or {}
        tr = str(vb.get("visual_treatment") or sh.get("treatment") or "")
        mode = str(vb.get("narrative_mode") or "")
        motif = str(vb.get("visual_motif") or "")
        fvar = int(vb.get("camera_framing_variant") or 0)
        subj = str(vb.get("primary_subject") or "").strip().lower()
        trans = str((sh.get("transition") or {}).get("type") or "")

        layout_key = f"{tr}:{mode}" if mode else tr
        if layout_key:
            layout_counts[layout_key] = layout_counts.get(layout_key, 0) + 1
            if layout_key == prev_layout:
                issues.append({"type": "repeated_scene_layout", "shot_id": sid, "detail": layout_key})
        prev_layout = layout_key

        if motif:
            motif_counts[motif] = motif_counts.get(motif, 0) + 1

        if tr:
            fkey = f"{tr}|v{fvar}|{subj}"
            if fkey in framing_keys:
                issues.append({"type": "reused_camera_framing", "shot_id": sid, "detail": fkey, "prior_shots": list(framing_keys[fkey])})
            framing_keys.setdefault(fkey, []).append(sid)

        if tr == "kinetic_statement":
            text_card_shots.append(sid)
            nu = vb.get("narrative_understanding") or {}
            if nu.get("process_kind") in ("physical_process", "geographic_spatial", "economic_system"):
                issues.append({"type": "unnecessary_text_card", "shot_id": sid, "detail": f"kinetic_statement used on {nu.get('process_kind')} beat"})

        if trans:
            if len(prev_trans) >= 2 and prev_trans[-1] == trans and prev_trans[-2] == trans:
                issues.append({"type": "repeated_transition", "shot_id": sid, "detail": trans})
            prev_trans.append(trans)

    n = len(shots)
    purposeful_continuity_count = sum(
        1 for sh in shots if str((sh.get("visual_brief") or {}).get("motif_continuity_reason") or "").strip()
    )
    text_densities = [
        int((sh.get("visual_brief") or {}).get("text_density_words") or 0)
        for sh in shots
    ]
    avg_text_density = round(sum(text_densities) / max(1, len(text_densities)), 1)
    distinct_treatments = sorted({
        str((sh.get("visual_brief") or {}).get("visual_treatment") or sh.get("treatment") or "")
        for sh in shots
        if str((sh.get("visual_brief") or {}).get("visual_treatment") or sh.get("treatment") or "")
    })
    distinct_motions = sorted({
        str((sh.get("visual_brief") or {}).get("camera_motion") or sh.get("motion_profile") or "")
        for sh in shots
        if str((sh.get("visual_brief") or {}).get("camera_motion") or sh.get("motion_profile") or "")
    })

    for motif, cnt in motif_counts.items():
        # Count shots using this motif WITHOUT purposeful narrative continuity
        unjustified = sum(
            1 for sh in shots
            if str((sh.get("visual_brief") or {}).get("visual_motif") or "") == motif
            and not str((sh.get("visual_brief") or {}).get("motif_continuity_reason") or "").strip()
        )
        if n >= 4 and unjustified >= 3 and (unjustified / n) >= 0.45:
            issues.append({"type": "repeated_diagram_motif", "shot_id": "episode", "detail": f"{motif} used {cnt}/{n} shots ({unjustified} without continuity rationale)"})

    if n >= 4 and (len(text_card_shots) / n) > 0.34:
        issues.append({"type": "excessive_text_cards", "shot_id": "episode", "detail": f"{len(text_card_shots)}/{n} kinetic_statement shots"})

    return {
        "passed": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
        "metrics": {
            "shot_count": n,
            "distinct_treatments": len(distinct_treatments),
            "treatments_list": distinct_treatments,
            "distinct_layouts": len(layout_counts),
            "distinct_motifs": len(motif_counts),
            "distinct_motions": len(distinct_motions),
            "text_card_count": len(text_card_shots),
            "avg_text_density_words": avg_text_density,
            "purposeful_continuity_shots": purposeful_continuity_count,
            "motif_counts": motif_counts,
        },
    }
