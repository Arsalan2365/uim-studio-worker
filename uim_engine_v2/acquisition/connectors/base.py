"""Shared connector helpers: per-host rate limiting, HTTP 429/5xx retry/backoff, and size caps."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

USER_AGENT = "UniverseInMinuteStudio-V2/1.1 (https://github.com/Arsalan2365/uim-studio-worker; read-only research)"
DEFAULT_MAX_RESPONSE_BYTES = 50 * 1024 * 1024  # 50 MiB
RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})

_rate_lock = threading.Lock()
_last_host_call_ts: dict[str, float] = {}


class DownloadSizeLimitError(ValueError):
    """Raised when an HTTP response exceeds the configured max_bytes limit."""


class MalformedResponseError(ValueError):
    """Raised when an HTTP JSON response cannot be decoded or has unexpected structure."""


def polite_delay(url_or_host: str = "default", min_interval_sec: float = 0.5) -> None:
    """Thread-safe per-host polite rate limiter."""
    parsed = urlparse(url_or_host)
    host = parsed.netloc.lower() if parsed.netloc else url_or_host.lower()
    with _rate_lock:
        now = time.monotonic()
        last = _last_host_call_ts.get(host, 0.0)
        wait = min_interval_sec - (now - last)
        if wait > 0:
            time.sleep(wait)
        _last_host_call_ts[host] = time.monotonic()


def _parse_retry_after(header_val: str | None, default_wait: float) -> float:
    if not header_val:
        return default_wait
    try:
        return max(0.0, min(60.0, float(header_val.strip())))
    except ValueError:
        return default_wait


def http_get_bytes(
    url: str,
    *,
    timeout: int = 30,
    min_interval_sec: float = 0.5,
    max_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
    max_retries: int = 3,
    backoff_base_sec: float = 0.5,
) -> tuple[bytes, str]:
    """GET URL with per-host rate limiting, HTTP 429/5xx retry/backoff, Retry-After, and size cap."""
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        polite_delay(url, min_interval_sec=min_interval_sec)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                cl_header = resp.headers.get("Content-Length")
                if cl_header:
                    try:
                        if int(cl_header) > max_bytes:
                            raise DownloadSizeLimitError(
                                f"Content-Length {cl_header} exceeds max_bytes ({max_bytes}) for {url}."
                            )
                    except ValueError:
                        pass
                data = resp.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise DownloadSizeLimitError(
                        f"Response size exceeds max_bytes ({max_bytes}) for {url}."
                    )
                content_type = resp.headers.get("Content-Type", "")
                return data, content_type
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in RETRYABLE_STATUS_CODES and attempt < max_retries:
                default_wait = backoff_base_sec * (2 ** attempt)
                wait = _parse_retry_after(exc.headers.get("Retry-After") if exc.headers else None, default_wait)
                time.sleep(wait)
                continue
            raise
        except DownloadSizeLimitError:
            raise
        except urllib.error.URLError as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(backoff_base_sec * (2 ** attempt))
                continue
            raise
    if last_exc is not None:
        raise last_exc
    raise RuntimeError(f"Failed to fetch {url}")


def http_get_json(
    url: str,
    *,
    timeout: int = 30,
    min_interval_sec: float = 0.5,
    max_bytes: int = 10 * 1024 * 1024,
    max_retries: int = 3,
    backoff_base_sec: float = 0.5,
) -> Any:
    raw, _ = http_get_bytes(
        url,
        timeout=timeout,
        min_interval_sec=min_interval_sec,
        max_bytes=max_bytes,
        max_retries=max_retries,
        backoff_base_sec=backoff_base_sec,
    )
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MalformedResponseError(f"Malformed JSON from {url}: {exc}") from exc


@dataclass
class ConnectorItem:
    source_provider: str
    title: str
    source_url: str
    source_page_url: str
    asset_type: str
    authenticity_class: str
    license_status: str
    license_evidence: str
    attribution_text: str
    source_verification_status: str
    historical_date: str | None = None
    mime_type: str = ""
    width: int | None = None
    height: int | None = None
    material_uncertainty: str = ""
    warnings: list[str] = field(default_factory=list)
    extra_metadata: dict[str, Any] = field(default_factory=dict)
