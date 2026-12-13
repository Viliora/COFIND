import json
import os
import unittest
from unittest.mock import patch

from generation.claim_verifier import (
    faithfulness_context_quotes,
    lexically_supported,
    quote_only_summary,
    split_sentences,
    trimmed_prefix,
    verifier_context_quotes,
    verify_summary,
)

QUOTES = [
    'mushola nyaman',
    'mushollanya bersih',
    'kcil ya kalo bawa mobil agak sdikit PR cari space parkir hny muat 10-15 mobil',
]
SUMMARY = (
    'Upz Coffee punya musholla yang nyaman dan bersih. '
    'Parkirnya luas banget untuk mobil. '
    'Belum ada yang menyebut soal wifi di ulasan.'
)


def _llm(verdicts):
    def call(_messages):
        return json.dumps([{'i': i, 'supported': v} for i, v in enumerate(verdicts, start=1)])

    return call


class SplitSentencesTests(unittest.TestCase):
    def test_splits_and_keeps_text(self):
        self.assertEqual(
            split_sentences(SUMMARY),
            [
                'Upz Coffee punya musholla yang nyaman dan bersih.',
                'Parkirnya luas banget untuk mobil.',
                'Belum ada yang menyebut soal wifi di ulasan.',
            ],
        )

    def test_keeps_closing_quote_with_sentence(self):
        self.assertEqual(
            split_sentences('Kata ulasan "enak banget." Lalu tenang.'),
            ['Kata ulasan "enak banget."', 'Lalu tenang.'],
        )


class VerifySummaryTests(unittest.TestCase):
    def setUp(self):
        os.environ.pop('COFIND_CLAIM_VERIFIER', None)

    def test_drops_unsupported_keeps_order_and_wording(self):
        kept, stats = verify_summary(
            SUMMARY, QUOTES, 'Upz Coffee', llm_call=_llm([True, False, False])
        )
        self.assertEqual(kept, 'Upz Coffee punya musholla yang nyaman dan bersih.')
        self.assertEqual(stats['method'], 'llm')
        self.assertEqual((stats['checked'], stats['dropped']), (3, 2))
        self.assertIn('Belum ada yang menyebut soal wifi di ulasan.', stats['dropped_sentences'])

    def test_dropped_opening_removes_dangling_connector(self):
        summary = (
            'Upz Coffee punya wifi kencang. '
            'Meski begitu, musholla di sana nyaman dan bersih. '
            'Selain itu, parkirnya sempit.'
        )
        kept, _stats = verify_summary(summary, QUOTES, 'Upz', llm_call=_llm([False, True, True]))
        self.assertEqual(kept, 'Musholla di sana nyaman dan bersih. Selain itu, parkirnya sempit.')

    def test_connector_kept_when_opening_survives(self):
        summary = 'Musholla di sana nyaman. Namun, parkirnya sempit.'
        kept, _stats = verify_summary(summary, QUOTES, 'Upz', llm_call=_llm([True, True]))
        self.assertEqual(kept, summary)

    def test_partial_keeps_verbatim_prefix(self):
        summary = (
            'Tempat ini menyediakan area indoor serta outdoor dengan banyak spot foto yang estetik '
            'buat konten visual kamu. Parkirnya luas.'
        )
        answer = json.dumps(
            [
                {
                    'i': 1,
                    'status': 'partial',
                    'keep': 'Tempat ini menyediakan area indoor serta outdoor dengan banyak spot foto yang estetik',
                },
                {'i': 2, 'status': 'none'},
            ]
        )
        kept, stats = verify_summary(
            summary, ['ada indoor outdoor banyak spot foto'], 'X', llm_call=lambda _m: answer
        )
        self.assertEqual(
            kept,
            'Tempat ini menyediakan area indoor serta outdoor dengan banyak spot foto yang estetik.',
        )
        self.assertEqual((stats['trimmed'], stats['dropped']), (1, 1))

    def test_partial_with_rewritten_keep_is_dropped(self):
        answer = json.dumps(
            [{'i': 1, 'status': 'partial', 'keep': 'Ada musholla yang bersih di sini'}]
        )
        kept, stats = verify_summary(
            'Upz Coffee punya musholla yang nyaman dan bersih.',
            QUOTES,
            'Upz',
            llm_call=lambda _m: answer,
        )
        self.assertEqual(kept, '')
        self.assertEqual(stats['dropped'], 1)

    def test_all_dropped_returns_empty(self):
        kept, stats = verify_summary(
            SUMMARY, QUOTES, 'Upz Coffee', llm_call=_llm([False, False, False])
        )
        self.assertEqual(kept, '')
        self.assertEqual(stats['dropped'], 3)

    def test_llm_error_falls_back_to_lexical(self):
        def boom(_messages):
            raise RuntimeError('quota')

        kept, stats = verify_summary(SUMMARY, QUOTES, 'Upz Coffee', llm_call=boom)
        self.assertEqual(stats['method'], 'lexical_fallback')
        self.assertIn('musholla', kept.lower())
        self.assertNotIn('wifi', kept.lower())

    def test_incomplete_llm_answer_falls_back_to_lexical(self):
        kept, stats = verify_summary(
            SUMMARY,
            QUOTES,
            'Upz Coffee',
            llm_call=lambda _m: '[{"i":1,"supported":true}]',
        )
        self.assertEqual(stats['method'], 'lexical_fallback')

    def test_no_context_drops_everything(self):
        kept, stats = verify_summary(SUMMARY, [], 'Upz Coffee', llm_call=_llm([True, True, True]))
        self.assertEqual(kept, '')
        self.assertEqual(stats['method'], 'no_context')

    def test_flag_off_returns_text_unchanged(self):
        with patch.dict(os.environ, {'COFIND_CLAIM_VERIFIER': 'false'}):
            kept, stats = verify_summary(SUMMARY, QUOTES, 'Upz Coffee', llm_call=_llm([False] * 3))
        self.assertEqual(kept, SUMMARY)
        self.assertEqual(stats['method'], 'off')

    def test_prompt_contains_prefixed_quotes(self):
        seen = {}

        def call(messages):
            seen['user'] = messages[-1]['content']
            return json.dumps([{'i': i, 'supported': True} for i in (1, 2, 3)])

        verify_summary(SUMMARY, QUOTES, 'Upz Coffee', llm_call=call)
        self.assertIn('- [Upz Coffee] mushola nyaman', seen['user'])
        self.assertIn('3. Belum ada yang menyebut soal wifi di ulasan.', seen['user'])


class TrimmedPrefixTests(unittest.TestCase):
    def test_cuts_at_word_boundary_and_drops_dangling_connector(self):
        sent = 'Kopi enak dan tempatnya nyaman buat kerja seharian.'
        self.assertEqual(
            trimmed_prefix(sent, 'Kopi enak dan tempatnya nyaman buat'),
            'Kopi enak dan tempatnya nyaman.',
        )

    def test_rejects_mid_word_short_or_non_prefix(self):
        sent = 'Kopi enak dan tempatnya nyaman.'
        self.assertIsNone(trimmed_prefix(sent, 'Kopi en'))
        self.assertIsNone(trimmed_prefix(sent, 'Kopi enak dan'))  # < 4 kata setelah dipangkas
        self.assertIsNone(trimmed_prefix(sent, 'tempatnya nyaman'))  # bukan awal kalimat
        self.assertIsNone(trimmed_prefix(sent, sent))  # bukan pemangkasan


class ContextTests(unittest.TestCase):
    def test_summary_context_first_and_dedup(self):
        evidence = {
            'summary_context_quotes': [{'quote': 'B'}, {'quote': 'A'}],
            'modal_display_quotes': [{'quote': 'A'}, {'quote': 'C'}],
            'review_quotes': [{'text': 'D'}],
        }
        self.assertEqual(faithfulness_context_quotes(evidence), ['B', 'A', 'C', 'D'])
        self.assertEqual(faithfulness_context_quotes(evidence, limit=2), ['B', 'A'])

    def test_verifier_context_equals_export_context(self):
        evidence = {
            'summary_context_quotes': [{'quote': 'x' * 400}],
            'modal_display_quotes': [{'quote': 'C'}],
        }
        self.assertEqual(verifier_context_quotes(evidence), ['x' * 280, 'C'])
        self.assertEqual(verifier_context_quotes(evidence), faithfulness_context_quotes(evidence))

    def test_frozen_contexts_win(self):
        evidence = {'faithfulness_contexts': ['A', 'B'], 'modal_display_quotes': [{'quote': 'Z'}]}
        self.assertEqual(faithfulness_context_quotes(evidence), ['A', 'B'])

    def test_export_uses_same_quotes_with_shop_prefix(self):
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'eval'))
        from export_ragas_dataset import _build_response, _collect_contexts

        evidence = {
            'summary_context_quotes': [{'quote': 'mushola nyaman'}],
            'modal_display_quotes': [{'quote': 'mushollanya bersih'}],
        }
        self.assertEqual(
            _collect_contexts(evidence, 'Upz'),
            ['[Upz] mushola nyaman', '[Upz] mushollanya bersih'],
        )
        rec = {
            'name': 'Upz',
            'llm_fit': {'reason': 'teks CE'},
            'explanation': 'Musholla nyaman.',
            'supporting_evidence': evidence,
        }
        self.assertNotIn('teks CE', _build_response(rec))

    def test_verifier_context_from_review_quotes(self):
        self.assertEqual(verifier_context_quotes({'review_quotes': [{'text': 'D'}]}), ['D'])


class HelpersIntegrationTests(unittest.TestCase):
    def setUp(self):
        os.environ.pop('COFIND_CLAIM_VERIFIER', None)

    def _shops(self):
        return [
            {
                'place_id': 'a',
                'name': 'Upz Coffee',
                'evidence': {'summary_context_quotes': [{'quote': q} for q in QUOTES]},
            },
            {
                'place_id': 'b',
                'name': 'Kopi B',
                'evidence': {'summary_context_quotes': [{'quote': 'wifi kencang'}]},
            },
        ]

    def test_drops_sentences_and_quote_only_fallback(self):
        from recommendation.summary import _verify_summary_claims

        def fake(messages):
            user = messages[-1]['content']
            if 'Upz Coffee' in user:
                return json.dumps(
                    [
                        {'i': 1, 'supported': True},
                        {'i': 2, 'supported': False},
                        {'i': 3, 'supported': False},
                    ]
                )
            return json.dumps([{'i': 1, 'supported': False}])

        summaries = {'a': SUMMARY, 'b': 'Kopi B punya live music tiap malam.'}
        shops = self._shops()
        with patch('generation.claim_verifier._default_llm_call', side_effect=fake):
            out, stats = _verify_summary_claims(shops, summaries)
        # Konteks yang diperiksa dibekukan untuk export RAGAS.
        self.assertEqual(shops[0]['evidence']['faithfulness_contexts'], QUOTES)
        self.assertEqual(out['a'], 'Upz Coffee punya musholla yang nyaman dan bersih.')
        self.assertEqual(out['b'], 'Ulasan pengunjung Kopi B menyebut "wifi kencang".')
        self.assertEqual(
            (stats['checked'], stats['dropped'], stats['fallback_quote_only']), (4, 3, 1)
        )

    def test_flag_off_keeps_summaries(self):
        from recommendation.summary import _verify_summary_claims

        summaries = {'a': SUMMARY, 'b': 'x.'}
        with patch.dict(os.environ, {'COFIND_CLAIM_VERIFIER': 'false'}):
            out, stats = _verify_summary_claims(self._shops(), summaries)
        self.assertEqual(out, summaries)
        self.assertFalse(stats['enabled'])


class FallbackTests(unittest.TestCase):
    def test_quote_only_summary_is_verbatim(self):
        text = quote_only_summary(['mushola nyaman.', 'mushollanya bersih'], 'Upz')
        self.assertEqual(
            text, 'Ulasan pengunjung Upz menyebut "mushola nyaman" dan "mushollanya bersih".'
        )
        self.assertEqual(quote_only_summary([], 'Upz'), '')

    def test_lexical_ignores_shop_name(self):
        self.assertFalse(lexically_supported('Upz Coffee recommended.', QUOTES, 'Upz Coffee'))
        self.assertTrue(
            lexically_supported('Musholla nyaman dan bersih.', ['musholla nyaman bersih'])
        )


if __name__ == '__main__':
    unittest.main()
