from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from uim_engine_v2.qa import multimodal_review
from uim_engine_v2.qa.multimodal_review import run_multimodal_alignment_review, sample_frames_for_shots


class MultimodalShotSamplingTests(unittest.TestCase):
    def test_samples_each_shot_at_its_midpoint_and_uses_shot_narration(self):
        chapters = [{
            "chapter_id": "c01",
            "actual_duration_sec": 10.0,
            "shots": [
                {"shot_id": "s01", "duration_sec": 4.0, "visual_brief": {
                    "narration_excerpt": "Cyprus sits in the eastern Mediterranean.",
                    "primary_subject": "Cyprus", "visual_intent": "geographical_explanation",
                }},
                {"shot_id": "s02", "duration_sec": 6.0, "visual_brief": {
                    "narration_excerpt": "Copper trade connected the island to distant ports.",
                    "primary_subject": "Copper trade", "visual_intent": "historical_process",
                }},
            ],
        }]

        def fake_run(args, check=False):
            Path(args[-1]).write_bytes(b"jpeg")
            class Result:
                returncode = 0
            return Result()

        with tempfile.TemporaryDirectory() as td, patch("uim_engine_v2.qa.multimodal_review.subprocess.run", side_effect=fake_run):
            samples = sample_frames_for_shots(Path(td) / "episode.mp4", chapters, Path(td) / "frames")

        self.assertEqual([s["shot_id"] for s in samples], ["s01", "s02"])
        self.assertEqual([s["timestamp_sec"] for s in samples], [2.0, 7.0])
        self.assertIn("Cyprus", samples[0]["narration_excerpt"])
        self.assertEqual(samples[0]["expected_subject"], "Cyprus")
        self.assertIn("Copper trade", samples[1]["narration_excerpt"])
        self.assertEqual(samples[1]["total_candidate_shots"], 2)

    def test_sampling_is_evenly_distributed_when_capped(self):
        shots = [{
            "shot_id": f"s{i:02d}", "duration_sec": 1.0,
            "visual_brief": {"narration_excerpt": f"Narration for subject {i}"},
        } for i in range(10)]
        chapters = [{"chapter_id": "c01", "actual_duration_sec": 10.0, "shots": shots}]

        def fake_run(args, check=False):
            Path(args[-1]).write_bytes(b"jpeg")
            class Result:
                returncode = 0
            return Result()

        with tempfile.TemporaryDirectory() as td, patch("uim_engine_v2.qa.multimodal_review.subprocess.run", side_effect=fake_run):
            samples = sample_frames_for_shots(Path(td) / "episode.mp4", chapters, Path(td) / "frames", max_samples=4)

        self.assertEqual(len(samples), 4)
        self.assertEqual(samples[0]["shot_id"], "s00")
        self.assertEqual(samples[-1]["shot_id"], "s09")
        self.assertEqual(samples[0]["total_candidate_shots"], 10)
        self.assertEqual(samples[0]["sampled_candidate_count"], 4)

    def test_alignment_review_batches_every_shot_and_requires_complete_results(self):
        shots = [{
            "shot_id": f"s{i:02d}", "duration_sec": 1.0,
            "visual_brief": {"narration_excerpt": f"Narration for subject {i}", "primary_subject": f"Subject {i}"},
        } for i in range(7)]
        chapters = [{"chapter_id": "c01", "actual_duration_sec": 7.0, "shots": shots}]
        calls = []

        class FakeResponse:
            def __init__(self, body): self.body = body
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(self.body).encode()

        def fake_urlopen(req, timeout=0):
            payload = json.loads(req.data.decode())
            prompt_text = "\n".join(p.get("text", "") for p in payload["contents"][0]["parts"])
            import re
            ids = re.findall(r"SHOT_ID=(s\d+)", prompt_text)
            calls.append(ids)
            return FakeResponse({"candidates": [{"content": {"parts": [{"text": json.dumps({
                "alignment_score": 0.95,
                "shot_results": [{"shot_id": sid, "status": "PASS", "relevance_score": 0.95, "findings": []} for sid in ids],
                "summary": "All sampled shots match their narration.",
            })}]}}]})

        def fake_ffmpeg(args, check=False):
            Path(args[-1]).write_bytes(b"jpeg")
            return type("R", (), {"returncode": 0})()

        with tempfile.TemporaryDirectory() as td, \
             patch("uim_engine_v2.qa.multimodal_review.subprocess.run", side_effect=fake_ffmpeg), \
             patch.object(multimodal_review, "_eligible_vision_models", return_value=["test-vision-model"]), \
             patch("uim_engine_v2.qa.multimodal_review.urllib.request.urlopen", side_effect=fake_urlopen):
            result = run_multimodal_alignment_review(
                video_path=Path(td) / "episode.mp4", chapters=chapters, out_dir=Path(td),
                enabled=True, api_key="test-key", batch_size=4,
            )

        self.assertEqual(len(calls), 2)
        self.assertEqual(sum(len(batch) for batch in calls), 7)
        self.assertEqual(result["samples_evaluated"], 7)
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(result["status"], "PASS")

    def test_start_offset_accounts_for_opening_bookend(self):
        chapters = [{"chapter_id": "c01", "actual_duration_sec": 4.0, "shots": [
            {"shot_id": "s01", "duration_sec": 4.0, "visual_brief": {"narration_excerpt": "Cyprus history."}},
        ]}]
        def fake_run(args, check=False):
            Path(args[-1]).write_bytes(b"jpeg")
            class Result:
                returncode = 0
            return Result()
        with tempfile.TemporaryDirectory() as td, patch("uim_engine_v2.qa.multimodal_review.subprocess.run", side_effect=fake_run):
            samples = sample_frames_for_shots(Path(td) / "episode.mp4", chapters, Path(td) / "frames", start_offset_sec=3.0)
        self.assertEqual(samples[0]["timestamp_sec"], 5.0)

    def test_missing_api_key_returns_honest_hold(self):
        with tempfile.TemporaryDirectory() as td:
            result = run_multimodal_alignment_review(
                video_path=Path(td) / "missing.mp4", chapters=[], out_dir=Path(td),
                enabled=True, api_key="",
            )
        self.assertEqual(result["status"], "HOLD")
        self.assertEqual(result["reason"], "gemini_api_key_unavailable")


if __name__ == "__main__":
    unittest.main()
