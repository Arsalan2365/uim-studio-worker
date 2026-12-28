"""Read-only acquisition connectors for Wikimedia Commons, NASA/NOAA, and Natural Earth."""

from .base import (
    DEFAULT_MAX_RESPONSE_BYTES,
    ConnectorItem,
    DownloadSizeLimitError,
    MalformedResponseError,
    http_get_bytes,
    http_get_json,
    polite_delay,
)
from .wikimedia import search_wikimedia_commons
from .nasa_noaa import resolve_nasa_best_image, search_nasa_images, search_noaa_catalog
from .natural_earth import list_natural_earth_datasets

__all__ = [
    "DEFAULT_MAX_RESPONSE_BYTES",
    "ConnectorItem",
    "DownloadSizeLimitError",
    "MalformedResponseError",
    "http_get_bytes",
    "http_get_json",
    "polite_delay",
    "search_wikimedia_commons",
    "resolve_nasa_best_image",
    "search_nasa_images",
    "search_noaa_catalog",
    "list_natural_earth_datasets",
]
