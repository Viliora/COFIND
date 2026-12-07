from __future__ import annotations

import unittest

from query.pill_aliases import normalize_pill_key, normalize_pill_keys


class PillKeyAliasTests(unittest.TestCase):
    def test_normalize_pill_keys(self):
        self.assertEqual(
            normalize_pill_keys(['instagrammable', 'meeting_sosialisasi']),
            ['photogenic', 'meeting'],
        )

    def test_normalize_single_key(self):
        self.assertEqual(normalize_pill_key('nongkrong_hangout'), 'hangout')


if __name__ == '__main__':
    unittest.main()
