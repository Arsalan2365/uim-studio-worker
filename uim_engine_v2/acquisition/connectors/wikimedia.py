"""Read-only Wikimedia Commons connector preserving extmetadata with honest partial status."""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

from .base import ConnectorItem, MalformedResponseError, http_get_json

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(val: str) -> str:
    return _TAG_RE.sub("", val or "").strip()


def _normalize_license(raw_short: str, raw_usage: str) -> tuple[str, str]:
    joined = f"{raw_short} {raw_usage}".lower()
    if not joined.strip():
        return "unknown", "missing_extmetadata_license"
    if "cc0" in joined:
        return "cc0", f"Wikimedia extmetadata: {raw_short or raw_usage}".strip()
    if "public domain" in joined or re.search(r"\bpd-(?:old|us|self|art|ineligible|gov|author)", joined) or raw_short.strip().lower() == "pd":
        return "public_domain", f"Wikimedia extmetadata: {raw_short or raw_usage}".strip()
    if "cc by-sa" in joined or "cc-by-sa" in joined:
        return "cc_by_sa", f"Wikimedia extmetadata: {raw_short or raw_usage}".strip()
    if "cc by" in joined or "cc-by" in joined:
        return "cc_by", f"Wikimedia extmetadata: {raw_short or raw_usage}".strip()
    return "unknown", f"Unmapped Wikimedia license string: {raw_short or raw_usage}".strip()


def search_wikimedia_commons(
    query: str,
    *,
    limit: int = 3,
    timeout: int = 25,
) -> tuple[list[ConnectorItem], list[dict[str, Any]]]:
    """Return (items, failures) from Wikimedia Commons API. Automated reads are ALWAYS partial/uncertain."""
    items: list[ConnectorItem] = []
    failures: list[dict[str, Any]] = []
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrlimit": str(max(1, min(10, limit))),
        "gsrsearch": query,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    try:
        payload = http_get_json(url, timeout=timeout)
    except Exception as exc:
        failures.append({"source_provider": "wikimedia_commons", "query": query, "source_url": url, "reason": str(exc)})
        return items, failures

    if not isinstance(payload, dict):
        failures.append(
            {
                "source_provider": "wikimedia_commons",
                "query": query,
                "source_url": url,
                "reason": str(MalformedResponseError("Expected JSON object from Wikimedia Commons API")),
            }
        )
        return items, failures

    if payload.get("error"):
        err = payload["error"]
        failures.append(
            {
                "source_provider": "wikimedia_commons",
                "query": query,
                "source_url": url,
                "reason": f"{err.get('code', 'api_error')}: {err.get('info', '')}".strip(),
            }
        )
        return items, failures

    pages = (payload.get("query") or {}).get("pages") or {}
    if not isinstance(pages, dict):
        failures.append(
            {
                "source_provider": "wikimedia_commons",
                "query": query,
                "source_url": url,
                "reason": "malformed_pages_object",
            }
        )
        return items, failures

    for _, page in pages.items():
        ii_list = page.get("imageinfo") or []
        if not ii_list:
            continue
        ii = ii_list[0]
        file_url = ii.get("url") or ""
        page_url = ii.get("descriptionurl") or ""
        if not file_url or not page_url:
            failures.append(
                {
                    "source_provider": "wikimedia_commons",
                    "query": query,
                    "source_url": page_url or file_url,
                    "reason": "incomplete_url_metadata",
                }
            )
            continue

        ext = ii.get("extmetadata") or {}
        raw_short = _strip_html((ext.get("LicenseShortName") or {}).get("value", ""))
        raw_usage = _strip_html((ext.get("UsageTerms") or {}).get("value", ""))
        artist = _strip_html((ext.get("Artist") or {}).get("value", ""))
        credit = _strip_html((ext.get("Credit") or {}).get("value", ""))
        attribution = _strip_html((ext.get("Attribution") or {}).get("value", "")) or " — ".join(
            x for x in (artist, credit) if x
        )
        date_orig = _strip_html((ext.get("DateTimeOriginal") or {}).get("value", "")) or None
        lic_status, lic_evidence = _normalize_license(raw_short, raw_usage)

        # Stage 1.1: Automated extmetadata extraction MUST NOT claim "verified" without source-page review.
        ver_status = "uncertain" if lic_status == "unknown" else "partial"
        mime = ii.get("mime", "")
        asset_type = "diagram" if mime == "image/svg+xml" else ("document" if mime == "application/pdf" else "archival_media")

        items.append(
            ConnectorItem(
                source_provider="wikimedia_commons",
                title=page.get("title", ""),
                source_url=file_url,
                source_page_url=page_url,
                asset_type=asset_type,
                authenticity_class="archival" if lic_status != "unknown" else "unknown",
                license_status=lic_status,
                license_evidence=lic_evidence,
                attribution_text=attribution,
                source_verification_status=ver_status,
                historical_date=date_orig,
                mime_type=mime,
                width=ii.get("width"),
                height=ii.get("height"),
                material_uncertainty="Automated extmetadata read; verify original archive page before publication.",
                extra_metadata={"raw_license_short": raw_short, "raw_usage_terms": raw_usage},
            )
        )
    return items, failures
