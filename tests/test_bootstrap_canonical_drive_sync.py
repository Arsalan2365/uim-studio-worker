"""Portable GitHub-Actions-safe tests for trusted bootstrap & canonical Drive sync.

Zero hardcoded sandbox paths and zero dependency on `uim_engine_v2/` being checked
into the worker repository.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
BOOTSTRAP_DIR = REPO_ROOT / "bootstrap"


class _FakeDrive:
    def __init__(self, folders: dict[str, list[dict]], blobs: dict[str, bytes]) -> None:
        self._folders = folders
        self._blobs = blobs

    def list_children(self, folder_id: str) -> list[dict]:
        return list(self._folders.get(folder_id, []))

    def download_file(self, file_id: str) -> bytes:
        if file_id not in self._blobs:
            raise KeyError(f"Unknown file_id: {file_id}")
        return self._blobs[file_id]


def _load_bootstrap():
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from bootstrap import canonical_drive_sync as mod

    return mod


class TestBootstrapCanonicalDriveSync(unittest.TestCase):
    def test_01_bootstrap_import_without_uim_engine_v2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean = pathlib.Path(tmp) / "worker"
            shutil.copytree(BOOTSTRAP_DIR, clean / "bootstrap")
            self.assertFalse((clean / "uim_engine_v2").exists())
            proc = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import bootstrap.canonical_drive_sync as b; print(hasattr(b, 'sync_canonical_source'))",
                ],
                cwd=str(clean),
                env={"PYTHONPATH": str(clean)},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), "True")

    def test_02_bootstrap_checksum_ok_and_tamper_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean = pathlib.Path(tmp) / "worker"
            shutil.copytree(BOOTSTRAP_DIR, clean / "bootstrap")
            ok = subprocess.run(
                ["sha256sum", "-c", "bootstrap/canonical_drive_sync.sha256"],
                cwd=str(clean),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stderr + ok.stdout)
            target = clean / "bootstrap" / "canonical_drive_sync.py"
            target.write_text(target.read_text(encoding="utf-8") + "\n# tampered\n", encoding="utf-8")
            bad = subprocess.run(
                ["sha256sum", "-c", "bootstrap/canonical_drive_sync.sha256"],
                cwd=str(clean),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad.returncode, 0)

    def test_03_version_mismatch_rejected(self) -> None:
        mod = _load_bootstrap()
        payload = b"print('ok')\n"
        sha = hashlib.sha256(payload).hexdigest()
        manifest = {
            "version": "4.6.1-test",
            "source_version": "4.6.0-stale",
            "canonical_folder_id": "folder_1",
            "file_count": 1,
            "files": [
                {
                    "drive_path": "01_core_engine/a.py",
                    "runtime_path": "uim_engine_v2/a.py",
                    "sha256": sha,
                    "size_bytes": len(payload),
                    "drive_file_id": "id_a",
                }
            ],
        }
        drive = _FakeDrive(
            folders={"folder_1": []},
            blobs={
                "manifest_id_01": json.dumps(manifest).encode("utf-8"),
                "sums_id_01": f"{sha}  01_core_engine/a.py\n".encode("utf-8"),
                "id_a": payload,
            },
        )
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(mod.ManifestProvenanceError):
                mod.sync_canonical_source(
                    drive,
                    "folder_1",
                    pathlib.Path(tmp) / "raw",
                    pathlib.Path(tmp) / "rt",
                    manifest_file_id="manifest_id_01",
                    sums_file_id="sums_id_01",
                    strict_version_match=True,
                )

    def test_04_duplicate_identical_resolves_via_pinned_id(self) -> None:
        mod = _load_bootstrap()
        payload = b"print('identical')\n"
        sha = hashlib.sha256(payload).hexdigest()
        manifest = {
            "version": "4.6.1-test",
            "source_version": "4.6.1-test",
            "canonical_folder_id": "folder_1",
            "file_count": 1,
            "files": [
                {
                    "drive_path": "01_core_engine/a.py",
                    "runtime_path": "uim_engine_v2/a.py",
                    "sha256": sha,
                    "size_bytes": len(payload),
                    "drive_file_id": "id_dup_1",
                }
            ],
        }
        drive = _FakeDrive(
            folders={
                "folder_1": [
                    {"id": "f1", "name": "01_core_engine", "mimeType": "application/vnd.google-apps.folder"},
                ],
                "f1": [
                    {"id": "id_dup_1", "name": "a.py", "mimeType": "text/x-python"},
                    {"id": "id_dup_2", "name": "a.py", "mimeType": "text/x-python"},
                ],
            },
            blobs={
                "manifest_id_01": json.dumps(manifest).encode("utf-8"),
                "sums_id_01": f"{sha}  01_core_engine/a.py\n".encode("utf-8"),
                "id_dup_1": payload,
                "id_dup_2": payload,
            },
        )
        with tempfile.TemporaryDirectory() as tmp:
            res = mod.sync_canonical_source(
                drive,
                "folder_1",
                pathlib.Path(tmp) / "raw",
                pathlib.Path(tmp) / "rt",
                manifest_file_id="manifest_id_01",
                sums_file_id="sums_id_01",
                strict_version_match=True,
            )
            self.assertEqual(res.synced_files, 1)
            self.assertTrue(res.used_explicit_file_ids)

    def test_05_duplicate_different_rejected(self) -> None:
        mod = _load_bootstrap()
        good = b"print('good')\n"
        bad = b"print('bad')\n"
        good_sha = hashlib.sha256(good).hexdigest()
        base = {
            "version": "4.6.1-test",
            "source_version": "4.6.1-test",
            "canonical_folder_id": "folder_1",
            "file_count": 1,
            "files": [
                {
                    "drive_path": "01_core_engine/a.py",
                    "runtime_path": "uim_engine_v2/a.py",
                    "sha256": good_sha,
                    "size_bytes": len(good),
                }
            ],
        }
        folders = {
            "folder_1": [
                {"id": "f1", "name": "01_core_engine", "mimeType": "application/vnd.google-apps.folder"},
            ],
            "f1": [
                {"id": "id_good", "name": "a.py", "mimeType": "text/x-python"},
                {"id": "id_bad", "name": "a.py", "mimeType": "text/x-python"},
            ],
        }
        sbytes = f"{good_sha}  01_core_engine/a.py\n".encode("utf-8")
        drive_unpinned = _FakeDrive(
            folders=folders,
            blobs={"manifest_id_01": json.dumps(base).encode(), "sums_id_01": sbytes, "id_good": good, "id_bad": bad},
        )
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(mod.AmbiguousDriveMappingError):
                mod.sync_canonical_source(
                    drive_unpinned,
                    "folder_1",
                    pathlib.Path(tmp) / "raw",
                    pathlib.Path(tmp) / "rt",
                    manifest_file_id="manifest_id_01",
                    sums_file_id="sums_id_01",
                    strict_version_match=True,
                )
        pinned_wrong = json.loads(json.dumps(base))
        pinned_wrong["files"][0]["drive_file_id"] = "id_bad"
        drive_wrong = _FakeDrive(
            folders=folders,
            blobs={"manifest_id_01": json.dumps(pinned_wrong).encode(), "sums_id_01": sbytes, "id_good": good, "id_bad": bad},
        )
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(mod.ChecksumMismatchError):
                mod.sync_canonical_source(
                    drive_wrong,
                    "folder_1",
                    pathlib.Path(tmp) / "raw",
                    pathlib.Path(tmp) / "rt",
                    manifest_file_id="manifest_id_01",
                    sums_file_id="sums_id_01",
                    strict_version_match=True,
                )

    def test_06_full_98_entry_explicit_id_sync(self) -> None:
        mod = _load_bootstrap()
        entries = []
        blobs: dict[str, bytes] = {}
        sum_lines = []
        for idx in range(98):
            payload = f"VALUE_{idx} = {idx}\n".encode("utf-8")
            sha = hashlib.sha256(payload).hexdigest()
            fid = f"drive_id_{idx:03d}"
            dpath = f"01_core_engine/mod_{idx:03d}.py"
            rpath = f"uim_engine_v2/mod_{idx:03d}.py"
            entries.append(
                {
                    "drive_path": dpath,
                    "runtime_path": rpath,
                    "sha256": sha,
                    "size_bytes": len(payload),
                    "drive_file_id": fid,
                }
            )
            blobs[fid] = payload
            sum_lines.append(f"{sha}  {dpath}")
        manifest = {
            "version": "4.6.1-semantic-scene-fidelity-20261231",
            "source_version": "4.6.1-semantic-scene-fidelity-20261231",
            "canonical_folder_id": "1ioLpZRXqFcLwAOmaa2FXi1KiTKqzzWed",
            "file_count": 98,
            "files": entries,
        }
        blobs["m_98"] = json.dumps(manifest).encode("utf-8")
        blobs["s_98"] = ("\n".join(sorted(sum_lines)) + "\n").encode("utf-8")
        drive = _FakeDrive(folders={"1ioLpZRXqFcLwAOmaa2FXi1KiTKqzzWed": []}, blobs=blobs)
        with tempfile.TemporaryDirectory() as tmp:
            res = mod.sync_canonical_source(
                drive,
                "1ioLpZRXqFcLwAOmaa2FXi1KiTKqzzWed",
                pathlib.Path(tmp) / "raw",
                pathlib.Path(tmp) / "rt",
                manifest_file_id="m_98",
                sums_file_id="s_98",
                strict_version_match=True,
            )
            self.assertEqual(res.synced_files, 98)
            self.assertTrue(res.used_explicit_file_ids)


    def test_07_workflow_cloudflare_secret_scoping_and_no_telegram(self) -> None:
        wf_path = REPO_ROOT / ".github" / "workflows" / "uim_canonical_drive_runner.yml"
        wf_text = wf_path.read_text(encoding="utf-8")
        self.assertNotIn("TELEGRAM", wf_text.upper())
        self.assertIn("1ZBjPIRDWwTP68ImLxmmfs_Bwn874yVuL", wf_text)
        self.assertIn("f678a5b438242f0f1e03c01aef14fc934a8cc914725ffc597ff62c097d58aa1b", wf_text)

        steps: list[tuple[str, str]] = []
        current_name = None
        current_lines: list[str] = []
        for line in wf_text.splitlines():
            if line.startswith("      - name: "):
                if current_name is not None:
                    steps.append((current_name, chr(10).join(current_lines)))
                current_name = line[len("      - name: "):].strip()
                current_lines = [line]
            elif current_name is not None:
                current_lines.append(line)
        if current_name is not None:
            steps.append((current_name, chr(10).join(current_lines)))

        expected_cf_steps = {
            "Run canonical healthcheck",
            "Build canonical documentary plan inside single bundle directory",
            "Render chapter with isolated fresh retry dirs and atomic promotion",
            "Assemble final documentary and write recursive deterministic FINAL_SHA256SUMS.txt",
        }
        pre_sync_steps = {
            "Checkout worker repo (trusted bootstrap/ only; no uim_engine_v2 required)",
            "Verify trusted bootstrap self-integrity before import",
            "Run portable bootstrap & manifest unit tests",
            "Verify pre-baked GHCR runner and record environment",
            "Deterministic canonical source sync via verified bootstrap module",
        }
        seen_cf_steps: set[str] = set()
        for name, body in steps:
            has_acct = "secrets.CLOUDFLARE_ACCOUNT_ID" in body
            has_tok = "secrets.CLOUDFLARE_API_TOKEN" in body
            if name in expected_cf_steps:
                self.assertTrue(has_acct, f"Missing CLOUDFLARE_ACCOUNT_ID in step: {name}")
                self.assertTrue(has_tok, f"Missing CLOUDFLARE_API_TOKEN in step: {name}")
                seen_cf_steps.add(name)
            else:
                self.assertFalse(has_acct, f"Unexpected CLOUDFLARE_ACCOUNT_ID in step: {name}")
                self.assertFalse(has_tok, f"Unexpected CLOUDFLARE_API_TOKEN in step: {name}")
            if name in pre_sync_steps:
                self.assertFalse(has_acct or has_tok, f"Pre-sync/sync step leaked Cloudflare secret: {name}")
        self.assertEqual(seen_cf_steps, expected_cf_steps)

    def test_08_healthcheck_cloudflare_diagnostic_no_secret_leak(self) -> None:
        import contextlib, io, textwrap
        wf_path = REPO_ROOT / ".github" / "workflows" / "uim_canonical_drive_runner.yml"
        wf_text = wf_path.read_text(encoding="utf-8")
        marker = "          python - <<'PYEOF'"
        start = wf_text.find("      - name: Run canonical healthcheck")
        self.assertGreaterEqual(start, 0)
        py_start = wf_text.find(marker, start)
        self.assertGreaterEqual(py_start, 0)
        code_start = wf_text.find("          import json, pathlib", py_start)
        code_end = wf_text.find("          PYEOF", code_start)
        snippet = textwrap.dedent(wf_text[code_start:code_end])

        cases = [
            ({"CLOUDFLARE_ACCOUNT_ID": True, "CLOUDFLARE_API_TOKEN": True}, "[CLOUDFLARE CREDS OK]", "CLOUDFLARE_ACCOUNT_ID=present CLOUDFLARE_API_TOKEN=present"),
            ({"CLOUDFLARE_ACCOUNT_ID": False, "CLOUDFLARE_API_TOKEN": False}, "::warning::[CLOUDFLARE CREDS MISSING]", "CLOUDFLARE_ACCOUNT_ID=missing CLOUDFLARE_API_TOKEN=missing"),
            ({"CLOUDFLARE_ACCOUNT_ID": True, "CLOUDFLARE_API_TOKEN": False}, "::warning::[CLOUDFLARE CREDS MISSING]", "CLOUDFLARE_ACCOUNT_ID=present CLOUDFLARE_API_TOKEN=missing"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            hc_file = pathlib.Path(tmp) / "uim_healthcheck.json"
            patched = snippet.replace("/tmp/uim_healthcheck.json", str(hc_file))
            for env_present, expected_tag, expected_detail in cases:
                hc_file.write_text(json.dumps({"env_present": env_present}), encoding="utf-8")
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    exec(compile(patched, "<healthcheck_diag>", "exec"), {})
                out = buf.getvalue()
                self.assertIn(expected_tag, out)
                self.assertIn(expected_detail, out)
                self.assertNotIn("SECRET_FAKE_ACCT_987", out)
                self.assertNotIn("SECRET_FAKE_TOK_654", out)


if __name__ == "__main__":
    unittest.main()
