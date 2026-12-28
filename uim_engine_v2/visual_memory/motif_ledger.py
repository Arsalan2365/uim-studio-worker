"""Persistent channel-wide Visual Memory & Motif Ledger.

Tracks BOTH:
  - Within-video repetition (compositions, transitions, camera moves, typography,
    layouts, graphics, and audio patterns inside one episode).
  - Cross-video repetition (comparing against the last 10–20 completed videos).

Key editorial rules:
  1. Tracks actual treatment combinations (not just colors).
  2. Preserves brand consistency while avoiding repetitive scene construction.
  3. Never bans an editorially necessary archetype (e.g. a map or archival photo);
     instead penalizes repeating the exact prior treatment combination so the
     planner selects a fresh, context-appropriate treatment.
  4. Handles cold-start cleanly with sensible defaults and explicit disclosure.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

LEDGER_SCHEMA = "uim.visual_memory.v1"
COLD_START_MIN_VIDEOS = 3


def _utc_now_iso() -> str:
    return _dt.datetime.now(tz=_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class TreatmentSignature:
    """Full visual/audio treatment combination used for one scene or beat."""

    archetype: str
    layout: str
    camera_move: str
    transition: str
    typography: str
    graphic_treatment: str
    audio_cue: str

    def combo_key(self) -> str:
        return "|".join(
            [
                self.archetype,
                self.layout,
                self.camera_move,
                self.transition,
                self.typography,
                self.graphic_treatment,
                self.audio_cue,
            ]
        )

    def visual_structure_key(self) -> str:
        """Visual-only structure (ignoring audio cue) to catch disguised repeats."""
        return "|".join([self.archetype, self.layout, self.camera_move, self.typography])

    def to_dict(self) -> dict[str, str]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TreatmentSignature":
        return cls(
            archetype=str(data.get("archetype", "")),
            layout=str(data.get("layout", "")),
            camera_move=str(data.get("camera_move", "")),
            transition=str(data.get("transition", "")),
            typography=str(data.get("typography", "")),
            graphic_treatment=str(data.get("graphic_treatment", "")),
            audio_cue=str(data.get("audio_cue", "")),
        )


@dataclass
class VideoMemoryRecord:
    """Completed video record stored in the persistent motif ledger."""

    video_id: str
    niche: str
    title: str
    completed_at_utc: str
    treatments: list[TreatmentSignature] = field(default_factory=list)
    asset_ids: list[str] = field(default_factory=list)
    audio_patterns: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "video_id": self.video_id,
            "niche": self.niche,
            "title": self.title,
            "completed_at_utc": self.completed_at_utc,
            "treatments": [t.to_dict() for t in self.treatments],
            "asset_ids": list(self.asset_ids),
            "audio_patterns": list(self.audio_patterns),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VideoMemoryRecord":
        return cls(
            video_id=str(data.get("video_id", "")),
            niche=str(data.get("niche", "")),
            title=str(data.get("title", "")),
            completed_at_utc=str(data.get("completed_at_utc", _utc_now_iso())),
            treatments=[TreatmentSignature.from_dict(t) for t in data.get("treatments", []) if isinstance(t, dict)],
            asset_ids=[str(a) for a in data.get("asset_ids", [])],
            audio_patterns=[str(p) for p in data.get("audio_patterns", [])],
        )


def build_default_pools() -> dict[str, dict[str, list[str]]]:
    """Curated, brand-consistent treatment pools per scene archetype."""
    return {
        "historical_environment": {
            "layout": ["full_bleed_widescreen", "split_foreground_depth", "letterbox_reveal"],
            "camera_move": ["slow_dolly_in_parallax", "lateral_drift_left", "crane_tilt_up_reveal"],
            "transition": ["soft_cross_dissolve", "mist_wipe", "dip_to_warm_black"],
            "typography": ["serif_date_stamp_tl", "editorial_lower_rule", "minimal_chapter_numeral"],
            "graphic_treatment": ["atmospheric_mist_grain", "subtle_vignette_badge", "ember_depth_haze"],
            "audio_cue": ["low_drone_swell", "wind_ambience_rise", "distant_bell_bed"],
        },
        "kinetic_thesis": {
            "layout": ["horizontal_timeline_band", "asymmetric_split_statement", "centered_axis_diagram"],
            "camera_move": ["gentle_scale_pulse", "horizontal_track_right", "static_micro_drift"],
            "transition": ["directional_slide", "ink_mask_wipe", "hard_beat_cut"],
            "typography": ["bold_display_split", "annotated_thesis_cards", "numeric_counter_headline"],
            "graphic_treatment": ["timeline_progress_nodes", "vector_rule_reveal", "editorial_grid_overlay"],
            "audio_cue": ["subtle_pulse_bed", "soft_tick_sequence", "warm_chord_hold"],
        },
        "geographic_theater": {
            "layout": ["relief_peninsula_focus", "split_inset_locator", "angled_topographic_plane"],
            "camera_move": ["orbital_push_north", "route_follow_pan", "zoom_to_flank"],
            "transition": ["cross_dissolve_cartographic", "compass_iris_fade", "soft_wipe_east"],
            "typography": ["cartographic_serif_labels", "callout_pill_pins", "coordinate_corner_index"],
            "graphic_treatment": ["coastal_current_arcs", "elevation_contour_glow", "dashed_perimeter_highlight"],
            "audio_cue": ["sonar_map_ping", "ocean_wind_bed", "parchment_sweep_sfx"],
        },
        "architectural_cutaway": {
            "layout": ["cross_section_callout", "annotated_blueprint_frame", "zoom_detail_triptych"],
            "camera_move": ["steady_push_to_wall", "vertical_pan_elevation", "measured_rack_zoom"],
            "transition": ["cross_dissolve_blueprint", "sharp_luma_wipe", "beat_sync_cut"],
            "typography": ["technical_leader_lines", "dimension_bracket_labels", "monospaced_spec_badge"],
            "graphic_treatment": ["animated_callout_pins", "blueprint_grid_tint", "layer_highlight_sweep"],
            "audio_cue": ["mechanical_tick_bed", "stone_reverb_swell", "subtle_drafting_whoosh"],
        },
        "archival_document": {
            "layout": ["desk_dossier_angle", "magnified_excerpt_focus", "side_by_side_plate"],
            "camera_move": ["gliding_read_pan", "gentle_tilt_down", "slow_focus_zoom"],
            "transition": ["paper_fade_dissolve", "exposure_flash_soft", "clean_cut"],
            "typography": ["typewriter_source_tag", "highlight_underline_quote", "archival_plate_caption"],
            "graphic_treatment": ["warm_paper_vignette", "ink_highlight_sweep", "dust_mote_drift"],
            "audio_cue": ["page_turn_soft", "room_tone_neutral", "muted_piano_note"],
        },
        "scientific_diagram": {
            "layout": ["cutaway_core_center", "comparative_scale_split", "layered_process_flow"],
            "camera_move": ["smooth_zoom_interior", "lateral_stage_follow", "steady_hover_drift"],
            "transition": ["clean_alpha_dissolve", "grid_wipe_horizontal", "smooth_match_cut"],
            "typography": ["clean_sans_telemetry", "callout_bracket_specs", "unit_counter_label"],
            "graphic_treatment": ["vector_pulse_markers", "translucent_layer_fade", "annotated_legend_bar"],
            "audio_cue": ["crystalline_synth_bed", "soft_data_blip", "deep_sub_hum"],
        },
    }


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".motif_", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


class VisualMemoryLedger:
    """Tracks within-video & cross-video motif/treatment history persistently."""

    def __init__(self, ledger_path: Path, *, history_window: int = 15) -> None:
        self.ledger_path = Path(ledger_path)
        self.history_window = max(1, min(20, int(history_window)))
        self.records: list[VideoMemoryRecord] = []
        self._load()

    def _load(self) -> None:
        if not self.ledger_path.is_file():
            self.records = []
            return
        try:
            raw = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        except Exception:
            self.records = []
            return
        items = raw.get("videos", []) if isinstance(raw, dict) else []
        loaded: list[VideoMemoryRecord] = []
        for item in items:
            if isinstance(item, dict) and item.get("video_id"):
                loaded.append(VideoMemoryRecord.from_dict(item))
        self.records = loaded

    def save(self) -> Path:
        payload = {
            "schema": LEDGER_SCHEMA,
            "updated_at_utc": _utc_now_iso(),
            "history_window": self.history_window,
            "videos": [r.to_dict() for r in self.records],
        }
        _atomic_write_json(self.ledger_path, payload)
        return self.ledger_path

    @property
    def recent_videos(self) -> list[VideoMemoryRecord]:
        return self.records[-self.history_window :]

    @property
    def is_cold_start(self) -> bool:
        return len(self.recent_videos) < COLD_START_MIN_VIDEOS

    def cold_start_disclosure(self) -> str:
        n = len(self.recent_videos)
        if n == 0:
            return "Cold start: no prior completed videos in motif ledger; using brand-consistent defaults."
        if n < COLD_START_MIN_VIDEOS:
            return (
                f"Limited history ({n}/{COLD_START_MIN_VIDEOS} prior videos): "
                "cross-video anti-repetition active with fallback to defaults where needed."
            )
        return f"Cross-video memory active across last {n} completed video(s)."

    def record_completed_video(
        self,
        *,
        video_id: str,
        niche: str,
        title: str,
        treatments: list[TreatmentSignature],
        asset_ids: list[str] | None = None,
        audio_patterns: list[str] | None = None,
        completed_at_utc: str | None = None,
    ) -> VideoMemoryRecord:
        rec = VideoMemoryRecord(
            video_id=video_id,
            niche=niche,
            title=title,
            completed_at_utc=completed_at_utc or _utc_now_iso(),
            treatments=list(treatments),
            asset_ids=list(asset_ids or []),
            audio_patterns=list(audio_patterns or []),
        )
        # Replace existing entry if same video_id is re-recorded
        self.records = [r for r in self.records if r.video_id != video_id]
        self.records.append(rec)
        self.save()
        return rec

    def audit_within_video(self, treatments: list[TreatmentSignature]) -> dict[str, Any]:
        """Detect repeated treatment combos, camera moves, transitions, layouts, and audio cues inside one video."""
        seen_combos: dict[str, int] = {}
        seen_structures: dict[str, int] = {}
        consecutive_camera_repeats: list[int] = []
        consecutive_transition_repeats: list[int] = []
        consecutive_layout_repeats: list[int] = []
        audio_counts: dict[str, int] = {}

        for i, t in enumerate(treatments):
            ck = t.combo_key()
            seen_combos[ck] = seen_combos.get(ck, 0) + 1
            sk = t.visual_structure_key()
            seen_structures[sk] = seen_structures.get(sk, 0) + 1
            audio_counts[t.audio_cue] = audio_counts.get(t.audio_cue, 0) + 1
            if i > 0:
                prev = treatments[i - 1]
                if t.camera_move == prev.camera_move:
                    consecutive_camera_repeats.append(i)
                if t.transition == prev.transition:
                    consecutive_transition_repeats.append(i)
                if t.layout == prev.layout:
                    consecutive_layout_repeats.append(i)

        dup_combos = {k: v for k, v in seen_combos.items() if v > 1}
        dup_structures = {k: v for k, v in seen_structures.items() if v > 1}
        dup_audio = {k: v for k, v in audio_counts.items() if v > 2}

        return {
            "scene_count": len(treatments),
            "duplicate_treatment_combos": dup_combos,
            "duplicate_visual_structures": dup_structures,
            "consecutive_camera_repeats": consecutive_camera_repeats,
            "consecutive_transition_repeats": consecutive_transition_repeats,
            "consecutive_layout_repeats": consecutive_layout_repeats,
            "overused_audio_cues": dup_audio,
            "has_repetition_risk": bool(
                dup_combos
                or consecutive_camera_repeats
                or consecutive_transition_repeats
                or consecutive_layout_repeats
            ),
        }

    def audit_cross_video(
        self,
        treatments: list[TreatmentSignature],
        asset_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Compare candidate episode treatments and assets against the last 10–20 completed videos."""
        recent = self.recent_videos
        prior_combos: dict[str, int] = {}
        prior_assets: dict[str, int] = {}
        for vid in recent:
            for t in vid.treatments:
                k = t.combo_key()
                prior_combos[k] = prior_combos.get(k, 0) + 1
            for aid in vid.asset_ids:
                prior_assets[aid] = prior_assets.get(aid, 0) + 1

        reused_combos = [t.combo_key() for t in treatments if t.combo_key() in prior_combos]
        reused_assets = [aid for aid in (asset_ids or []) if aid in prior_assets]
        return {
            "videos_compared": len(recent),
            "cold_start": self.is_cold_start,
            "disclosure": self.cold_start_disclosure(),
            "reused_treatment_combos": reused_combos,
            "reused_asset_ids": reused_assets,
            "combo_reuse_rate": round(len(reused_combos) / max(1, len(treatments)), 3),
        }

    def select_treatment(
        self,
        archetype: str,
        *,
        within_video_used: list[TreatmentSignature],
        editorial_required: bool = True,
        pools: dict[str, dict[str, list[str]]] | None = None,
        seed_offset: int = 0,
    ) -> tuple[TreatmentSignature, dict[str, Any]]:
        """Choose the lowest-repetition, editorially valid TreatmentSignature.

        Even when an archetype (like a map or archival doc) is repeated because
        the narration requires it, this scorer rotates layout, camera_move,
        transition, typography, graphic_treatment, and audio_cue rather than
        blindly cloning prior episodes or preceding scenes.
        """
        all_pools = pools or build_default_pools()
        pool = all_pools.get(archetype) or all_pools["historical_environment"]
        recent = self.recent_videos

        # Count cross-video frequencies
        cross_combo_freq: dict[str, int] = {}
        cross_field_freq: dict[str, dict[str, int]] = {
            k: {} for k in ("layout", "camera_move", "transition", "typography", "graphic_treatment", "audio_cue")
        }
        for vid in recent:
            for t in vid.treatments:
                if t.archetype == archetype:
                    ck = t.combo_key()
                    cross_combo_freq[ck] = cross_combo_freq.get(ck, 0) + 1
                for fk in cross_field_freq:
                    val = getattr(t, fk)
                    cross_field_freq[fk][val] = cross_field_freq[fk].get(val, 0) + 1

        # Count within-video frequencies
        within_combo_set = {t.combo_key() for t in within_video_used}
        within_struct_set = {t.visual_structure_key() for t in within_video_used}
        prev = within_video_used[-1] if within_video_used else None

        # Pick best candidate using deterministic low-penalty search (bounded combinatorics)
        fields = ["layout", "camera_move", "transition", "typography", "graphic_treatment", "audio_cue"]
        best_sig: TreatmentSignature | None = None
        best_score: float = float("inf")
        best_reasons: list[str] = []

        # Sample up to 81 structured combinations evenly across each axis to stay fast
        from itertools import product

        axes = [pool[f] for f in fields]
        for idx, vals in enumerate(product(*axes)):
            if idx >= 729:
                break
            cand = TreatmentSignature(
                archetype=archetype,
                layout=vals[0],
                camera_move=vals[1],
                transition=vals[2],
                typography=vals[3],
                graphic_treatment=vals[4],
                audio_cue=vals[5],
            )
            score = 0.0
            reasons: list[str] = []
            ck = cand.combo_key()
            sk = cand.visual_structure_key()

            if ck in within_combo_set:
                score += 100.0
                reasons.append("within_video_exact_combo_penalty")
            if sk in within_struct_set:
                score += 45.0
                reasons.append("within_video_structure_penalty")
            if prev is not None:
                if cand.camera_move == prev.camera_move:
                    score += 30.0
                    reasons.append("consecutive_camera_penalty")
                if cand.transition == prev.transition:
                    score += 25.0
                    reasons.append("consecutive_transition_penalty")
                if cand.layout == prev.layout:
                    score += 25.0
                    reasons.append("consecutive_layout_penalty")
                if cand.audio_cue == prev.audio_cue:
                    score += 15.0
                    reasons.append("consecutive_audio_penalty")

            if ck in cross_combo_freq:
                score += 40.0 * cross_combo_freq[ck]
                reasons.append(f"cross_video_combo_seen_{cross_combo_freq[ck]}x")
            for fk in fields:
                fcount = cross_field_freq[fk].get(getattr(cand, fk), 0)
                score += 3.0 * fcount

            # Deterministic tiny tie-break using seed_offset
            score += ((idx + seed_offset) % 7) * 0.01

            if score < best_score:
                best_score = score
                best_sig = cand
                best_reasons = reasons

        assert best_sig is not None
        meta = {
            "archetype": archetype,
            "editorial_required": editorial_required,
            "repetition_penalty_score": round(best_score, 3),
            "penalties_avoided": best_reasons,
            "cold_start": self.is_cold_start,
            "disclosure": self.cold_start_disclosure(),
        }
        return best_sig, meta
