"""Lookup ABSA metadata tanpa memuat model."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault('COFIND_ABSA_RUNTIME', 'false')

from absa_metadata import (  # noqa: E402
    absa_metadata_enabled,
    classify_clauses_from_metadata,
)


class AbsaMetadataTests(unittest.TestCase):
    def test_metadata_mode_default_when_runtime_off(self):
        with patch.dict(os.environ, {'COFIND_ABSA_ENABLED': 'true', 'COFIND_ABSA_RUNTIME': 'false'}):
            self.assertTrue(absa_metadata_enabled())

    @patch('absa_metadata.fetch_for_clauses')
    def test_classify_positive_clause(self, mock_fetch):
        from clause_aspect_sentiment_store import clause_text_hash

        clause = 'Wifinya kencang buat nugas'
        ch = clause_text_hash(clause)
        mock_fetch.return_value = {
            (ch, 'wifi_kencang'): {'sentiment': 'positif', 'confidence': 0.9, 'model_id': 't'},
        }
        verdicts, tele = classify_clauses_from_metadata(
            [clause],
            aspect_keys=['wifi_kencang'],
            min_confidence=0.35,
        )
        self.assertEqual(verdicts[clause]['sentiment'], 'positif')
        self.assertEqual(verdicts[clause]['source'], 'metadata')
        self.assertEqual(int(tele['from_metadata']), 1)


if __name__ == '__main__':
    unittest.main()