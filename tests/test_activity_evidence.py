import unittest

from recommendation.activity_evidence import (
    compile_matcher,
    score_support,
    shop_has_contradiction,
    shop_has_support,
)


class ActivityEvidenceTests(unittest.TestCase):
    def test_kerja_wfc_has_support(self):
        matcher = compile_matcher(['kerja'])
        reviews = [{'text': 'nyaman wfc seharian ngerjain kerjaan'}]
        self.assertTrue(shop_has_support(reviews, ['wfc'], matcher=matcher))
        self.assertGreater(score_support('santai wfc laptopan', matcher), 0)

    def test_rejection_is_contradiction(self):
        matcher = compile_matcher(['kerja'])
        reviews = [{'text': 'Tidak cocok untuk kerja di sini, terlalu berisik.'}]
        self.assertTrue(shop_has_contradiction(reviews, matcher, activity_tokens=['kerja']))


if __name__ == '__main__':
    unittest.main()
