"""Read-only Natural Earth public-domain vector dataset catalog references (verified naciscdn.org URLs)."""

from __future__ import annotations

from .base import ConnectorItem


def list_natural_earth_datasets() -> list[ConnectorItem]:
    """Return official Natural Earth catalog pointers (unfetched; MUST be stored in catalog_references[])."""
    return [
        ConnectorItem(
            source_provider="natural_earth",
            title="Natural Earth 1:50m Coastline",
            source_url="https://naciscdn.org/naturalearth/50m/physical/ne_50m_coastline.zip",
            source_page_url="https://www.naturalearthdata.com/downloads/50m-physical-vectors/50m-coastline/",
            asset_type="map_dataset",
            authenticity_class="dataset",
            license_status="public_domain",
            license_evidence="Natural Earth official terms: free for use in any type of project (unfetched catalog pointer).",
            attribution_text="Made with Natural Earth (public domain).",
            source_verification_status="unverified",
            historical_date="modern_reference",
            mime_type="application/zip",
            material_uncertainty="Catalog reference only; modern reference coastline (verify historical shoreline shifts).",
        ),
        ConnectorItem(
            source_provider="natural_earth",
            title="Natural Earth 1:110m Admin 0 Countries",
            source_url="https://naciscdn.org/naturalearth/110m/cultural/ne_110m_admin_0_countries.zip",
            source_page_url="https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/",
            asset_type="map_dataset",
            authenticity_class="dataset",
            license_status="public_domain",
            license_evidence="Natural Earth official terms: free for use in any type of project (unfetched catalog pointer).",
            attribution_text="Made with Natural Earth (public domain).",
            source_verification_status="unverified",
            historical_date="modern_reference",
            mime_type="application/zip",
            material_uncertainty="Catalog reference only; modern political borders (NOT accurate for pre-modern empires).",
        ),
    ]
