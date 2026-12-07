"""Penyaringan label evaluasi ke toko aktif."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "eval"))

from active_shops import filter_judgments  # noqa: E402

JUDGMENTS = {
    "q1": {"A": 3.0, "B": 2.0, "GONE": 3.0},
    "q2": {"GONE": 3.0, "GONE2": 1.0},     # semua relevan sudah dihapus
    "q3": {"A": 0.0, "GONE": 3.0},         # sisa toko aktif hanya grade 0
}


class FilterJudgmentsTests(unittest.TestCase):
    def test_removed_shops_dropped(self):
        out = filter_judgments(JUDGMENTS, active={"A", "B"}, keep_removed=False, quiet=True)
        self.assertEqual(out["q1"], {"A": 3.0, "B": 2.0})

    def test_query_without_relevant_active_shop_dropped(self):
        out = filter_judgments(JUDGMENTS, active={"A", "B"}, keep_removed=False, quiet=True)
        self.assertNotIn("q2", out)
        self.assertNotIn("q3", out)

    def test_keep_removed_flag_returns_everything(self):
        out = filter_judgments(JUDGMENTS, active={"A"}, keep_removed=True, quiet=True)
        self.assertEqual(out, JUDGMENTS)

    def test_empty_active_set_means_no_filtering(self):
        out = filter_judgments(JUDGMENTS, active=set(), keep_removed=False, quiet=True)
        self.assertEqual(out, JUDGMENTS)

    def test_input_not_mutated(self):
        before = {q: dict(r) for q, r in JUDGMENTS.items()}
        filter_judgments(JUDGMENTS, active={"A"}, keep_removed=False, quiet=True)
        self.assertEqual(JUDGMENTS, before)


if __name__ == "__main__":
    unittest.main()
