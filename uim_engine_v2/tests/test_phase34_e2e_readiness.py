"""Phase 3.4 end-to-end production readiness tests (zero network)."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from uim_engine_v2.editing import episode_pipeline
from uim_engine_v2.editing.gemini_tts import (
    GEMINI_TTS_PRIMARY_MODEL,
    TTSConfig,
    chunk_narration_text,
)


class TestPhase34E2EReadiness(unittest.TestCase):
    def setUp(self) -> None:
        self.repo_root = Path(__file__).resolve().parents[2]
        self.ep_path = self.repo_root / "episodes" / "constantinople_1453_4min.json"
        self.ep = episode_pipeline.load_episode_spec(self.ep_path)

    def test_constantinople_has_six_chapters_and_single_chunk_budget(self) -> None:
        self.assertEqual(len(self.ep["scenes"]), 6)
        self.assertEqual(self.ep["tts_voice"], "Charon")
        total_chunks = 0
        for sc in self.ep["scenes"]:
            chunks = chunk_narration_text(sc["text"], max_chunk_chars=1200)
            self.assertEqual(len(chunks), 1, f"Scene {sc['scene_id']} unexpectedly split into {len(chunks)} chunks")
            total_chunks += len(chunks)
        # Exactly 6 Gemini 3.8 TTS API requests planned for full 6-chapter episode
        self.assertEqual(total_chunks, 6)

    def test_default_pipeline_tts_policy_no_fallback(self) -> None:
        cfg = TTSConfig()
        cfg.validate()
        self.assertEqual(cfg.primary_model, GEMINI_TTS_PRIMARY_MODEL)
        self.assertEqual(cfg.primary_model, "gemini-3.8-flash-tts")
        self.assertFalse(cfg.allow_free_tier_fallback)
        self.assertIsNone(cfg.fallback_model)
        self.assertEqual(episode_pipeline.GEMINI_TTS_MODEL, "gemini-3.8-flash-tts")

    def test_episode_target_duration_within_production_window(self) -> None:
        target = float(self.ep["target_duration_sec"])
        self.assertGreaterEqual(target, 210.0)
        self.assertLessEqual(target, 260.0)


if __name__ == "__main__":
    unittest.main()
