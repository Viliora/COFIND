"""Evidence Verifier: relevansi (cross-encoder) + polaritas leksikal → supporting / caveat / irrelevant."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evidence_verifier import (  # noqa: E402
    LABEL_CAVEAT,
    LABEL_IRRELEVANT,
    LABEL_SUPPORTING,
    lookup_verdict,
    need_text_for,
    quote_key,
    verify_quotes,
)

POS = 'Wifi di sini kencang banget, cocok buat kerja seharian.'
NEG = 'Sayangnya wifi lemot dan sering putus waktu dipakai kerja.'
OFF = 'Pelayannya ramah dan harganya cukup terjangkau untuk mahasiswa.'


class EvidenceVerifierTests(unittest.TestCase):
    @patch('semantic_match.score_documents', return_value=([], {'skipped': 'model_unavailable'}))
    def test_lexical_only_when_model_unavailable(self, _emb):
        verdicts, tel = verify_quotes([POS, NEG, OFF], need_text='Wi-Fi cepat', pills=['wifi_kencang'])
        self.assertEqual(verdicts[quote_key(POS)]['label'], LABEL_SUPPORTING)
        self.assertEqual(verdicts[quote_key(NEG)]['label'], LABEL_CAVEAT)
        self.assertEqual(verdicts[quote_key(OFF)]['label'], LABEL_IRRELEVANT)
        self.assertEqual(tel['relevance_source'], 'lexical')
        self.assertEqual(tel['quotes'], 3)

    @patch.dict(os.environ, {'COFIND_EVIDENCE_MIN_SIMILARITY': '0.8'})
    @patch('semantic_match.score_documents')
    def test_embedding_marks_semantic_match_relevant(self, emb):
        semantic = 'Tempatnya bikin betah buka laptop berjam-jam.'
        emb.return_value = ([0.91, 0.62], {'encoded': 2, 'skipped': None})
        verdicts, tel = verify_quotes(
            [semantic, OFF], need_text='tempat kerja nyaman', pills=[], keywords=['wfc'],
        )
        self.assertEqual(verdicts[quote_key(semantic)]['label'], LABEL_SUPPORTING)
        self.assertEqual(verdicts[quote_key(OFF)]['label'], LABEL_IRRELEVANT)
        self.assertEqual(tel['relevance_source'], 'embedding')

    @patch.dict(os.environ, {'COFIND_EVIDENCE_RELEVANCE': 'cross_encoder', 'COFIND_EVIDENCE_MIN_RELEVANCE': '-2'})
    @patch('cross_encoder.score_pairs')
    def test_cross_encoder_backend(self, ce):
        semantic = 'Tempatnya bikin betah buka laptop berjam-jam.'
        ce.return_value = [3.1, -5.0]
        verdicts, tel = verify_quotes(
            [semantic, OFF], need_text='tempat kerja nyaman', pills=[], keywords=['wfc'],
        )
        self.assertEqual(verdicts[quote_key(semantic)]['label'], LABEL_SUPPORTING)
        self.assertEqual(verdicts[quote_key(OFF)]['label'], LABEL_IRRELEVANT)
        self.assertEqual(tel['relevance_source'], 'cross_encoder')

    @patch('semantic_match.score_documents', return_value=([], {'skipped': 'no_input'}))
    def test_free_text_keywords_produce_verdicts(self, _emb):
        verdicts, _ = verify_quotes([NEG], need_text='wifi kencang', keywords=['wifi'])
        self.assertEqual(verdicts[quote_key(NEG)]['label'], LABEL_CAVEAT)

    def test_empty_quotes_skipped(self):
        verdicts, tel = verify_quotes([], need_text='x')
        self.assertEqual(verdicts, {})
        self.assertEqual(tel['skipped'], 'no_quotes')

    def test_lookup_matches_resnipped_fragment(self):
        verdicts = {quote_key(POS): {'label': LABEL_SUPPORTING}}
        self.assertEqual(lookup_verdict(verdicts, POS)['label'], LABEL_SUPPORTING)
        self.assertEqual(lookup_verdict(verdicts, 'wifi di sini kencang banget, cocok buat kerja')['label'], LABEL_SUPPORTING)
        self.assertIsNone(lookup_verdict(verdicts, 'wifi'))
        self.assertIsNone(lookup_verdict({}, POS))

    def test_need_text(self):
        self.assertEqual(need_text_for([], 'kafe tenang'), 'kafe tenang')
        self.assertIn('Wi-Fi', need_text_for(['wifi_kencang']))
        self.assertEqual(need_text_for([]), '')


if __name__ == '__main__':
    unittest.main()
