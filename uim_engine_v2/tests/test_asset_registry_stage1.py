"""Automated unit tests for UIM V2 Stage 1.1 — Hardened Asset Registry & Evidence Guard."""

from __future__ import annotations

import inspect
import io
import json
import os
import stat
import sys
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

_SCHEME = "https"
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from uim_engine_v2.acquisition import (  # noqa: E402
    AssetRegistry,
    AssetRecord,
    CatalogReference,
    ContentValidationError,
    DuplicateAssetError,
    PathTraversalError,
    compute_sha256,
    resolve_safe_storage_path,
    FailedAcquisition,
    ReusableRegion,
    check_evidence_policy,
    validate_asset_record,
    validate_catalog_reference,
    validate_manifest,
)
from uim_engine_v2.acquisition.connectors import (  # noqa: E402
    DownloadSizeLimitError,
    MalformedResponseError,
    http_get_bytes,
    http_get_json,
    list_natural_earth_datasets,
    search_nasa_images,
    search_noaa_catalog,
    search_wikimedia_commons,
)
from uim_engine_v2.acquisition.registry import _atomic_write_bytes  # noqa: E402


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
        asset_type="archival_media",
        authenticity_class="archival",
        license_status="public_domain",
        license_evidence="Wikimedia extmetadata: Public domain",
        attribution_text="Unknown photographer (Public Domain)",
        source_verification_status="partial",
        mime_type="image/png",
        reusable_regions=[ReusableRegion(region_id="r1", label="Main structure", bbox=(0.1, 0.1, 0.5, 0.6))],
    )
    defaults.update(overrides)
    return AssetRecord(**defaults)


def _base_catalog(ref_id: str = "cat_001", **overrides) -> CatalogReference:
    defaults = dict(
        reference_id=ref_id,
        source_provider="natural_earth",
        title="Natural Earth 1:50m Coastline",
        source_url=f"{_SCHEME}://example.org/ne_50m_coastline.zip",
        source_page_url=f"{_SCHEME}://example.org/downloads/50m-coastline/",
        retrieved_at_utc="2026-12-28T07:45:00Z",
        asset_type="map_dataset",
        authenticity_class="dataset",
        license_status="public_domain",
        license_evidence="Natural Earth public domain terms (unfetched pointer).",
        attribution_text="Made with Natural Earth.",
        source_verification_status="unverified",
        expected_mime_type="application/zip",
    )
    defaults.update(overrides)
    return CatalogReference(**defaults)


class _FakeResp:
    def __init__(self, body: bytes, headers: dict[str, str] | None = None):
        self._body = body
        self.headers = Message()
        for k, v in (headers or {}).items():
            self.headers[k] = v

    def read(self, n: int = -1) -> bytes:
        return self._body if n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestStage11AssetRegistry(unittest.TestCase):
    def test_valid_asset_relative_path_and_readonly_bits(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_valid", Path(td))
            rec = reg.register_bytes(_base_record(), _make_png())
            self.assertFalse(rec.local_original_path.startswith("/"))
            self.assertTrue(rec.local_original_path.startswith("originals/"))
            self.assertEqual(rec.width, 320)
            self.assertEqual(rec.height, 180)
            self.assertEqual(validate_manifest(reg.manifest), [])
            self.assertEqual(reg.verify_integrity(), [])
            mode = stat.S_IMODE(os.stat(reg.resolve_path(rec)).st_mode)
            self.assertEqual(mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH), 0)

    def test_schema_url_iso_sha_and_bool_confidence_validation(self):
        bad = _base_record(
            source_url="not-a-url",
            source_page_url="ftp://example.org/file",
            retrieved_at_utc="2026-99-99",
            sha256="z" * 64,
            ai_confidence=True,  # type: ignore[arg-type]
            reusable_regions=[ReusableRegion(region_id="r_bad", label="Bad", bbox=(0.8, 0.8, 0.5, 0.5))],
        )
        errs = validate_asset_record(bad)
        self.assertIn("invalid_or_missing_source_url", errs)
        self.assertIn("invalid_or_missing_source_page_url", errs)
        self.assertIn("invalid_or_missing_retrieved_at_utc", errs)
        self.assertIn("invalid_sha256_format", errs)
        self.assertIn("invalid_ai_confidence_type", errs)
        self.assertIn("region_bbox_out_of_bounds:r_bad", errs)

    def test_restricted_license_and_missing_evidence_rejected(self):
        restricted = _base_record(license_status="restricted", source_verification_status="verified")
        codes = [v.code for v in check_evidence_policy(restricted)]
        self.assertIn("restricted_license", codes)
        self.assertIn("restricted_license_cannot_be_verified", codes)

        no_ev = _base_record(license_status="cc_by", license_evidence="", attribution_text="Alice")
        codes2 = [v.code for v in check_evidence_policy(no_ev)]
        self.assertIn("missing_license_evidence", codes2)

    def test_corrupt_image_empty_and_mime_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_content", Path(td))
            with self.assertRaises(ContentValidationError):
                reg.register_bytes(_base_record("ast_empty"), b"")
            with self.assertRaises(ContentValidationError):
                reg.register_bytes(_base_record("ast_html", mime_type="image/jpeg"), b"<html><body>404</body></html>")
            with self.assertRaises(ContentValidationError):
                reg.register_bytes(_base_record("ast_corrupt", mime_type="image/png"), b"\x89PNG\r\n\x1a\nGARBAGE")
            self.assertEqual(len(reg.manifest.acquired_assets), 0)
            self.assertGreaterEqual(len(reg.manifest.rejected_assets), 2)

    def test_duplicate_ids_and_sha256_and_dhash_warning(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_dup", Path(td), dhash_warn_threshold=6)
            img_a = _make_png()
            im = Image.open(io.BytesIO(img_a))
            im.putpixel((0, 0), (121, 90, 60))
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            img_b = buf.getvalue()

            reg.register_bytes(_base_record("ast_1"), img_a)
            with self.assertRaises(DuplicateAssetError):
                reg.register_bytes(_base_record("ast_1"), img_b)  # duplicate ID
            with self.assertRaises(DuplicateAssetError):
                reg.register_bytes(_base_record("ast_2"), img_a)  # duplicate SHA-256
            rec_b = reg.register_bytes(_base_record("ast_near"), img_b)  # near-dup warns only
            self.assertEqual(len(reg.manifest.acquired_assets), 2)
            self.assertTrue(any("near_duplicate_dhash_warning" in w for w in rec_b.warnings))
            self.assertEqual(len(reg.manifest.rejected_assets), 2)

    def test_restart_persistence_and_tampered_file_detection(self):
        with tempfile.TemporaryDirectory() as td:
            raw = _make_png()
            reg1 = AssetRegistry("job_persist", Path(td))
            rec = reg1.register_bytes(_base_record("ast_p1"), raw)
            reg1.register_catalog_reference(_base_catalog("cat_p1"))
            reg1.save_manifest()

            # Reload registry against same storage_dir
            reg2 = AssetRegistry("job_persist", Path(td))
            self.assertEqual(len(reg2.manifest.acquired_assets), 1)
            self.assertEqual(len(reg2.manifest.catalog_references), 1)
            with self.assertRaises(DuplicateAssetError):
                reg2.register_bytes(_base_record("ast_p2"), raw)

            # Tamper with file on disk (owner can chmod + overwrite)
            orig = reg2.resolve_path(rec)
            os.chmod(orig, 0o644)
            orig.write_bytes(b"tampered")
            errs = reg2.verify_integrity()
            self.assertIn("ast_p1:sha256_mismatch", errs)
            self.assertIn("ast_p1:original_file_writable", errs)

    def test_atomic_write_failure_cleans_temp_file(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "target.bin"
            with mock.patch("os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    _atomic_write_bytes(dest, b"payload")
            self.assertFalse(dest.exists())
            self.assertEqual(list(Path(td).glob(".tmp_*")), [])

    def test_catalog_reference_separation_and_unverified_rule(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_sep", Path(td))
            reg.register_catalog_reference(_base_catalog("cat_1"))
            d = reg.manifest.to_dict()
            self.assertEqual(d["acquired_asset_count"], 0)
            self.assertEqual(d["catalog_reference_count"], 1)

            bad_cat = _base_catalog("cat_bad", source_verification_status="verified")
            self.assertIn("unfetched_catalog_cannot_be_verified", validate_catalog_reference(bad_cat))
            with self.assertRaises(ValueError):
                reg.register_catalog_reference(bad_cat)

    def test_ai_reconstruction_and_invalid_authenticity_claims(self):
        bad_ai = _base_record(
            source_provider="cloudflare_flux",
            authenticity_class="primary_source",
            claimed_primary=True,
            disclosure_required=False,
            disclosure_label="",
        )
        codes = [v.code for v in check_evidence_policy(bad_ai)]
        self.assertIn("synthetic_provider_labeled_authentic", codes)
        self.assertIn("synthetic_provider_missing_disclosure", codes)

        good_ai = _base_record(
            source_provider="cloudflare_flux",
            authenticity_class="ai_reconstruction",
            license_status="proprietary_generated",
            license_evidence="Internal generation log",
            disclosure_required=True,
            disclosure_label="AI RECONSTRUCTION · c. 1453",
        )
        self.assertEqual(check_evidence_policy(good_ai), [])

    def test_http_429_retry_after_and_size_limit_and_malformed_json(self):
        hdrs = Message()
        hdrs["Retry-After"] = "0"
        err_429 = urllib.error.HTTPError(f"{_SCHEME}://example.org/x", 429, "Too Many Requests", hdrs, None)
        with mock.patch("urllib.request.urlopen", side_effect=[err_429, _FakeResp(b'{"ok": true}')]) as m:
            with mock.patch("time.sleep"):
                data = http_get_json(f"{_SCHEME}://example.org/x", min_interval_sec=0.0, max_retries=2)
        self.assertEqual(data, {"ok": True})
        self.assertEqual(m.call_count, 2)

        with mock.patch("urllib.request.urlopen", return_value=_FakeResp(b"x" * 100)):
            with self.assertRaises(DownloadSizeLimitError):
                http_get_bytes(f"{_SCHEME}://example.org/big", min_interval_sec=0.0, max_bytes=10, max_retries=0)

        with mock.patch("urllib.request.urlopen", return_value=_FakeResp(b"{not valid json")):
            with self.assertRaises(MalformedResponseError):
                http_get_json(f"{_SCHEME}://example.org/bad", min_interval_sec=0.0, max_retries=0)

    def test_wikimedia_busy_error_and_partial_status(self):
        busy = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}
        with mock.patch("uim_engine_v2.acquisition.connectors.wikimedia.http_get_json", return_value=busy):
            items, fails = search_wikimedia_commons("Antikythera")
        self.assertEqual(items, [])
        self.assertEqual(len(fails), 1)
        self.assertIn("cirrussearch-too-busy-error", fails[0]["reason"])

        ok_payload = {
            "query": {
                "pages": {
                    "1": {
                        "title": "File:Test.jpg",
                        "imageinfo": [
                            {
                                "url": f"{_SCHEME}://example.org/Test.jpg",
                                "descriptionurl": f"{_SCHEME}://example.org/File:Test.jpg",
                                "mime": "image/jpeg",
                                "width": 1600,
                                "height": 1200,
                                "extmetadata": {"LicenseShortName": {"value": "Public domain"}},
                            }
                        ],
                    }
                }
            }
        }
        with mock.patch("uim_engine_v2.acquisition.connectors.wikimedia.http_get_json", return_value=ok_payload):
            items2, fails2 = search_wikimedia_commons("Antikythera")
        self.assertEqual(fails2, [])
        self.assertEqual(items2[0].source_verification_status, "partial")

    def test_nasa_collection_resolution_and_noaa_natural_earth_catalog_status(self):
        search_payload = {
            "collection": {
                "items": [
                    {
                        "href": f"{_SCHEME}://example.org/nasa/PIA123/collection.json",
                        "data": [{"nasa_id": "PIA123", "title": "Test View", "center": "JPL"}],
                        "links": [{"href": f"{_SCHEME}://example.org/nasa/PIA123~small.jpg"}],
                    }
                ]
            }
        }
        collection_list = [
            f"{_SCHEME}://example.org/nasa/PIA123~small.jpg",
            f"{_SCHEME}://example.org/nasa/PIA123~large.jpg",
            f"{_SCHEME}://example.org/nasa/PIA123~orig.jpg",
        ]
        with mock.patch(
            "uim_engine_v2.acquisition.connectors.nasa_noaa.http_get_json",
            side_effect=[search_payload, collection_list],
        ):
            items, fails = search_nasa_images("Istanbul", limit=1)
        self.assertEqual(fails, [])
        self.assertTrue(items[0].source_url.endswith("~orig.jpg"))
        self.assertEqual(items[0].warnings, [])
        self.assertEqual(items[0].source_verification_status, "partial")

        # Fallback to thumbnail emits explicit warning
        with mock.patch(
            "uim_engine_v2.acquisition.connectors.nasa_noaa.http_get_json",
            side_effect=[search_payload, [f"{_SCHEME}://example.org/nasa/PIA123~small.jpg"]],
        ):
            items_fb, _ = search_nasa_images("Istanbul", limit=1)
        self.assertTrue(any("fallback_thumbnail_only" in w for w in items_fb[0].warnings))

        noaa_items, _ = search_noaa_catalog("bosphorus bathymetry")
        self.assertEqual(noaa_items[0].source_verification_status, "unverified")
        ne_items = list_natural_earth_datasets()
        self.assertTrue(all(x.source_verification_status == "unverified" for x in ne_items))
        self.assertTrue(all("naciscdn.org" in x.source_url for x in ne_items))



class TestStage111SecurityPatch(unittest.TestCase):
    def test_path_traversal_and_symlink_escape_rejected(self):
        with tempfile.TemporaryDirectory() as outer:
            outer_path = Path(outer)
            storage = outer_path / "storage"
            outside = outer_path / "outside"
            storage.mkdir()
            outside.mkdir()
            secret = outside / "outside.bin"
            secret.write_bytes(b"secret")

            reg = AssetRegistry("job_trav", storage)
            valid_file = storage / "originals" / "ok.png"
            valid_file.write_bytes(b"ok")

            # Valid relative path works
            self.assertEqual(
                reg.resolve_path(_base_record(local_original_path="originals/ok.png")),
                valid_file.resolve(),
            )

            # Parent traversal, nested traversal, absolute path, backslash, null byte
            for bad_path in (
                "../outside/outside.bin",
                "originals/../../outside/outside.bin",
                str(secret.resolve()),
                "originals\\..\\outside.bin",
                "originals/bad\x00.png",
                "",
            ):
                with self.assertRaises(PathTraversalError, msg=f"Should reject {bad_path!r}"):
                    reg.resolve_path(_base_record(local_original_path=bad_path))

            # File symlink escape inside originals/
            link_file = storage / "originals" / "escape.bin"
            os.symlink(secret, link_file)
            with self.assertRaises(PathTraversalError):
                reg.resolve_path(_base_record(local_original_path="originals/escape.bin"))

            # Directory symlink escape
            link_dir = storage / "linked_dir"
            os.symlink(outside, link_dir)
            with self.assertRaises(PathTraversalError):
                reg.resolve_path(_base_record(local_original_path="linked_dir/outside.bin"))

            # Direct helper check
            with self.assertRaises(PathTraversalError):
                resolve_safe_storage_path(storage, "..")

    def test_reload_manifest_rejects_malformed_and_preserves_valid(self):
        with tempfile.TemporaryDirectory() as outer:
            storage = Path(outer) / "storage"
            outside = Path(outer) / "outside.bin"
            outside.write_bytes(b"outside")

            reg1 = AssetRegistry("job_reload", storage)
            raw_valid = _make_png()
            valid_rec = reg1.register_bytes(_base_record("ast_good"), raw_valid)
            valid_cat = reg1.register_catalog_reference(_base_catalog("cat_good"))
            reg1.save_manifest()

            # Inject malformed/malicious entries alongside valid records
            manifest_data = json.loads(reg1.manifest_path.read_text(encoding="utf-8"))
            link_escape = storage / "originals" / "sym_escape.png"
            os.symlink(outside, link_escape)

            manifest_data["acquired_assets"].extend([
                "not_a_dict",
                {
                    **valid_rec.to_dict(),
                    "asset_id": "ast_restricted",
                    "license_status": "restricted",
                },
                {
                    **valid_rec.to_dict(),
                    "asset_id": "ast_wrong_kind",
                    "record_kind": "catalog_reference",
                },
                {
                    **valid_rec.to_dict(),
                    "asset_id": "ast_bad_sha",
                    "sha256": "1234",
                },
                {
                    **valid_rec.to_dict(),
                    "asset_id": "ast_symlink",
                    "sha256": compute_sha256(b"outside"),
                    "local_original_path": "originals/sym_escape.png",
                },
                {
                    **valid_rec.to_dict(),
                    "asset_id": "ast_missing_file",
                    "sha256": "a" * 64,
                    "local_original_path": "originals/" + ("a" * 64) + ".png",
                },
            ])
            manifest_data["catalog_references"].append({
                **valid_cat.to_dict(),
                "reference_id": "cat_evil_verified",
                "source_verification_status": "verified",
            })
            reg1.manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

            # Reload must keep valid records and quarantine every malformed entry
            reg2 = AssetRegistry("job_reload", storage)
            self.assertEqual([a.asset_id for a in reg2.manifest.acquired_assets], ["ast_good"])
            self.assertEqual([c.reference_id for c in reg2.manifest.catalog_references], ["cat_good"])
            self.assertEqual(len(reg2.reload_errors), 7)
            self.assertEqual(reg2.verify_integrity(), [])

    def test_validate_manifest_acquired_asset_integrity_and_disk_check(self):
        with tempfile.TemporaryDirectory() as outer:
            storage = Path(outer) / "storage"
            reg = AssetRegistry("job_integ", storage)
            raw = _make_png()
            good = reg.register_bytes(_base_record("ast_ok"), raw)
            # Valid Stage 1.1 record passes both schema and disk verification
            self.assertEqual(validate_manifest(reg.manifest, storage_dir=storage), [])

            # Missing SHA-256, missing path, invalid dims, missing mime, wrong kind
            bad_manifest = reg.manifest
            bad_manifest.acquired_assets.append(
                _base_record(
                    "ast_bad",
                    record_kind="catalog_reference",
                    sha256="",
                    local_original_path="",
                    mime_type="",
                    size_bytes=0,
                    width=0,
                    height=-5,
                )
            )
            errs = validate_manifest(bad_manifest)
            joined = " ".join(errs)
            for token in (
                "ast_bad:invalid_record_kind:catalog_reference",
                "ast_bad:missing_sha256",
                "ast_bad:missing_local_original_path",
                "ast_bad:missing_mime_type",
                "ast_bad:invalid_size_bytes",
            ):
                self.assertIn(token, joined)

            # Corrupt image dimensions on raster mime
            bad_manifest.acquired_assets[-1] = _base_record(
                "ast_dims",
                sha256="b" * 64,
                local_original_path="originals/" + ("b" * 64) + ".png",
                mime_type="image/png",
                size_bytes=123,
                width=0,
                height=100,
            )
            self.assertIn("ast_dims:invalid_dimensions", validate_manifest(bad_manifest))

            # Tamper file on disk and confirm validate_manifest(..., storage_dir=...) catches it
            bad_manifest.acquired_assets.pop()
            orig_path = reg.resolve_path(good)
            os.chmod(orig_path, 0o644)
            orig_path.write_bytes(b"corrupted")
            disk_errs = validate_manifest(bad_manifest, storage_dir=storage)
            self.assertIn("ast_ok:sha256_mismatch", disk_errs)

    def test_evidence_guard_bypass_removed_and_enforced(self):
        # Signature must NOT expose enforce_evidence_guard bypass flag
        sig = inspect.signature(AssetRegistry.register_bytes)
        self.assertNotIn("enforce_evidence_guard", sig.parameters)

        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_guard", Path(td))
            raw = _make_png()

            # Passing enforce_evidence_guard=False must raise TypeError
            with self.assertRaises(TypeError):
                reg.register_bytes(_base_record("ast_bypass"), raw, enforce_evidence_guard=False)  # type: ignore[call-arg]

            # Restricted license rejected in normal registry
            with self.assertRaises(ValueError):
                reg.register_bytes(_base_record("ast_res", license_status="restricted"), raw)

            # Misleading synthetic primary_source rejected in normal registry
            with self.assertRaises(ValueError):
                reg.register_bytes(
                    _base_record(
                        "ast_fake_primary",
                        source_provider="nano_banana_api",
                        authenticity_class="primary_source",
                        claimed_primary=True,
                        disclosure_required=False,
                        disclosure_label="",
                    ),
                    raw,
                )

            # Undisclosed AI reconstruction rejected in normal registry
            with self.assertRaises(ValueError):
                reg.register_bytes(
                    _base_record(
                        "ast_undisclosed_ai",
                        source_provider="cloudflare_flux",
                        authenticity_class="ai_reconstruction",
                        license_status="proprietary_generated",
                        disclosure_required=False,
                        disclosure_label="",
                    ),
                    raw,
                )

            self.assertEqual(len(reg.manifest.acquired_assets), 0)
            self.assertEqual(len(reg.manifest.rejected_assets), 3)

    def test_valid_legacy_stage1_1_manifest_reloads_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            storage = Path(td)
            reg1 = AssetRegistry("uim_v2_stage1_1_dry_run", storage)
            reg1.register_bytes(_base_record("nasa_00", source_provider="nasa_images", license_status="government_pd"), _make_png())
            reg1.register_catalog_reference(_base_catalog("cat_00_noaa_ncei", source_provider="noaa_ncei"))
            reg1.register_catalog_reference(_base_catalog("cat_01_natural_earth", source_provider="natural_earth"))
            reg1.save_manifest()

            reg2 = AssetRegistry("uim_v2_stage1_1_dry_run", storage)
            self.assertEqual(reg2.reload_errors, [])
            self.assertEqual(len(reg2.manifest.acquired_assets), 1)
            self.assertEqual(len(reg2.manifest.catalog_references), 2)
            self.assertEqual(validate_manifest(reg2.manifest, storage_dir=storage), [])



class TestStage112SecurityCompletion(unittest.TestCase):
    def test_direct_restricted_and_synthetic_primary_in_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_direct_pol", Path(td))
            raw = _make_png()
            good = reg.register_bytes(_base_record("ast_good"), raw)

            # Directly mutate manifest.acquired_assets to bypass register_bytes()
            reg.manifest.acquired_assets.append(
                _base_record(
                    "ast_direct_restricted",
                    license_status="restricted",
                    source_verification_status="partial",
                    sha256="1" * 64,
                    local_original_path="originals/" + ("1" * 64) + ".png",
                    size_bytes=len(raw),
                    width=320,
                    height=180,
                )
            )
            reg.manifest.acquired_assets.append(
                _base_record(
                    "ast_unlisted_ai_gen",
                    source_provider="custom_generator_xyz",
                    authenticity_class="primary_source",
                    license_status="proprietary_generated",
                    license_evidence="Generated internally",
                    claimed_primary=True,
                    disclosure_required=False,
                    disclosure_label="",
                    sha256="2" * 64,
                    local_original_path="originals/" + ("2" * 64) + ".png",
                    size_bytes=len(raw),
                    width=320,
                    height=180,
                )
            )
            reg.manifest.acquired_assets.append(
                _base_record(
                    "ast_contradictory_label",
                    source_provider="archive_org",
                    authenticity_class="archival",
                    disclosure_required=True,
                    disclosure_label="AI RECONSTRUCTION · c. 1453",
                    sha256="3" * 64,
                    local_original_path="originals/" + ("3" * 64) + ".png",
                    size_bytes=len(raw),
                    width=320,
                    height=180,
                )
            )
            errs = " ".join(validate_manifest(reg.manifest))
            self.assertIn("ast_direct_restricted:restricted_license", errs)
            self.assertIn("ast_unlisted_ai_gen:contradictory_generated_license_authenticity", errs)
            self.assertIn("ast_unlisted_ai_gen:generated_asset_missing_disclosure", errs)
            self.assertIn("ast_contradictory_label:contradictory_disclosure_authenticity", errs)
            self.assertNotIn(good.asset_id + ":", errs)

    def test_reload_mime_and_size_mismatch_and_rejection_dedup(self):
        with tempfile.TemporaryDirectory() as td:
            storage = Path(td)
            reg1 = AssetRegistry("job_rm", storage)
            raw = _make_png()
            rec = reg1.register_bytes(_base_record("ast_ok"), raw)
            reg1.save_manifest()

            data = json.loads(reg1.manifest_path.read_text(encoding="utf-8"))
            # Inject size mismatch and mime mismatch pointing at the real file
            data["acquired_assets"].append({
                **rec.to_dict(),
                "asset_id": "ast_size_bad",
                "sha256": "4" * 64,
                "size_bytes": rec.size_bytes + 99,
            })
            data["acquired_assets"].append({
                **rec.to_dict(),
                "asset_id": "ast_mime_bad",
                "sha256": "5" * 64,
                "mime_type": "image/jpeg",
            })
            reg1.manifest_path.write_text(json.dumps(data), encoding="utf-8")

            # Reload + save repeatedly must NOT duplicate rejection entries
            reg2 = AssetRegistry("job_rm", storage)
            self.assertEqual([a.asset_id for a in reg2.manifest.acquired_assets], ["ast_ok"])
            reasons = " ".join(e["reason"] for e in reg2.reload_errors)
            self.assertIn("size_mismatch", reasons)
            self.assertIn("mime_mismatch", reasons)
            rej_count_first = len(reg2.manifest.rejected_assets)
            reg2.save_manifest()

            reg3 = AssetRegistry("job_rm", storage)
            self.assertEqual(len(reg3.manifest.rejected_assets), rej_count_first)

            # Corrupt manifest on fatal reload must not wipe valid in-memory registry state
            bad_path = storage / "bad_manifest.json"
            bad_path.write_text("{invalid json", encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                reg3._reload_manifest(bad_path)
            self.assertEqual([a.asset_id for a in reg3.manifest.acquired_assets], ["ast_ok"])

    def test_symlink_storage_root_originals_and_directory_path_rejected(self):
        with tempfile.TemporaryDirectory() as outer:
            outer_p = Path(outer)
            real_dir = outer_p / "real"
            real_dir.mkdir()

            sym_root = outer_p / "sym_root"
            os.symlink(real_dir, sym_root)
            with self.assertRaises(PathTraversalError):
                AssetRegistry("job_symroot", sym_root)

            storage = outer_p / "storage"
            storage.mkdir()
            sym_orig = storage / "originals"
            os.symlink(real_dir, sym_orig)
            with self.assertRaises(PathTraversalError):
                AssetRegistry("job_symorig", storage)

            # Directory path rejected where file expected
            clean_storage = outer_p / "clean"
            reg = AssetRegistry("job_dir", clean_storage)
            with self.assertRaises(PathTraversalError):
                reg.resolve_path(_base_record(local_original_path="originals"))

    def test_caller_record_not_mutated_on_failure_and_indexes_clean(self):
        with tempfile.TemporaryDirectory() as td:
            reg = AssetRegistry("job_nomut", Path(td))
            raw = _make_png()

            caller_rec = _base_record(
                "ast_fail_guard",
                license_status="restricted",
                mime_type="",
                sha256="",
                size_bytes=None,
                width=None,
                height=None,
                local_original_path="",
            )
            with self.assertRaises(ValueError):
                reg.register_bytes(caller_rec, raw)

            # Caller's record must remain unmutated
            self.assertEqual(caller_rec.sha256, "")
            self.assertEqual(caller_rec.mime_type, "")
            self.assertIsNone(caller_rec.size_bytes)
            self.assertIsNone(caller_rec.width)
            self.assertEqual(caller_rec.local_original_path, "")
            self.assertEqual(len(reg.manifest.acquired_assets), 0)

            # Failed atomic write leaves caller record and indexes clean
            ok_rec = _base_record("ast_write_fail", sha256="", local_original_path="")
            with mock.patch("os.replace", side_effect=OSError("simulated crash")):
                with self.assertRaises(OSError):
                    reg.register_bytes(ok_rec, raw)
            self.assertEqual(ok_rec.sha256, "")
            self.assertEqual(ok_rec.local_original_path, "")
            self.assertEqual(len(reg.manifest.acquired_assets), 0)
            self.assertEqual(len(reg._sha_index), 0)
            self.assertEqual(len(reg._id_index), 0)

    def test_huge_file_integrity_verification_capped(self):
        with tempfile.TemporaryDirectory() as td:
            storage = Path(td)
            raw = _make_png()
            # Register with generous limit, then reopen with tiny limit
            reg1 = AssetRegistry("job_cap", storage, max_file_size_bytes=len(raw) + 100)
            rec = reg1.register_bytes(_base_record("ast_cap"), raw)
            reg1.save_manifest()

            # validate_manifest(..., storage_dir=..., max_file_size_bytes=...) rejects oversized file
            errs = validate_manifest(reg1.manifest, storage_dir=storage, max_file_size_bytes=16)
            self.assertIn("ast_cap:file_size_limit_exceeded", errs)

            # verify_integrity() with small cap reports size_limit error
            reg1.max_file_size_bytes = 16
            integ = reg1.verify_integrity()
            self.assertTrue(any(e.startswith("ast_cap:size_limit:") for e in integ))

            # Reload with small cap quarantines oversized file
            reg2 = AssetRegistry("job_cap", storage, max_file_size_bytes=16)
            self.assertEqual(reg2.manifest.acquired_assets, [])
            self.assertTrue(any("size_limit" in e["reason"] for e in reg2.reload_errors))
            self.assertTrue(rec.local_original_path.startswith("originals/"))


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestStage113SecurityClosures(unittest.TestCase):
    """Behavioral tests verifying every Stage 1.1.2 closure fix."""

    def test_verify_integrity_uses_single_fd_without_path_re_resolution(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            reg = AssetRegistry("j_s113_fd", root)
            png_bytes = _make_png(color=(12, 34, 56), size=(64, 48))
            rec = reg.register_bytes(_base_record("a_fd"), png_bytes)
            orig = root / rec.local_original_path
            os.chmod(orig, 0o644)

            with mock.patch(
                "uim_engine_v2.acquisition.registry.resolve_safe_storage_path",
                side_effect=AssertionError("verify_integrity must not re-resolve path"),
            ):
                errs = reg.verify_integrity()
            self.assertIn("a_fd:original_file_writable", errs)

    def test_reload_rejects_corrupt_image_even_with_matching_mime_size_sha(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            reg = AssetRegistry("j_s113_corrupt", root)
            png_bytes = _make_png(color=(100, 120, 140), size=(64, 48))
            rec = reg.register_bytes(_base_record("a_corrupt"), png_bytes)
            reg.save_manifest()

            corrupt = b"\x89PNG\r\n\x1a\n" + b"NOT_A_VALID_PNG_STREAM"
            orig = root / rec.local_original_path
            os.chmod(orig, 0o644)
            orig.write_bytes(corrupt)
            os.chmod(orig, 0o444)

            data = json.loads(reg.manifest_path.read_text(encoding="utf-8"))
            data["acquired_assets"][0]["size_bytes"] = len(corrupt)
            data["acquired_assets"][0]["sha256"] = compute_sha256(corrupt)
            reg.manifest_path.write_text(json.dumps(data), encoding="utf-8")

            reloaded = AssetRegistry("j_s113_corrupt", root)
            self.assertEqual(len(reloaded.manifest.acquired_assets), 0)
            self.assertTrue(
                any("corrupt_image" in str(r.get("reason", "")) for r in reloaded.manifest.rejected_assets)
            )

    def test_reload_rejects_image_dimension_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            reg = AssetRegistry("j_s113_dim", root)
            png_bytes = _make_png(color=(10, 200, 30), size=(64, 48))
            reg.register_bytes(_base_record("a_dim"), png_bytes)
            reg.save_manifest()

            data = json.loads(reg.manifest_path.read_text(encoding="utf-8"))
            data["acquired_assets"][0]["width"] = 999
            reg.manifest_path.write_text(json.dumps(data), encoding="utf-8")

            reloaded = AssetRegistry("j_s113_dim", root)
            self.assertEqual(len(reloaded.manifest.acquired_assets), 0)
            self.assertTrue(
                any("dimension_mismatch" in str(r.get("reason", "")) for r in reloaded.manifest.rejected_assets)
            )

    def test_register_bytes_raises_immutability_error_on_tampered_orphan(self) -> None:
        from uim_engine_v2.acquisition.registry import ImmutabilityError

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            reg = AssetRegistry("j_s113_orphan", root)
            png_bytes = _make_png(color=(200, 50, 50), size=(64, 48))
            expected_sha = compute_sha256(png_bytes)
            orphan = root / "originals" / f"{expected_sha}.png"
            orphan.write_bytes(b"TAMPERED_ORPHAN_BYTES")

            with self.assertRaises(ImmutabilityError):
                reg.register_bytes(_base_record("a_orphan"), png_bytes)

    def test_dir_fd_atomic_write_rejects_symlink_target(self) -> None:
        from uim_engine_v2.acquisition.registry import _atomic_write_bytes_in_storage

        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as ext:
            root = Path(td)
            target = Path(ext) / "victim.txt"
            target.write_bytes(b"safe")
            link = root / "originals" / "escape.txt"
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(target)

            with self.assertRaises(PathTraversalError):
                _atomic_write_bytes_in_storage(root, "originals/escape.txt", b"overwrite", readonly=False)
            self.assertEqual(target.read_bytes(), b"safe")

    def test_validate_manifest_rechecks_mime_magic_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            reg = AssetRegistry("j_s113_mime", root)
            png_bytes = _make_png(color=(40, 40, 200), size=(64, 48))
            reg.register_bytes(_base_record("a_mime"), png_bytes)

            reg.manifest.acquired_assets[0].mime_type = "image/jpeg"
            errs = validate_manifest(reg.manifest, storage_dir=root)
            self.assertTrue(any("mime_mismatch" in e for e in errs), f"Expected mime_mismatch, got {errs}")

    def test_ci_workflow_located_at_github_workflows_path(self) -> None:
        wf = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "uim_v2_stage1_tests.yml"
        self.assertTrue(wf.is_file(), f"Missing CI workflow at {wf}")
        text = wf.read_text(encoding="utf-8")
        self.assertIn("v2/dev", text)
        self.assertIn("unittest discover", text)
