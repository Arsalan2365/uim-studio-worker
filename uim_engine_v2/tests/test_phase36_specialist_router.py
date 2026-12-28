"""Unit & integration tests for Phase 3.6 V3 Specialist Model Architecture Migration."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw

from uim_engine_v2.editing.gemini_tts import (
    ALLOWED_FREE_TIER_MODELS,
    GEMINI_TTS_FALLBACK_MODEL,
    GEMINI_TTS_PRIMARY_MODEL,
)
from uim_engine_v2.routing import (
    FORBIDDEN_PAID_MODELS,
    MODEL_REGISTRY,
    ROLE_POOLS,
    PersistentQuotaLedger,
    QuotaExhaustedError,
    ResponseCache,
    SpecialistModelRouter,
    UnsupportedModelError,
    choose_transcription_backend,
)
from uim_engine_v2.visual_intelligence import (
    UnifiedWorldLedger,
    VisualBudgetGuard,
    build_hierarchical_blueprint,
    check_color_contrast_qa,
    get_niche_color_system,
    lint_kinetic_text_and_bridges,
    validate_palette_pair,
)


def _ok_body(text: str) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class TestPhase36SpecialistRouter(unittest.TestCase):
    def test_role_pools_strictly_free_and_disjoint_from_paid(self) -> None:
        for role, pool in ROLE_POOLS.items():
            self.assertTrue(len(pool) >= 1, f"Empty pool for {role}")
            for model_id in pool:
                self.assertIn(model_id, MODEL_REGISTRY)
                self.assertTrue(MODEL_REGISTRY[model_id].free_tier_verified)
                self.assertNotIn(model_id, FORBIDDEN_PAID_MODELS)
        # Strict separation: Helium/Hydrogen reserved for visual_director
        self.assertIn("gemini-helium", ROLE_POOLS["visual_director"])
        self.assertIn("gemini-4-hydrogen", ROLE_POOLS["visual_director"])
        self.assertNotIn("gemini-helium", ROLE_POOLS["script_director"])
        self.assertNotIn("gemini-4-hydrogen", ROLE_POOLS["script_director"])
        # TTS preserves Phase 3.3 exact allowlist
        self.assertEqual(ROLE_POOLS["tts"], (GEMINI_TTS_PRIMARY_MODEL, GEMINI_TTS_FALLBACK_MODEL))
        self.assertTrue(set(ROLE_POOLS["tts"]).issubset(ALLOWED_FREE_TIER_MODELS))

    def test_rejects_paid_and_unverified_models(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            router = SpecialistModelRouter(
                ledger=PersistentQuotaLedger(Path(td) / "ledger.json"),
                api_key="dummy-key",
            )
            for forbidden in ("gemini-4-carbon", "gemini-4-neon", "gemini-3.1-pro", "gemini-nano-banana-3", "gemini-omni-1.2-flash", "unknown-model-xyz"):
                with self.assertRaises(UnsupportedModelError):
                    router.validate_model_for_role("script_director", forbidden)
            # Wrong role model rejected
            with self.assertRaises(UnsupportedModelError):
                router.validate_model_for_role("script_director", "gemini-helium")
            with self.assertRaises(UnsupportedModelError):
                router.validate_model_for_role("visual_director", "gemini-3.8-flash")

    def test_rpm_rpd_and_concurrent_atomic_reservation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            now = [1_000_000.0]
            ledger = PersistentQuotaLedger(Path(td) / "ledger.json", clock=lambda: now[0])
            # gemini-helium has RPM=5, RPD=20
            with ThreadPoolExecutor(max_workers=12) as ex:
                results = list(ex.map(lambda _: ledger.try_reserve("gemini-helium"), range(12)))
            approved = sum(1 for ok, _ in results if ok)
            self.assertEqual(approved, 5, "RPM limit must allow exactly 5 concurrent reservations")
            # Advance 61s and verify RPD reaches 20 then blocks
            for batch in range(3):
                now[0] += 61.0
                batch_ok = sum(1 for _ in range(8) if ledger.try_reserve("gemini-helium")[0])
                self.assertEqual(batch_ok, 5)
            now[0] += 61.0
            ok_after_rpd, reason = ledger.try_reserve("gemini-helium")
            self.assertFalse(ok_after_rpd)
            self.assertIn("rpd_exhausted", reason)

    def test_retry_after_cooldown_and_free_only_fallback(self) -> None:
        calls: list[str] = []
        sleeps: list[float] = []

        def fake_transport(url: str, payload: dict, api_key: str):
            model = url.split("/models/")[1].split(":")[0]
            calls.append(model)
            if model == "gemini-3.8-flash":
                return 429, {"error": {"message": "rate limit"}}, {"retry-after": "2"}
            return 200, _ok_body(f"ok from {model}"), {}

        with tempfile.TemporaryDirectory() as td:
            router = SpecialistModelRouter(
                ledger=PersistentQuotaLedger(Path(td) / "ledger.json"),
                cache=ResponseCache(Path(td) / "cache"),
                api_key="dummy-key",
                transport=fake_transport,
                sleeper=sleeps.append,
                max_retries_per_model=1,
            )
            res = router.route_text("script_director", "Write hook for Constantinople 1453.")
            self.assertEqual(res.model_used, "gemini-3.6-flash")
            self.assertTrue(res.fallback_used)
            self.assertEqual(res.text, "ok from gemini-3.6-flash")
            self.assertEqual(sleeps, [2.0])
            self.assertNotIn("gemini-4-carbon", calls)

    def test_cache_hit_and_invalidation(self) -> None:
        call_count = [0]

        def fake_transport(url: str, payload: dict, api_key: str):
            call_count[0] += 1
            return 200, _ok_body("cached_payload"), {}

        with tempfile.TemporaryDirectory() as td:
            cache = ResponseCache(Path(td) / "cache")
            router = SpecialistModelRouter(
                ledger=PersistentQuotaLedger(Path(td) / "ledger.json"),
                cache=cache,
                api_key="dummy-key",
                transport=fake_transport,
            )
            r1 = router.route_text("workhorse", "Summarize chapter 1")
            r2 = router.route_text("workhorse", "Summarize chapter 1")
            self.assertFalse(r1.cache_hit)
            self.assertTrue(r2.cache_hit)
            self.assertEqual(call_count[0], 1)
            key = ResponseCache.make_key("workhorse", "gemini-3.5-flash-lite", "Summarize chapter 1", None)
            self.assertTrue(cache.invalidate(key))
            r3 = router.route_text("workhorse", "Summarize chapter 1")
            self.assertFalse(r3.cache_hit)
            self.assertEqual(call_count[0], 2)

    def test_exhausted_pool_raises_instead_of_paid_fallback(self) -> None:
        def always_fail(url: str, payload: dict, api_key: str):
            return 503, {"error": {"message": "unavailable"}}, {}

        with tempfile.TemporaryDirectory() as td:
            router = SpecialistModelRouter(
                ledger=PersistentQuotaLedger(Path(td) / "ledger.json"),
                api_key="dummy-key",
                transport=always_fail,
                sleeper=lambda _: None,
                max_retries_per_model=0,
            )
            with self.assertRaises(QuotaExhaustedError):
                router.route_text("visual_director", "Plan shot list")

    def test_transcription_backend_selection(self) -> None:
        d1 = choose_transcription_backend(audio_duration_sec=240, prefer_zero_quota=True)
        self.assertEqual(d1.backend, "faster-whisper")
        d2 = choose_transcription_backend(audio_duration_sec=120, prefer_zero_quota=False, gemini_transcribe_rpd_remaining=200)
        self.assertEqual(d2.backend, "gemini-transcribe-1")
        d3 = choose_transcription_backend(audio_duration_sec=3600, prefer_zero_quota=False, gemini_transcribe_rpd_remaining=200)
        self.assertEqual(d3.backend, "faster-whisper")


class TestPhase36VisualIntelligence(unittest.TestCase):
    def test_color_kit_validation_and_contrast_qa(self) -> None:
        self.assertFalse(validate_palette_pair("yellow", "white")[0])
        self.assertFalse(validate_palette_pair("green", "red")[0])
        self.assertTrue(validate_palette_pair("green", "red", allow_profit_loss=True)[0])
        sys_h = get_niche_color_system("history")
        self.assertEqual(sys_h["mood_60"], "#0D0D0D")
        self.assertEqual(sys_h["subject_30"], "#E2E2E2")

        with tempfile.TemporaryDirectory() as td:
            img_path = Path(td) / "contrast.png"
            img = Image.new("RGB", (320, 180), (13, 13, 13))
            draw = ImageDraw.Draw(img)
            draw.rectangle([40, 30, 280, 150], fill=(226, 226, 226))
            img.save(img_path)
            qa = check_color_contrast_qa(img_path)
            self.assertTrue(qa["pass"])

    def test_world_ledger_md5_and_perceptual_dhash_dedupe(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "a.png"
            p2 = Path(td) / "a_copy.png"
            p3 = Path(td) / "b_diff.png"
            img1 = Image.new("RGB", (128, 128), (15, 15, 25))
            d1 = ImageDraw.Draw(img1)
            d1.rectangle([10, 10, 60, 110], fill=(230, 190, 60))
            img1.save(p1)
            img1.save(p2)
            img3 = Image.new("RGB", (128, 128), (15, 15, 25))
            d3 = ImageDraw.Draw(img3)
            d3.ellipse([55, 20, 120, 95], fill=(60, 150, 240))
            d3.rectangle([0, 90, 45, 128], fill=(230, 60, 60))
            img3.save(p3)

            ledger = UnifiedWorldLedger(window_size=3, ledger_path=Path(td) / "world.json")
            self.assertTrue(ledger.register_image(p1, scene_id="s1")[0])
            ok2, r2 = ledger.register_image(p2, scene_id="s2")
            self.assertFalse(ok2)
            self.assertIn("duplicate_md5", r2)
            self.assertTrue(ledger.register_image(p3, scene_id="s3")[0])
            out = ledger.save()
            self.assertTrue(json.loads(out.read_text())["seen_md5_count"] == 2)

    def test_kinetic_text_guard(self) -> None:
        ok, issues = lint_kinetic_text_and_bridges("<h1>1453</h1><p>53 days</p>")
        self.assertTrue(ok, issues)
        ok_bad, bad_issues = lint_kinetic_text_and_bridges(
            "<p>This is a massive wall of text with far more than ten words sitting on a static documentary slide forever.</p>"
        )
        self.assertFalse(ok_bad)
        self.assertTrue(any("word_wall" in x for x in bad_issues))

    def test_hierarchical_blueprint_integrates_with_v2_context_and_renderers(self) -> None:
        chapters = [
            {"scene_id": "c01_hook", "narration": "In 1453, Constantinople stood behind the Theodosian walls for eleven centuries."},
            {"scene_id": "c02_map", "narration": "The Bosphorus strait and Golden Horn connected the Black Sea to the Mediterranean trade corridor."},
            {"scene_id": "c03_cannon", "narration": "Urban cast a massive bronze bombard cannon firing stone balls against the outer masonry wall."},
            {"scene_id": "c04_aftermath", "narration": "Trade ledgers and merchant records shifted westward across the Atlantic after 1453."},
        ]
        guard = VisualBudgetGuard(max_blueprint_calls=4, total_visual_rpd=40)
        bp = build_hierarchical_blueprint(
            episode_id="c1453_phase36_test",
            niche="history",
            chapters=chapters,
            budget_guard=guard,
        )
        self.assertEqual(bp.stage_count, 2)
        self.assertEqual(len(bp.scenes), 4)
        self.assertEqual(bp.budget_remaining_after_blueprint, 38)
        # Ensure distinct style allocations (sliding window anti-repeat)
        anims = [s.style_bundle["text_animation"] for s in bp.scenes]
        self.assertEqual(len(set(anims)), 4)
        # Ensure V2 renderer integration populated real renderer names
        renderers = {s.renderer_selected for s in bp.scenes}
        self.assertTrue(len(renderers) >= 2, f"Expected diverse V2 renderers, got {renderers}")
        # Verify JSON serializable
        encoded = json.dumps(bp.to_dict())
        self.assertIn("c02_map", encoded)


if __name__ == "__main__":
    unittest.main()
