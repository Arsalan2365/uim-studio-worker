"""Phase 3.8.2 hardening tests: zero hardcoded QA, corrupt-artifact resume rejection, duration accuracy."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from uim_engine_v2.editing.universal_pipeline import (
    compute_duration_accuracy,
    revalidate_chapter_checkpoint,
    verify_chapter_assets_and_duplicates,
)
from uim_engine_v2.orchestration import ChapterState


class TestPhase382Hardening(unittest.TestCase):
    def test_missing_provenance_never_returns_hardcoded_one(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            res = verify_chapter_assets_and_duplicates(
                [{"chapter_id": "c01", "asset_file": "missing.jpg"}],
                Path(td),
            )
            self.assertEqual(res["visual_relevance_ratio"], 0.0)
            self.assertFalse(res["provenance_loaded"])

    def test_duplicate_plates_measured_by_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            data = b"verified-image-bytes-12345"
            sha = hashlib.sha256(data).hexdigest()
            (d / "a.jpg").write_bytes(data)
            (d / "b.jpg").write_bytes(data)  # exact duplicate content
            (d / "asset_provenance.json").write_text(
                json.dumps({
                    "assets": [
                        {"file": "a.jpg", "sha256": sha, "source_url": "https://nasa.gov/a", "license": "PD", "verified": True},
                        {"file": "b.jpg", "sha256": sha, "source_url": "https://nasa.gov/b", "license": "PD", "verified": True},
                    ]
                })
            )
            res = verify_chapter_assets_and_duplicates(
                [{"chapter_id": "c01", "asset_file": "a.jpg"}, {"chapter_id": "c02", "asset_file": "b.jpg"}],
                d,
            )
            self.assertEqual(res["duplicate_plates"], 1)
            self.assertEqual(res["visual_relevance_ratio"], 1.0)

    def test_corrupt_artifact_rejected_by_revalidate_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            wav = d / "c01.wav"
            mp4 = d / "c01.mp4"
            wav.write_bytes(b"RIFF_ORIGINAL_WAV")
            mp4.write_bytes(b"FTYP_ORIGINAL_MP4")
            ch = ChapterState(
                chapter_id="c01",
                chapter_index=0,
                title="Test",
                target_duration_sec=30.0,
                renderer="cosmic_diagram",
                status="qa_passed",
                wav_path=str(wav),
                mp4_path=str(mp4),
                wav_sha256=hashlib.sha256(wav.read_bytes()).hexdigest(),
                mp4_sha256=hashlib.sha256(mp4.read_bytes()).hexdigest(),
            )
            # Corrupt 1 byte of the cached MP4
            mp4.write_bytes(b"FTYP_CORRUPTED_MP4")
            ok, reason = revalidate_chapter_checkpoint(ch)
            self.assertFalse(ok)
            self.assertEqual(reason, "mp4_sha256_mismatch")

    def test_duration_accuracy_detects_short_narration(self) -> None:
        acc_short = compute_duration_accuracy(90.0, 69.792)
        self.assertFalse(acc_short["within_tolerance"])
        self.assertLess(acc_short["deviation_pct"], -15.0)
        acc_ok = compute_duration_accuracy(90.0, 88.5)
        self.assertTrue(acc_ok["within_tolerance"])

    def test_jwst_verified_assets_exist_with_provenance(self) -> None:
        root = Path(__file__).resolve().parents[2]
        assets_dir = root / "assets/jwst_verified"
        if not assets_dir.is_dir():
            self.skipTest("assets/jwst_verified not present in checkout")
        spec = json.loads((root / "episodes/jwst_cosmic_origins_5min.json").read_text())
        res = verify_chapter_assets_and_duplicates(spec["chapters"], assets_dir)
        self.assertEqual(res["visual_relevance_ratio"], 1.0)
        self.assertEqual(res["duplicate_plates"], 0)


if __name__ == "__main__":
    unittest.main()
