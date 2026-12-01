from __future__ import annotations

import unittest

from pill_key_aliases import normalize_pill_key, normalize_pill_keys, normalize_vote_best_for_token


class PillKeyAliasTests(unittest.TestCase):
    def test_normalize_pill_keys(self):
        self.assertEqual(
            normalize_pill_keys(["instagrammable", "bermain game", "meeting_sosialisasi"]),
            ["photogenic", "gaming", "meeting"],
        )

    def test_normalize_vote_tokens(self):
        self.assertEqual(normalize_vote_best_for_token("nge_game"), "gaming")
        self.assertEqual(normalize_vote_best_for_token("instagrammable"), "photogenic")
        self.assertEqual(normalize_pill_key("nongkrong_hangout"), "hangout")


if __name__ == "__main__":
    unittest.main()