"""Route pill vs free text untuk export RAGAS."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "eval"))

import export_ragas_dataset as export_mod  # noqa: E402


class ExportRagasPipelineInputsTests(unittest.TestCase):
    def test_free_text_route_uses_normalized_query_not_pills(self):
        query = {
            "id": "rq-free-01",
            "route": "free_text",
            "input": {"query_text": "coffee shop nyaman"},
        }
        pills, query_text = export_mod._pipeline_inputs_from_query(query)
        self.assertEqual(pills, [])
        self.assertTrue(query_text)

    def test_pill_route_ignores_query_text(self):
        query = {
            "id": "rq-pill-01",
            "route": "pill",
            "input": {"pills": ["kerja", "musholla"], "query_text": "abaikan"},
        }
        pills, query_text = export_mod._pipeline_inputs_from_query(query)
        self.assertEqual(pills, ["kerja", "musholla"])
        self.assertEqual(query_text, "")

    def test_strips_empty_pill_tokens(self):
        query = {
            "route": "pill",
            "input": {"pills": ["meeting_sosialisasi", "", "  "]},
        }
        pills, _ = export_mod._pipeline_inputs_from_query(query)
        self.assertEqual(pills, ["meeting_sosialisasi"])


if __name__ == "__main__":
    unittest.main()