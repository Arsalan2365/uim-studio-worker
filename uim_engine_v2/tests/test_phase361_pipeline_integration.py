"""Phase 3.6.1 Production Integration, Parallel Runner Quota & Crash-Recovery Tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest

from uim_engine_v2.editing import episode_pipeline
from uim_engine_v2.routing import PersistentQuotaLedger, ROLE_POOLS


class TestPhase361IntegrationAudit(unittest.TestCase):
    def test_episode_pipeline_imports_and_wires_phase36_modules(self) -> None:
        # Verify production module directly references Phase 3.6 router & blueprint (not just unit tests)
        src = Path(episode_pipeline.__file__).read_text(encoding="utf-8")
        self.assertIn("build_hierarchical_blueprint", src)
        self.assertIn("UnifiedWorldLedger", src)
        self.assertIn("choose_transcription_backend", src)
        self.assertIn("phase36_world_blueprint.json", src)
        self.assertIn("phase36_world_ledger.json", src)
        self.assertIn("phase36_model_routing_manifest.json", src)
        # Verify TTS adapter remains wired unchanged
        self.assertIn("synthesize_charon_tts", src)
        self.assertEqual(ROLE_POOLS["tts"], ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"))

    def test_parallel_runner_share_caps_2_5_10_runners(self) -> None:
        # Simulate independent GitHub Actions runners using conservative runner_share_fraction
        for num_runners in (2, 5, 10):
            share = 1.0 / num_runners
            total_approved_across_runners = 0
            # gemini-3.5-flash-lite has global RPD=500, RPM=15
            for r_idx in range(num_runners):
                with tempfile.TemporaryDirectory() as td:
                    now = [2_000_000.0]
                    ledger = PersistentQuotaLedger(
                        Path(td) / f"runner_{r_idx}.json",
                        runner_share_fraction=share,
                        clock=lambda: now[0],
                    )
                    approved = 0
                    # Burst requests across minute windows until runner hits its conservative cap
                    for _ in range(100):
                        ok, _ = ledger.try_reserve("gemini-3.5-flash-lite")
                        if ok:
                            approved += 1
                        else:
                            now[0] += 61.0
                            ok2, _ = ledger.try_reserve("gemini-3.5-flash-lite")
                            if ok2:
                                approved += 1
                            else:
                                break
                    total_approved_across_runners += approved
            # With conservative sharing, total across ALL independent runners must never exceed 500 RPD
            self.assertLessEqual(
                total_approved_across_runners,
                500,
                f"{num_runners} independent runners exceeded global 500 RPD: {total_approved_across_runners}",
            )

    def test_corrupt_ledger_crash_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lp = Path(td) / "corrupt_ledger.json"
            lp.write_text("{truncated json crash...", encoding="utf-8")
            ledger = PersistentQuotaLedger(lp)
            ok, reason = ledger.try_reserve("gemini-decision-2")
            self.assertTrue(ok, f"Expected clean recovery from corrupt ledger, got {reason}")
            reloaded = json.loads(lp.read_text(encoding="utf-8"))
            self.assertEqual(reloaded["models"]["gemini-decision-2"]["count_today"], 1)

    def test_concurrent_processes_on_same_ledger_respect_rpm(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            now = [3_000_000.0]
            lp = Path(td) / "shared_local.json"
            ledger = PersistentQuotaLedger(lp, clock=lambda: now[0])
            # gemini-3.8-flash-tts has RPM=3
            with ThreadPoolExecutor(max_workers=10) as ex:
                res = list(ex.map(lambda _: ledger.try_reserve("gemini-3.8-flash-tts"), range(10)))
            self.assertEqual(sum(1 for ok, _ in res if ok), 3)


if __name__ == "__main__":
    unittest.main()
