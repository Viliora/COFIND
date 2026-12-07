import unittest

from coffee_shop_discovery_heuristics import evaluate_place, name_blacklisted


class CoffeeShopDiscoveryHeuristicsTests(unittest.TestCase):
    def test_name_blacklist_rejects(self):
        place = {
            'displayName': {'text': 'Warkop Pak Tigor'},
            'rating': 4.5,
            'userRatingCount': 100,
        }
        result = evaluate_place(place)
        self.assertFalse(result['keep'])
        self.assertEqual(result['reject_reason'], 'name_blacklist')
        self.assertTrue(name_blacklisted('Warung Kopi Jaya'))

    def test_low_review_count_rejects(self):
        place = {
            'displayName': {'text': 'Kopi Senja'},
            'rating': 4.8,
            'userRatingCount': 5,
        }
        result = evaluate_place(place)
        self.assertFalse(result['keep'])
        self.assertIn('user_ratings', result['reject_reason'] or '')

    def test_whitelist_keywords_increase_score(self):
        place = {
            'displayName': {'text': 'Canvas Coffee'},
            'rating': 4.5,
            'userRatingCount': 80,
            'priceLevel': 'PRICE_LEVEL_MODERATE',
            'reviews': [
                {'text': {'text': 'Interior aesthetic dan pastry enak'}},
                {'text': {'text': 'Cocok wfc dengan manual brew v60'}},
            ],
        }
        result = evaluate_place(place)
        self.assertTrue(result['keep'])
        self.assertGreaterEqual(result['aesthetic_score'], 3)
        self.assertIn('aesthetic', result['keyword_hits'])


if __name__ == '__main__':
    unittest.main()
