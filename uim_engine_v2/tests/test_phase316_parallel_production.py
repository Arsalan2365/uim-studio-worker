"""Phase 3.16 tests for defect fixes, parallel chapter checkpointing, and assembly."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np
from PIL import Image

from uim_engine_v2.orchestration.parallel_chapter_producer import (
    assemble_chapters,
    render_chapter_job,
)
from uim_engine_v2.orchestration.render_chapter_worker import dispatch_executable_shot_frame
from uim_engine_v2.planning.scene_planner import build_executable_scene_plan
from uim_engine_v2.planning.topic_engine import get_category_profile

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_short_wav(path: Path, duration_sec: float = 1.0, sr: int = 16000) -> None:
    n = int(duration_sec * sr)
    t = np.arange(n, dtype=np.float32) / sr
    samples = (np.sin(2.0 * np.pi * 220.0 * t) * 0.25 * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())


class TestPhase316ParallelProduction(unittest.TestCase):
    def test_defect_1_and_4_clean_title_and_threejs_isolation(self) -> None:
        cs = get_category_profile("space").color_system
        # Bright white plate tests adaptive dark top scrim (defect 2) without error
        bright_plate = Image.new("RGB", (320, 180), (242, 242, 242))
        img, backend, note = dispatch_executable_shot_frame(
            shot={
                "shot_id": "s_bright",
                "visual_technique": "archival_footage",
                "treatment": "archival_hero_image",
                "description": "Unlike previous craft, this carries a gold disc.",
                "title": "",
                "visual_action": {"action_type": "archival_examine_reconstruct", "params": {"subject": "Unlike"}},
                "provenance": {"source_type": "archival_real", "is_ai_reconstruction": False},
            },
            color_system=cs,
            progress=0.5,
            width=320,
            height=180,
            primary_plate=bright_plate,
        )
        self.assertEqual(backend, "editorial_renderer")
        # Top scrim should visibly darken the bright 242-luminance top band
        top_mean = float(np.asarray(img.convert("L").crop((0, 0, 320, 36)), dtype=np.float32).mean())
        self.assertLess(top_mean, 225.0)

        # Defect 4: Phase 3.12 Three.js remains explicitly isolated
        _, b3d, n3d = dispatch_executable_shot_frame(
            shot={
                "shot_id": "s_3d",
                "visual_technique": "scene_3d",
                "description": "Bronze gearwheel assembly.",
                "renderer_compat": {"phase312": {"threejs_scene_id": "engineering", "render_backend": "threejs"}},
            },
            color_system=cs,
            progress=0.3,
            width=320,
            height=180,
        )
        self.assertEqual(b3d, "phase311_engineering_gear_3d")
        self.assertIn("threejs_isolated=true", n3d)

    def test_checkpoint_resume_and_deterministic_assembly(self) -> None:
        ep = json.loads((_REPO_ROOT / "episodes" / "antikythera_mechanism_5min.json").read_text(encoding="utf-8"))
        plan = build_executable_scene_plan(ep, run_preflight=False)
        # Trim to 2 chapters x 2 shots for fast unit test
        plan["chapters"] = [
            {"chapter_id": plan["chapters"][0]["chapter_id"], "shots": plan["chapters"][0]["shots"][:2]},
            {"chapter_id": plan["chapters"][1]["chapter_id"], "shots": plan["chapters"][1]["shots"][:2]},
        ]
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            wav1 = td_p / "c01.wav"
            wav2 = td_p / "c02.wav"
            _make_short_wav(wav1, 0.8)
            _make_short_wav(wav2, 0.8)

            q1 = render_chapter_job(
                plan=plan,
                chapter_id=plan["chapters"][0]["chapter_id"],
                chapter_index=0,
                audio_wav=wav1,
                bundle_dirs=[_REPO_ROOT / "assets" / "antikythera_verified"],
                out_dir=td_p / "ch1",
                width=320,
                height=180,
                fps=12,
            )
            self.assertEqual(q1["status"], "PASS")
            self.assertFalse(q1["cache_hit"])

            # Second invocation with identical WAV hits checkpoint cache
            q1_cached = render_chapter_job(
                plan=plan,
                chapter_id=plan["chapters"][0]["chapter_id"],
                chapter_index=0,
                audio_wav=wav1,
                bundle_dirs=[_REPO_ROOT / "assets" / "antikythera_verified"],
                out_dir=td_p / "ch1",
                width=320,
                height=180,
                fps=12,
            )
            self.assertTrue(q1_cached["cache_hit"])

            q2 = render_chapter_job(
                plan=plan,
                chapter_id=plan["chapters"][1]["chapter_id"],
                chapter_index=1,
                audio_wav=wav2,
                bundle_dirs=[_REPO_ROOT / "assets" / "antikythera_verified"],
                out_dir=td_p / "ch2",
                width=320,
                height=180,
                fps=12,
            )
            self.assertEqual(q2["status"], "PASS")

            final_qa = assemble_chapters(
                chapter_qas=[q2, q1],  # out-of-order input verifies deterministic chapter_index sort
                out_dir=td_p / "final",
                episode_id="antikythera_test",
            )
            self.assertEqual(final_qa["status"], "PASS")
            self.assertEqual(final_qa["chapter_count"], 2)
            self.assertTrue(Path(final_qa["final_mp4_path"]).exists())
            self.assertEqual(final_qa["gemini_tts_calls_made"], 0)


if __name__ == "__main__":
    unittest.main()
