"""Read-only NASA Images API & NOAA public catalog connectors."""

from __future__ import annotations

import urllib.parse
from typing import Any

from .base import ConnectorItem, http_get_json


def search_nasa_images(
    query: str,
    *,
    limit: int = 3,
    timeout: int = 25,
) -> tuple[list[ConnectorItem], list[dict[str, Any]]]:
    """Search official NASA Image and Video Library (`images-api.nasa.gov`)."""
    items: list[ConnectorItem] = []
    failures: list[dict[str, Any]] = []
    params = {"q": query, "media_type": "image", "page_size": str(max(1, min(10, limit)))}
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode(params)
    try:
        payload = http_get_json(url, timeout=timeout)
    except Exception as exc:
        failures.append({"source_provider": "nasa_images", "query": query, "source_url": url, "reason": str(exc)})
        return items, failures

    collection = (payload.get("collection") or {}).get("items") or []
    for entry in collection[:limit]:
        data_list = entry.get("data") or []
        links = entry.get("links") or []
        if not data_list or not links:
            failures.append(
                {
                    "source_provider": "nasa_images",
                    "query": query,
                    "source_url": entry.get("href", ""),
                    "reason": "missing_data_or_image_link",
                }
            )
            continue
        meta = data_list[0]
        img_url = links[0].get("href") or ""
        nasa_id = meta.get("nasa_id", "")
        page_url = f"https://images.nasa.gov/details/{nasa_id}" if nasa_id else img_url
        center = meta.get("center", "NASA")
        photographer = meta.get("photographer") or meta.get("secondary_creator") or center

        items.append(
            ConnectorItem(
                source_provider="nasa_images",
                title=meta.get("title", ""),
                source_url=img_url,
                source_page_url=page_url,
                asset_type="satellite_imagery" if "earth" in query.lower() else "archival_photo",
                authenticity_class="archival",
                license_status="government_pd",
                license_evidence=f"NASA Image Library ({center}, nasa_id={nasa_id}) — verify third-party credits in item description.",
                attribution_text=f"Credit: {photographer} / {center}",
                source_verification_status="partial",
                historical_date=meta.get("date_created"),
                mime_type="image/jpeg" if img_url.lower().endswith((".jpg", ".jpeg")) else "",
                material_uncertainty="NASA assets are generally public domain unless third-party copyright is noted on the details page.",
                extra_metadata={"nasa_id": nasa_id, "center": center},
            )
        )
    return items, failures


def search_noaa_catalog(query: str) -> tuple[list[ConnectorItem], list[dict[str, Any]]]:
    """Curated read-only pointer to official NOAA public oceanographic datasets (no scraping)."""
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
                license_evidence="NOAA NCEI official U.S. government scientific dataset page.",
                attribution_text="NOAA National Centers for Environmental Information (NCEI)",
                source_verification_status="verified",
                historical_date="2022",
                mime_type="text/html",
                material_uncertainty="Catalog reference record; download specific regional tile before rendering.",
            )
        )
    return items, []
