from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "bootstrap" / "semantic_qa_gate.py"


def valid_qa() -> dict:
    return {
        "status": "PASS",
        "chapters": [{
            "chapter_id": "c01",
            "status": "PASS",
            "dispatch_log": [{"shot_id": "s01", "asset_status": "fulfilled", "dispatch_note": "verified"}],
            "visual_critic": {"enabled": True, "shots_inspected": 1, "defect_records": []},
            "fulfillment_summary": {"unfulfilled_archival": 0},
        }],
        "visual_critic_summary": {"shots_inspected": 1},
    }


class SemanticQAGateTests(unittest.TestCase):
    def run_gate(self, qa: dict | str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "qa.json"
            path.write_text(qa if isinstance(qa, str) else json.dumps(qa), encoding="utf-8")
            return subprocess.run([sys.executable, str(GATE), str(path)], text=True, capture_output=True)

    def test_valid_fully_inspected_shot_passes(self) -> None:
        result = self.run_gate(valid_qa())
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("[VISUAL-QA GATE: PASS]", result.stdout)

    def test_unfulfilled_archival_shot_blocks_publication(self) -> None:
        qa = valid_qa()
        qa["chapters"][0]["dispatch_log"][0]["asset_status"] = "unfulfilled"
        qa["chapters"][0]["fulfillment_summary"]["unfulfilled_archival"] = 1
        result = self.run_gate(qa)
        self.assertEqual(result.returncode, 1)
        self.assertIn("asset_status=unfulfilled", result.stderr)
        self.assertIn("unfulfilled_archival=1", result.stderr)

    def test_incomplete_critic_coverage_blocks_publication(self) -> None:
        qa = valid_qa()
        qa["chapters"][0]["visual_critic"]["shots_inspected"] = 0
        qa["visual_critic_summary"]["shots_inspected"] = 0
        result = self.run_gate(qa)
        self.assertEqual(result.returncode, 1)
        self.assertIn("critic coverage 0/1", result.stderr)

    def test_recorded_critic_defect_blocks_publication(self) -> None:
        qa = valid_qa()
        qa["chapters"][0]["visual_critic"]["defect_records"] = [{"shot_id": "s01", "defect": "text_overflow"}]
        result = self.run_gate(qa)
        self.assertEqual(result.returncode, 1)
        self.assertIn("unresolved critic defects=1", result.stderr)

    def test_invalid_json_fails_closed(self) -> None:
        result = self.run_gate("{not-json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("missing/invalid QA JSON", result.stderr)


if __name__ == "__main__":
    unittest.main()
