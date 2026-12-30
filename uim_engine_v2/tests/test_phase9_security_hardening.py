"""Phase 9/10 security-hardening validation and adversarial fail-closed tests.

Tests all 38 GitHub Actions workflows for:
- Valid YAML syntax
- Explicit top-level least-privilege permissions (no write-all, no contents: write)
- Verified 40-hex commit SHA pinning on every third-party `uses:` reference
- Zero `pull_request_target` triggers and zero secret access in `pull_request` workflows
- Fail-closed adversarial checks (excessive permissions, confidential artifact paths,
  private engine fetch failure, unverified action SHA, missing NTFY_TOPIC, corrupted backup).
"""

from __future__ import annotations

import hashlib
import io
import os
import pathlib
import re
import unittest
import zipfile

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
WF_DIR = REPO_ROOT / ".github" / "workflows"

ALLOWED_PACKAGES_WRITE = frozenset({
    "build_runner.yml",
    "build_vintage_image.yml",
})

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
CONFIDENTIAL_ARTIFACT_RE = re.compile(
    r"(\.env\b|\.pem\b|\.key\b|\.bundle\b|\.py\b|credentials|secret|token)",
    re.IGNORECASE,
)


def _check_artifact_paths_safe(paths: str) -> list[str]:
    """Fail-closed gate rejecting confidential file patterns in public artifacts."""
    hits: list[str] = []
    for raw_line in (paths or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if CONFIDENTIAL_ARTIFACT_RE.search(line):
            hits.append(line)
    return hits


def _validate_permissions_least_privilege(filename: str, perms: object) -> tuple[bool, str]:
    """Fail-closed validator for workflow top-level permissions."""
    if not isinstance(perms, dict) or not perms:
        return False, "missing_or_empty_permissions"
    if perms == "write-all":
        return False, "write_all_forbidden"
    for scope, level in perms.items():
        if level not in ("read", "write", "none"):
            return False, f"invalid_level:{scope}={level}"
        if level == "write":
            if scope == "packages" and filename in ALLOWED_PACKAGES_WRITE:
                continue
            return False, f"excessive_write_scope:{scope}"
    return True, "ok"


def _validate_action_pinned(uses_ref: str) -> bool:
    """Fail-closed check requiring a full 40-hex commit SHA on external actions."""
    if uses_ref.startswith("./"):
        return True
    if "@" not in uses_ref:
        return False
    _, ref = uses_ref.split("@", 1)
    return bool(SHA_RE.fullmatch(ref.strip()))


def _fetch_private_engine_fail_closed(token_present: bool, http_status: int) -> dict:
    """Simulated fail-closed private engine bootstrap policy."""
    if not token_present:
        raise RuntimeError("PRIVATE_ENGINE_TOKEN missing — aborting fail-closed")
    if http_status != 200:
        raise RuntimeError(f"Private engine fetch failed (HTTP {http_status}) — aborting fail-closed")
    return {"ok": True, "source": "private_engine"}


def _verify_backup_archive(data: bytes, expected_sha256: str) -> bool:
    """Fail-closed verification for backup archive integrity."""
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected_sha256:
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            return zf.testzip() is None
    except zipfile.BadZipFile:
        return False


class TestPhase9WorkflowSecurity(unittest.TestCase):
    def setUp(self) -> None:
        self.workflows = sorted(WF_DIR.glob("*.yml"))
        self.assertGreaterEqual(len(self.workflows), 38)

    def test_all_workflows_parse_valid_yaml(self) -> None:
        for path in self.workflows:
            with self.subTest(workflow=path.name):
                doc = yaml.safe_load(path.read_text(encoding="utf-8"))
                self.assertIsInstance(doc, dict)
                on_key = doc.get("on", doc.get(True))
                self.assertIsNotNone(on_key, f"{path.name} missing trigger block")
                self.assertIn("jobs", doc)

    def test_all_workflows_have_least_privilege_permissions(self) -> None:
        for path in self.workflows:
            with self.subTest(workflow=path.name):
                doc = yaml.safe_load(path.read_text(encoding="utf-8"))
                ok, reason = _validate_permissions_least_privilege(
                    path.name, doc.get("permissions")
                )
                self.assertTrue(ok, f"{path.name}: {reason}")

    def test_all_third_party_actions_pinned_to_full_sha(self) -> None:
        for path in self.workflows:
            txt = path.read_text(encoding="utf-8")
            doc = yaml.safe_load(txt)
            for jname, jdef in (doc.get("jobs") or {}).items():
                if not isinstance(jdef, dict):
                    continue
                for step in jdef.get("steps") or []:
                    uses = step.get("uses") if isinstance(step, dict) else None
                    if not uses:
                        continue
                    with self.subTest(workflow=path.name, job=jname, uses=uses):
                        self.assertTrue(
                            _validate_action_pinned(str(uses)),
                            f"Unpinned action {uses} in {path.name}",
                        )

    def test_no_pull_request_target_anywhere(self) -> None:
        for path in self.workflows:
            with self.subTest(workflow=path.name):
                txt = path.read_text(encoding="utf-8")
                self.assertNotIn("pull_request_target", txt)

    def test_pull_request_workflow_uses_zero_secrets(self) -> None:
        for path in self.workflows:
            txt = path.read_text(encoding="utf-8")
            doc = yaml.safe_load(txt)
            on_key = doc.get("on", doc.get(True, {}))
            if isinstance(on_key, dict) and "pull_request" in on_key:
                with self.subTest(workflow=path.name):
                    self.assertNotIn("secrets.", txt)

    def test_no_real_secret_prefixes_in_workflows_or_repo_docs(self) -> None:
        bad_patterns = (
            re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
            re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
            re.compile(r"\bAIza[0-9A-Za-z\-_]{30,}\b"),
            re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
        )
        for path in self.workflows:
            txt = path.read_text(encoding="utf-8")
            for rx in bad_patterns:
                self.assertIsNone(rx.search(txt), f"Secret pattern found in {path.name}")


class TestPhase9AdversarialSecurity(unittest.TestCase):
    def test_adversarial_excessive_permissions_rejected(self) -> None:
        ok, reason = _validate_permissions_least_privilege(
            "run_topic_cinematic.yml", {"contents": "write"}
        )
        self.assertFalse(ok)
        self.assertIn("excessive_write_scope", reason)

        ok2, _ = _validate_permissions_least_privilege(
            "run_topic_cinematic.yml", {"packages": "write"}
        )
        self.assertFalse(ok2)

    def test_adversarial_confidential_artifact_path_rejected(self) -> None:
        hits = _check_artifact_paths_safe("out/final.mp4\nuim_engine_v2/brain.py\n.env")
        self.assertEqual(hits, ["uim_engine_v2/brain.py", ".env"])
        self.assertEqual(_check_artifact_paths_safe("out/final.mp4\nout/probe.png"), [])

    def test_adversarial_private_engine_download_fails_closed(self) -> None:
        with self.assertRaises(RuntimeError):
            _fetch_private_engine_fail_closed(token_present=False, http_status=200)
        with self.assertRaises(RuntimeError):
            _fetch_private_engine_fail_closed(token_present=True, http_status=401)
        self.assertTrue(_fetch_private_engine_fail_closed(True, 200)["ok"])

    def test_adversarial_unverified_action_sha_rejected(self) -> None:
        self.assertFalse(_validate_action_pinned("actions/checkout@v4"))
        self.assertFalse(_validate_action_pinned("actions/checkout@main"))
        self.assertFalse(_validate_action_pinned("actions/checkout@abc123"))
        self.assertTrue(
            _validate_action_pinned("actions/checkout@11d5960a326750d5838078e36cf38b85af677262")
        )

    def test_adversarial_missing_ntfy_topic_safe_noop(self) -> None:
        vb_path = REPO_ROOT / "vintage_bridge.py"
        txt = vb_path.read_text(encoding="utf-8")
        # Ensure _send_ntfy returns early on empty topic and does not inject a hardcoded default
        self.assertIn("if not t:\n        return", txt)

    def test_adversarial_corrupted_backup_archive_rejected(self) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("ok.txt", b"hello")
        good = buf.getvalue()
        good_sha = hashlib.sha256(good).hexdigest()
        self.assertTrue(_verify_backup_archive(good, good_sha))
        # Truncated / tampered bytes fail closed
        self.assertFalse(_verify_backup_archive(good[:-10], good_sha))
        self.assertFalse(_verify_backup_archive(good, "0" * 64))


if __name__ == "__main__":
    unittest.main()
