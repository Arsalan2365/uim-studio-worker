"""Minimal live free-tier Gemini API capability probe (Phase 3.8.1).

Phase 3.8.1 security hardening:
  - Uses x-goog-api-key HTTP header (never puts GEMINI_API_KEY in URL query params).
  - Scrubs secrets from any error message or serialized output.
  - Enforces free-tier allowlist only (never probes FORBIDDEN_PAID_MODELS).
  - Zero retries on 400/401/403/404 so quota is never wasted.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .specialist_router import FORBIDDEN_PAID_MODELS

TEXT_PROBE_CANDIDATES: list[tuple[str, str]] = [
    ("visual_director", "gemini-helium"),
    ("visual_director", "gemini-4-hydrogen"),
    ("script_director", "gemini-3.8-flash"),
    ("script_director", "gemini-3.6-flash"),
    ("visual_qa", "gemma-4-31b-it"),
    ("visual_qa", "gemma-4-26b-a4b-it"),
    ("decision_filter", "gemini-decision-2"),
    ("workhorse", "gemini-3.5-flash-lite"),
    ("workhorse", "gemini-3.1-flash-lite"),
]

NO_RETRY_STATUSES = {400, 401, 403, 404}
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _scrub_secret(text: str, secret: str) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


def build_probe_request(model_id: str, api_key: str) -> urllib.request.Request:
    """Build a Gemini generateContent request using x-goog-api-key header (never query param)."""
    url = f"{API_BASE}/{model_id}:generateContent"
    payload = json.dumps(
        {
            "contents": [{"parts": [{"text": "Reply with OK only."}]}],
            "generationConfig": {"maxOutputTokens": 16, "temperature": 0.0},
        }
    ).encode("utf-8")
    return urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )


def probe_free_models(api_key: str, out_json: Path | None = None) -> dict[str, Any]:
    if not api_key:
        raise ValueError("GEMINI_API_KEY is required for live probing")

    results: list[dict[str, Any]] = []
    for role, model_id in TEXT_PROBE_CANDIDATES:
        if model_id in FORBIDDEN_PAID_MODELS:
            results.append({"role": role, "model": model_id, "status": "BLOCKED_PAID"})
            continue

        req = build_probe_request(model_id, api_key)
        t0 = time.monotonic()
        entry: dict[str, Any] = {"role": role, "model": model_id, "endpoint_transport": "header_x_goog_api_key"}
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                entry["http_status"] = resp.status
                entry["latency_sec"] = round(time.monotonic() - t0, 3)
                cands = body.get("candidates", [])
                txt = ""
                if cands:
                    parts = cands[0].get("content", {}).get("parts", [])
                    txt = "".join(p.get("text", "") for p in parts).strip()[:40]
                entry["status"] = "API_VERIFIED"
                entry["sample_reply"] = _scrub_secret(txt, api_key)
        except urllib.error.HTTPError as exc:
            entry["http_status"] = exc.code
            entry["latency_sec"] = round(time.monotonic() - t0, 3)
            entry["status"] = f"HTTP_{exc.code}"
            entry["retried"] = False
            if exc.code in NO_RETRY_STATUSES:
                entry["cooldown_action"] = "disable_or_wrong_endpoint"
            else:
                entry["cooldown_action"] = "temporary_cooldown"
            try:
                err_body = json.loads(exc.read().decode("utf-8", errors="replace"))
                msg = str(err_body.get("error", {}).get("message", ""))[:140]
                entry["error_message"] = _scrub_secret(msg, api_key)
            except Exception:
                entry["error_message"] = "unparsed_error_body"
        except Exception as exc:
            entry["latency_sec"] = round(time.monotonic() - t0, 3)
            entry["status"] = "ERROR"
            entry["error_message"] = _scrub_secret(type(exc).__name__, api_key)
        results.append(entry)

    summary = {
        "phase": "3.8.1",
        "free_only_enforced": True,
        "api_key_transport": "x-goog-api-key header (never query param)",
        "probed_count": len(results),
        "api_verified_count": sum(1 for r in results if r.get("status") == "API_VERIFIED"),
        "api_verified_models": [r["model"] for r in results if r.get("status") == "API_VERIFIED"],
        "results": results,
    }
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    report = probe_free_models(key, Path(args.out))
    print(json.dumps({k: report[k] for k in ("probed_count", "api_verified_count", "api_verified_models")}, indent=2))
