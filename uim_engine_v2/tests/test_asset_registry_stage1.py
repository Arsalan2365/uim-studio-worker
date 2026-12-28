"""Automated unit tests for UIM V2 Stage 1 — Asset Registry & Evidence Guard."""

from __future__ import annotations

import io
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

_SCHEME = "https"
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from uim_engine_v2.acquisition import (  # noqa: E402
    AssetRegistry,
    DuplicateAssetError,
    FailedAcquisition,
    ReusableRegion,
    AssetRecord,
    check_evidence_policy,
    validate_asset_record,
    validate_manifest,
)


def _make_png(color=(120, 90, 60), accent=(220, 180, 90), size=(320, 180)) -> bytes:
    im = Image.new("RGB", size, color)
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, size[0] - 20, size[1] - 20], outline=accent, width=6)
    d.line([0, size[1] // 2, size[0], size[1] // 2], fill=accent, width=4)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _base_record(asset_id: str = "ast_001", **overrides) -> AssetRecord:
    defaults = dict(
        asset_id=asset_id,
        source_provider="wikimedia_commons",
        source_url=f"{_SCHEME}://example.org/assets/example.png",
        source_page_url=f"{_SCHEME}://example.org/archive/File:Example.png",
        retrieved_at_utc="2026-12-28T07:45:00Z",
        asset_type="archival_photo",
        authenticity_class="archival",
        license_status="public_domain",
        license_evidence="Wikimedia extmetadata: Public domain",
        attribution_text="Unknown photographer (Public Domain)",
        source_verification_status="verified",
        mime_type="image/png",
        reusable_regions=[ReusableRegion(region_id="r1", label="Main structure", bbox=(0.1, 0.1, 0.5, 0.6))],
    )
    defaults.update(overrides)
    return AssetRecord(**defaults)


class TestStage1AssetRegistry(unittest.TestCase):
    def test_valid_asset_and_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_valid", Path(td))
            rec = reg.register_bytes(_base_record(), _make_png())
            self.assertEqual(rec.width, 320)
            self.assertEqual(rec.height, 180)
            self.assertEqual(len(rec.sha256), 64)
            self.assertIsNotNone(rec.dhash)
            self.assertEqual(validate_manifest(reg.manifest), [])
            self.assertEqual(reg.verify_immutability(), [])

    def test_missing_provenance_rejected(self):
        rec = _base_record(source_url="", source_page_url="", retrieved_at_utc="")
        errs = validate_asset_record(rec)
        self.assertIn("missing_source_url", errs)
        self.assertIn("missing_source_page_url", errs)
        self.assertIn("missing_retrieved_at_utc", errs)

    def test_unknown_license_cannot_be_verified(self):
        rec = _base_record(license_status="unknown", license_evidence="not found", source_verification_status="verified")
        errs = validate_asset_record(rec)
        self.assertIn("unknown_license_cannot_be_fully_verified", errs)
        rec_ok = _base_record(license_status="unknown", license_evidence="not found", source_verification_status="uncertain")
        self.assertEqual(validate_asset_record(rec_ok), [])

    def test_missing_attribution_rejected_for_cc_by(self):
        rec = _base_record(license_status="cc_by_sa", attribution_text="")
        codes = [v.code for v in check_evidence_policy(rec)]
        self.assertIn("missing_required_attribution", codes)
        self.assertIn("missing_attribution", codes)

    def test_exact_duplicate_sha256_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_dup", Path(td))
            raw = _make_png()
            reg.register_bytes(_base_record("ast_1"), raw)
            with self.assertRaises(DuplicateAssetError):
                reg.register_bytes(_base_record("ast_2"), raw)
            self.assertEqual(len(reg.manifest.assets), 1)
            self.assertEqual(len(reg.manifest.rejected_duplicates), 1)

    def test_near_duplicate_dhash_warns_only(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_near", Path(td), dhash_warn_threshold=6)
            img_a = _make_png(color=(120, 90, 60), accent=(220, 180, 90))
            # Nearly identical image (1 pixel tweak -> different SHA-256, identical dHash)
            im = Image.open(io.BytesIO(img_a))
            im.putpixel((0, 0), (121, 90, 60))
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            img_b = buf.getvalue()

            reg.register_bytes(_base_record("ast_a"), img_a)
            rec_b = reg.register_bytes(_base_record("ast_b"), img_b)
            self.assertEqual(len(reg.manifest.assets), 2)
            self.assertTrue(any("near_duplicate_dhash_warning" in w for w in rec_b.warnings))

    def test_ai_reconstruction_requires_disclosure(self):
        bad = _base_record(
            source_provider="cloudflare_flux",
            authenticity_class="ai_reconstruction",
            license_status="proprietary_generated",
            license_evidence="Generated internally",
            disclosure_required=False,
            disclosure_label="",
        )
        codes = [v.code for v in check_evidence_policy(bad)]
        self.assertIn("ai_reconstruction_missing_disclosure_required_flag", codes)
        self.assertIn("ai_reconstruction_missing_disclosure_label", codes)

        good = _base_record(
            source_provider="cloudflare_flux",
            authenticity_class="ai_reconstruction",
            license_status="proprietary_generated",
            license_evidence="Generated internally",
            disclosure_required=True,
            disclosure_label="AI RECONSTRUCTION · c. 1453",
        )
        self.assertEqual(check_evidence_policy(good), [])

    def test_invalid_authenticity_claims_blocked(self):
        bad = _base_record(
            source_provider="nano_banana_api",
            authenticity_class="primary_source",
            claimed_primary=True,
            disclosure_required=False,
            disclosure_label="",
        )
        codes = [v.code for v in check_evidence_policy(bad)]
        self.assertIn("synthetic_provider_labeled_authentic", codes)
        self.assertIn("synthetic_provider_missing_disclosure", codes)

        bad_ai = _base_record(
            source_provider="custom",
            authenticity_class="ai_reconstruction",
            claimed_primary=True,
            disclosure_required=True,
            disclosure_label="AI RECONSTRUCTION",
        )
        self.assertIn("invalid_authenticity_claim", [v.code for v in check_evidence_policy(bad_ai)])

    def test_failed_acquisition_recorded_explicitly(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_fail", Path(td))
            reg.record_failure(
                FailedAcquisition(
                    source_provider="wikimedia_commons",
                    query="missing_item",
                    source_url=f"{_SCHEME}://example.org/api/missing",
                    reason="HTTP 429 rate limited",
                    metadata_missing=["LicenseShortName", "Artist"],
                )
            )
            d = reg.manifest.to_dict()
            self.assertEqual(d["failed_acquisition_count"], 1)
            self.assertEqual(d["failed_acquisitions"][0]["reason"], "HTTP 429 rate limited")

    def test_original_file_immutability_and_readonly_mode(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_imm", Path(td))
            raw = _make_png()
            rec = reg.register_bytes(_base_record(), raw)
            orig_path = Path(rec.local_original_path)
            self.assertEqual(orig_path.read_bytes(), raw)
            mode = stat.S_IMODE(os.stat(orig_path).st_mode)
            # Read-only bits only (no write bits set)
            self.assertEqual(mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH), 0)
            self.assertEqual(reg.verify_immutability(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
