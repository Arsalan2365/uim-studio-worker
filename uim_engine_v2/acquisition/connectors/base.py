"""Shared connector helpers with polite rate-limiting and explicit failure capture."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

USER_AGENT = "UniverseInMinuteStudio-V2/1.0 (https://github.com/Arsalan2365/uim-studio-worker; read-only research)"
_last_call_ts: float = 0.0


def polite_delay(min_interval_sec: float = 0.5) -> None:
    global _last_call_ts
    now = time.monotonic()
    wait = min_interval_sec - (now - _last_call_ts)
    if wait > 0:
        time.sleep(wait)
    _last_call_ts = time.monotonic()


def http_get_bytes(url: str, *, timeout: int = 30, min_interval_sec: float = 0.5) -> tuple[bytes, str]:
    polite_delay(min_interval_sec)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
        content_type = resp.headers.get("Content-Type", "")
    return data, content_type


def http_get_json(url: str, *, timeout: int = 30, min_interval_sec: float = 0.5) -> dict[str, Any]:
    raw, _ = http_get_bytes(url, timeout=timeout, min_interval_sec=min_interval_sec)
    return json.loads(raw.decode("utf-8"))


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
    extra_metadata: dict[str, Any] = field(default_factory=dict)
