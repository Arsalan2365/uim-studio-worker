"""Read-only Stage 1.1 dry run verifying separate acquired_assets vs catalog_references."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from uim_engine_v2.acquisition import (  # noqa: E402
    AssetRecord,
    AssetRegistry,
    CatalogReference,
    FailedAcquisition,
    validate_manifest,
)
from uim_engine_v2.acquisition.connectors import (  # noqa: E402
    http_get_bytes,
    list_natural_earth_datasets,
    search_nasa_images,
    search_noaa_catalog,
    search_wikimedia_commons,
)
from uim_engine_v2.acquisition.schemas import utc_now_iso  # noqa: E402


def run_dry_run(output_dir: Path) -> Path:
    reg = AssetRegistry("uim_v2_stage1_1_dry_run", output_dir)

    # 1. Wikimedia Commons (read-only)
    wm_items, wm_fails = search_wikimedia_commons("Antikythera mechanism", limit=2)
    for f in wm_fails:
        reg.record_failure(FailedAcquisition(**f))
    for idx, item in enumerate(wm_items):
        try:
            raw, ctype = http_get_bytes(item.source_url, timeout=20, max_bytes=20 * 1024 * 1024)
            rec = AssetRecord(
                asset_id=f"wm_{idx:02d}",
                source_provider=item.source_provider,
                source_url=item.source_url,
                source_page_url=item.source_page_url,
                retrieved_at_utc=utc_now_iso(),
                asset_type=item.asset_type,
                authenticity_class=item.authenticity_class,
                license_status=item.license_status,
                license_evidence=item.license_evidence,
                attribution_text=item.attribution_text,
                source_verification_status=item.source_verification_status,
                historical_date=item.historical_date,
                mime_type=item.mime_type or ctype,
                material_uncertainty=item.material_uncertainty,
                warnings=list(item.warnings),
                extra_metadata=item.extra_metadata,
            )
            reg.register_bytes(rec, raw)
        except Exception as exc:
            reg.record_failure(
                FailedAcquisition(
                    source_provider=item.source_provider,
                    query="Antikythera mechanism",
                    source_url=item.source_url,
                    reason=str(exc),
                )
            )

    # 2. NASA Images API (with asset collection JSON resolution)
    nasa_items, nasa_fails = search_nasa_images("Istanbul", limit=2, resolve_collection=True)
    for f in nasa_fails:
        reg.record_failure(FailedAcquisition(**f))
    for idx, item in enumerate(nasa_items):
        try:
            raw, ctype = http_get_bytes(item.source_url, timeout=30, max_bytes=25 * 1024 * 1024)
            rec = AssetRecord(
                asset_id=f"nasa_{idx:02d}",
                source_provider=item.source_provider,
                source_url=item.source_url,
                source_page_url=item.source_page_url,
                retrieved_at_utc=utc_now_iso(),
                asset_type=item.asset_type,
                authenticity_class=item.authenticity_class,
                license_status=item.license_status,
                license_evidence=item.license_evidence,
                attribution_text=item.attribution_text,
                source_verification_status=item.source_verification_status,
                historical_date=item.historical_date,
                mime_type=item.mime_type or ctype,
                material_uncertainty=item.material_uncertainty,
                warnings=list(item.warnings),
                extra_metadata=item.extra_metadata,
            )
            reg.register_bytes(rec, raw)
        except Exception as exc:
            reg.record_failure(
                FailedAcquisition(
                    source_provider=item.source_provider,
                    query="Istanbul",
                    source_url=item.source_url,
                    reason=str(exc),
                )
            )

    # 3. NOAA & Natural Earth (strictly catalog_references — NEVER acquired_assets)
    noaa_items, _ = search_noaa_catalog("bosphorus ocean bathymetry")
    for idx, item in enumerate(noaa_items + list_natural_earth_datasets()):
        reg.register_catalog_reference(
            CatalogReference(
                reference_id=f"cat_{idx:02d}_{item.source_provider}",
                source_provider=item.source_provider,
                title=item.title,
                source_url=item.source_url,
                source_page_url=item.source_page_url,
                retrieved_at_utc=utc_now_iso(),
                asset_type=item.asset_type,
                authenticity_class=item.authenticity_class,
                license_status=item.license_status,
                license_evidence=item.license_evidence,
                attribution_text=item.attribution_text,
                source_verification_status=item.source_verification_status,
                historical_date=item.historical_date,
                expected_mime_type=item.mime_type,
                material_uncertainty=item.material_uncertainty,
            )
        )

    manifest_path = reg.save_manifest()
    errs = validate_manifest(reg.manifest)
    if errs:
        raise RuntimeError(f"Manifest validation errors: {errs}")
    integ = reg.verify_integrity()
    if integ:
        raise RuntimeError(f"Integrity errors: {integ}")
    print(
        f"DRY_RUN_OK manifest={manifest_path} "
        f"acquired={len(reg.manifest.acquired_assets)} "
        f"catalog={len(reg.manifest.catalog_references)} "
        f"rejected={len(reg.manifest.rejected_assets)} "
        f"failed={len(reg.manifest.failed_acquisitions)}"
    )
    return manifest_path


if __name__ == "__main__":
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else (Path(__file__).resolve().parent / "dry_run_out")
    run_dry_run(out_dir)
