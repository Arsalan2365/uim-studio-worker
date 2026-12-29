"""Minimal live free-tier Gemini API capability probe (Phase 3.8).

Strictly enforces:
  - Free-tier allowlist only (never probes FORBIDDEN_PAID_MODELS).
  - Never prints, logs, or writes the API key.
  - Sends 1 tiny request per text/reasoning model (maxOutputTokens=16).
  - Zero retries on 403/404/400 so quota is never wasted.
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

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def probe_free_models(api_key: str, out_json: Path | None = None) -> dict[str, Any]:
    if not api_key:
        raise ValueError("GEMINI_API_KEY is required for live probing")

    results: list[dict[str, Any]] = []
    for role, model_id in TEXT_PROBE_CANDIDATES:
        if model_id in FORBIDDEN_PAID_MODELS:
            results.append({"role": role, "model": model_id, "status": "BLOCKED_PAID"})
            continue

        url = f"{API_BASE}/{model_id}:generateContent?key={api_key}"
        payload = json.dumps(
            {
                "contents": [{"parts": [{"text": "Reply with OK only."}]}],
                "generationConfig": {"maxOutputTokens": 16, "temperature": 0.0},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        t0 = time.monotonic()
        entry: dict[str, Any] = {"role": role, "model": model_id}
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                entry["http_status"] = resp.status
                entry["latency_sec"] = round(time.monotonic() - t0, 3)
                # Extract tiny text snippet only (no raw secrets)
                cands = body.get("candidates", [])
                txt = ""
                if cands:
                    parts = cands[0].get("content", {}).get("parts", [])
                    txt = "".join(p.get("text", "") for p in parts).strip()[:40]
                entry["status"] = "API_VERIFIED"
                entry["sample_reply"] = txt
        except urllib.error.HTTPError as exc:
            entry["http_status"] = exc.code
            entry["latency_sec"] = round(time.monotonic() - t0, 3)
            entry["status"] = f"HTTP_{exc.code}"
            try:
                err_body = json.loads(exc.read().decode("utf-8", errors="replace"))
                entry["error_message"] = str(err_body.get("error", {}).get("message", ""))[:140]
            except Exception:
                entry["error_message"] = "unparsed_error_body"
        except Exception as exc:
            entry["latency_sec"] = round(time.monotonic() - t0, 3)
            entry["status"] = "ERROR"
            entry["error_message"] = f"{type(exc).__name__}"
        results.append(entry)

    summary = {
        "phase": "3.8",
        "free_only_enforced": True,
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
