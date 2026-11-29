"""ABSA store + service (rule-based pill mapping)."""

from __future__ import annotations

import unittest

import app as A
from review_aspect_sentiment_service import analyze_review_text
from pill_aspect_sentiment import review_sentiment_for_pill


class ReviewAspectSentimentServiceTests(unittest.TestCase):
    def test_analyze_wifi_negative_in_memory(self):
        text = "Kopinya enak, tapi wifinya lemot buat kerja."
        rows = analyze_review_text(
            1,
            "ChIJtest",
            text,
            persist=False,
        )
        keys = {r["aspect_key"]: r["sentiment"] for r in rows}
        self.assertEqual(keys.get("wifi_kencang"), "negative")

    def test_skip_irrelevant_without_all_aspects(self):
        text = "Kopinya enak, pelayanan ramah."
        rows = analyze_review_text(2, "ChIJtest", text, persist=False, all_aspects=False)
        self.assertFalse(any(r["aspect_key"] == "wifi_kencang" for r in rows))

    def test_all_aspects_includes_neutral_wifi(self):
        text = "Kopinya enak, pelayanan ramah."
        rows = analyze_review_text(3, "ChIJtest", text, persist=False, all_aspects=True)
        wifi = next((r for r in rows if r["aspect_key"] == "wifi_kencang"), None)
        self.assertIsNotNone(wifi)
        self.assertEqual(wifi["sentiment"], "neutral")

    def test_consistent_with_pill_aspect_sentiment(self):
        text = "Parkir luas dan mudah untuk mobil."
        sent = review_sentiment_for_pill(text, "parkir_luas", A.PILL_MAPPING)
        rows = analyze_review_text(4, "ChIJtest", text, persist=False)
        park = next(r for r in rows if r["aspect_key"] == "parkir_luas")
        self.assertEqual(park["sentiment"], sent)


if __name__ == "__main__":
    unittest.main()