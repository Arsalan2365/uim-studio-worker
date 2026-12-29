"""Phase 3.9.2 Regression Tests: AAC True-Peak Safety, EBU R128 Verification,
Honest Multimodal Review HOLD, and Universal Visual Repetition Audit.
"""

from __future__ import annotations

import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave

import numpy as np

from uim_engine_v2.audio.audio_pipeline import (
    DEFAULT_NORMALIZATION_CEILING_DBTP,
    DEFAULT_NORMALIZATION_TARGET_LUFS,
    DELIVERY_LUFS_MAX,
    DELIVERY_LUFS_MIN,
    DELIVERY_TRUE_PEAK_LIMIT_DBTP,
    generate_ambient_bed_wav,
    measure_ebur128,
    mix_narration_and_music,
)
from uim_engine_v2.qa.multimodal_review import run_multimodal_alignment_review
from uim_engine_v2.qa.viewer_experience import audit_visual_repetition, evaluate_viewer_experience


def _write_transient_narration_wav(path: Path, *, duration_sec: float = 4.0, sr: int = 48000) -> Path:
    """Create a realistic transient-rich narration-like WAV with hot peaks near 0 dBFS."""
    n = int(round(duration_sec * sr))
    t = np.arange(n, dtype=np.float64) / sr
    # Speech-like harmonic bursts modulated with sharp plosive transients
    carrier = (
        0.55 * np.sin(2.0 * math.pi * 165.0 * t)
        + 0.30 * np.sin(2.0 * math.pi * 330.0 * t)
        + 0.15 * np.sin(2.0 * math.pi * 1240.0 * t)
    )
    envelope = 0.25 + 0.70 * (0.5 + 0.5 * np.sin(2.0 * math.pi * 2.7 * t)) ** 2
    sig = carrier * envelope
    # Add sharp transient spikes that provoke inter-sample AAC overshoot
    for idx in range(int(sr * 0.25), n, int(sr * 0.45)):
        sig[idx : min(n, idx + 48)] = 0.99
    stereo = np.stack([sig, sig], axis=1)
    pcm = (np.clip(stereo, -0.995, 0.995) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


class TestPhase392AudioAndReview(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required for real AAC regression tests")
    def test_real_aac_mix_meets_strict_decoded_true_peak_and_lufs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            vox_wav = _write_transient_narration_wav(root / "vox.wav", duration_sec=4.0)
            video_in = root / "in.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=0x10141c:s=320x180:r=24:d=4",
                    "-i", str(vox_wav),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    "-shortest", str(video_in),
                ],
                check=True,
            )
            music_wav = generate_ambient_bed_wav(root / "music.wav", duration_sec=5.0)
            video_out = root / "out.mp4"

            qa = mix_narration_and_music(
                video_in=video_in,
                music_wav=music_wav,
                video_out=video_out,
            )

            # Verify explicit, non-contradictory QA schema
            self.assertEqual(qa["normalization_target_lufs"], DEFAULT_NORMALIZATION_TARGET_LUFS)
            self.assertEqual(qa["normalization_ceiling_dbtp"], DEFAULT_NORMALIZATION_CEILING_DBTP)
            self.assertEqual(qa["delivery_true_peak_limit_dbtp"], DELIVERY_TRUE_PEAK_LIMIT_DBTP)
            self.assertEqual(qa["ok"], qa["final_audio_pass"])
            self.assertEqual(qa["loudness_i_lufs"], qa["measured_integrated_lufs"])
            self.assertEqual(qa["true_peak_dbtp"], qa["measured_true_peak_dbtp"])
            self.assertIsNotNone(qa["pre_encode_true_peak_dbtp"])
            self.assertGreaterEqual(len(qa["correction_attempts"]), 1)

            # Independent decoded EBU R128 verification on the actual final AAC MP4
            ind = measure_ebur128(video_out)
            self.assertTrue(ind["ok"], f"ebur128 failed: {ind}")
            self.assertTrue(qa["final_audio_pass"], f"audio QA failed: {qa}")
            self.assertLessEqual(ind["true_peak_dbtp"], DELIVERY_TRUE_PEAK_LIMIT_DBTP)
            self.assertGreaterEqual(ind["integrated_lufs"], DELIVERY_LUFS_MIN)
            self.assertLessEqual(ind["integrated_lufs"], DELIVERY_LUFS_MAX)

    def test_multimodal_review_honest_hold_when_disabled_or_no_key(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            res_disabled = run_multimodal_alignment_review(
                video_path=Path(td) / "missing.mp4",
                chapters=[],
                out_dir=Path(td),
                enabled=False,
            )
            self.assertFalse(res_disabled["ok"])
            self.assertEqual(res_disabled["status"], "HOLD")
            self.assertIn("disabled", res_disabled["reason"])

            res_no_key = run_multimodal_alignment_review(
                video_path=Path(td) / "missing.mp4",
                chapters=[],
                out_dir=Path(td),
                enabled=True,
                api_key="",
            )
            self.assertFalse(res_no_key["ok"])
            self.assertEqual(res_no_key["status"], "HOLD")
            self.assertEqual(res_no_key["reason"], "gemini_api_key_unavailable")

    def test_visual_repetition_audit_flags_unjustified_but_allows_motif(self) -> None:
        shots_bad = [
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_id": "a1", "treatment": "hero"},
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_id": "a1", "treatment": "evidence"},
            {"chapter_id": "c02", "duration_sec": 6.0, "asset_id": "a1", "treatment": "quote"},
            {"chapter_id": "c03", "duration_sec": 6.0, "asset_id": "a1", "treatment": "timeline"},
        ]
        rep_bad = audit_visual_repetition(shots_bad)
        self.assertFalse(rep_bad["ok"])
        self.assertGreaterEqual(len(rep_bad["adjacent_repeats"]), 1)
        self.assertGreaterEqual(len(rep_bad["episode_excess"]), 1)

        shots_motif = [
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_id": "a1", "treatment": "hero", "is_recurring_motif": True, "narrative_justification": "opening anchor"},
            {"chapter_id": "c01", "duration_sec": 6.0, "asset_id": "a2", "treatment": "evidence"},
            {"chapter_id": "c02", "duration_sec": 6.0, "asset_id": "a1", "treatment": "diagram", "is_recurring_motif": True, "narrative_justification": "callback motif"},
        ]
        rep_ok = audit_visual_repetition(shots_motif)
        self.assertTrue(rep_ok["ok"])
        self.assertEqual(rep_ok["unjustified_issue_count"], 0)

        vx = evaluate_viewer_experience(
            plan_shots=shots_bad,
            asset_isolation_report={"isolated": True, "violation_count": 0},
        )
        q6 = next(q for q in vx["questions"] if q["id"] == "vx_06_no_unwanted_repetition_or_leakage")
        self.assertEqual(q6["status"], "HOLD")


if __name__ == "__main__":
    unittest.main()
