"""Read-only NASA Images API (asset-collection resolution) & NOAA catalog references."""

from __future__ import annotations

import urllib.parse
from typing import Any

from .base import ConnectorItem, MalformedResponseError, http_get_json


def _select_best_nasa_asset_url(asset_urls: list[str]) -> tuple[str | None, list[str]]:
    """Prefer ~orig -> ~large -> ~medium; fall back to ~small/~thumb only with explicit warning."""
    candidates = [u for u in asset_urls if isinstance(u, str) and u.lower().endswith((".jpg", ".jpeg", ".png"))]
    if not candidates:
        return None, []
    for suffix in ("~orig.", "~large.", "~medium."):
        for u in candidates:
            if suffix in u.lower():
                return u, []
    for suffix in ("~small.", "~thumb."):
        for u in candidates:
            if suffix in u.lower():
                return u, [f"fallback_thumbnail_only:{suffix.strip('~.')}"]
    return candidates[0], []


def resolve_nasa_best_image(
    collection_href: str,
    fallback_url: str = "",
    *,
    timeout: int = 25,
) -> tuple[str | None, list[str]]:
    """Query NASA item asset collection JSON to prefer full-resolution images over thumbnails."""
    if not collection_href:
        return (fallback_url, ["fallback_thumbnail_only:no_collection_href"]) if fallback_url else (None, [])
    try:
        payload = http_get_json(collection_href, timeout=timeout)
        if not isinstance(payload, list):
            raise MalformedResponseError("Expected JSON list from NASA asset collection")
        chosen, warnings = _select_best_nasa_asset_url(payload)
        if chosen:
            return chosen, warnings
    except Exception as exc:
        if fallback_url:
            return fallback_url, [f"fallback_thumbnail_only:collection_fetch_failed:{exc}"]
        return None, [f"nasa_collection_fetch_failed:{exc}"]
    if fallback_url:
        return fallback_url, ["fallback_thumbnail_only:no_suitable_collection_image"]
    return None, []


def search_nasa_images(
    query: str,
    *,
    limit: int = 3,
    timeout: int = 25,
    resolve_collection: bool = True,
) -> tuple[list[ConnectorItem], list[dict[str, Any]]]:
    """Search official NASA Image and Video Library and prefer large/original image files."""
    items: list[ConnectorItem] = []
    failures: list[dict[str, Any]] = []
    params = {"q": query, "media_type": "image", "page_size": str(max(1, min(10, limit)))}
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode(params)
    try:
        payload = http_get_json(url, timeout=timeout)
    except Exception as exc:
        failures.append({"source_provider": "nasa_images", "query": query, "source_url": url, "reason": str(exc)})
        return items, failures

    if not isinstance(payload, dict):
        failures.append(
            {
                "source_provider": "nasa_images",
                "query": query,
                "source_url": url,
                "reason": str(MalformedResponseError("Expected JSON object from NASA Images API")),
            }
        )
        return items, failures

    collection = (payload.get("collection") or {}).get("items") or []
    for entry in collection[:limit]:
        data_list = entry.get("data") or []
        links = entry.get("links") or []
        if not data_list:
            failures.append(
                {
                    "source_provider": "nasa_images",
                    "query": query,
                    "source_url": entry.get("href", ""),
                    "reason": "missing_data_entry",
                }
            )
            continue
        meta = data_list[0]
        fallback_url = (links[0].get("href") or "") if links else ""
        collection_href = entry.get("href") or ""

        warnings: list[str] = []
        if resolve_collection:
            img_url, warnings = resolve_nasa_best_image(collection_href, fallback_url, timeout=timeout)
        else:
            img_url = fallback_url

        if not img_url:
            failures.append(
                {
                    "source_provider": "nasa_images",
                    "query": query,
                    "source_url": collection_href or fallback_url,
                    "reason": "no_downloadable_image_url",
                }
            )
            continue

        nasa_id = meta.get("nasa_id", "")
        page_url = f"https://images.nasa.gov/details/{nasa_id}" if nasa_id else img_url
        center = meta.get("center", "NASA")
        photographer = meta.get("photographer") or meta.get("secondary_creator") or center
        mime_guess = "image/png" if img_url.lower().endswith(".png") else "image/jpeg"

        items.append(
            ConnectorItem(
                source_provider="nasa_images",
                title=meta.get("title", ""),
                source_url=img_url,
                source_page_url=page_url,
                asset_type="satellite_imagery" if "earth" in query.lower() else "archival_photo",
                authenticity_class="archival",
                license_status="government_pd",
                license_evidence=f"NASA Image Library ({center}, nasa_id={nasa_id}) — verify third-party credits on details page.",
                attribution_text=f"Credit: {photographer} / {center}",
                source_verification_status="partial",
                historical_date=meta.get("date_created"),
                mime_type=mime_guess,
                material_uncertainty="NASA assets are generally public domain unless third-party copyright is noted on the details page.",
                warnings=warnings,
                extra_metadata={"nasa_id": nasa_id, "center": center, "collection_href": collection_href},
            )
        )
    return items, failures


def search_noaa_catalog(query: str) -> tuple[list[ConnectorItem], list[dict[str, Any]]]:
    """Curated read-only catalog reference (unfetched; MUST be stored in catalog_references[])."""
    q = (query or "").lower()
    items: list[ConnectorItem] = []
    if any(k in q for k in ("ocean", "sea", "bosphorus", "bathymetr", "deep", "mariana", "noaa", "coast")):
        items.append(
            ConnectorItem(
                source_provider="noaa_ncei",
                title="NOAA NCEI Global Relief Model (ETOPO 2022)",
                source_url="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
                source_page_url="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
                asset_type="map_dataset",
                authenticity_class="dataset",
                license_status="government_pd",
                license_evidence="NOAA NCEI official U.S. government scientific dataset page (unfetched catalog pointer).",
                attribution_text="NOAA National Centers for Environmental Information (NCEI)",
                source_verification_status="unverified",
                historical_date="2022",
                mime_type="text/html",
                material_uncertainty="Catalog reference only; no dataset tile downloaded or verified.",
            )
        )
    return items, []
