"""Strategi retrieval: sparse tidak memanggil dense, dense tidak memanggil BM25, fallback ke hybrid."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from retrieval import hybrid as hybrid_retrieval  # noqa: E402

PROFILES = [
    {'place_id': f'p{i}', 'name': f'Kopi {i}', 'reviews': [{'text': 'kopi enak'}]}
    for i in range(10)
]


def _bm25(n):
    return ({f'p{i}': float(10 - i) for i in range(n)}, {'bm25_shops': n})


def _dense(n):
    return ({f'p{9 - i}': 0.9 - i * 0.01 for i in range(n)}, {'pool': 'ann'})


class RetrievalStrategyModeTests(unittest.TestCase):
    def _run(self, mode, *, bm25_n=10, dense_n=10):
        with (
            patch.object(
                hybrid_retrieval, 'score_bm25_for_hybrid_retrieval', return_value=_bm25(bm25_n)
            ) as bm25,
            patch.object(
                hybrid_retrieval, 'score_shops_dense', return_value=_dense(dense_n)
            ) as dense,
        ):
            result = hybrid_retrieval.retrieve_top_k_by_text(
                PROFILES,
                query_tokens=['musholla'],
                dense_query_text='coffee shop dengan musholla',
                top_k=7,
                retrieval_mode=mode,
            )
        return result, bm25, dense

    def test_sparse_skips_dense(self):
        result, bm25, dense = self._run('sparse')
        bm25.assert_called_once()
        dense.assert_not_called()
        tel = result['telemetry']
        self.assertEqual(tel['retrieval_strategy'], 'sparse')
        self.assertEqual(tel['mode'], 'sparse_only')
        self.assertFalse(tel['strategy_fallback'])
        self.assertEqual(result['candidates'][0]['place_id'], 'p0')

    def test_dense_skips_bm25(self):
        result, bm25, dense = self._run('dense')
        bm25.assert_not_called()
        dense.assert_called_once()
        self.assertEqual(result['telemetry']['mode'], 'dense_only')
        self.assertEqual(result['candidates'][0]['place_id'], 'p9')

    def test_hybrid_runs_both(self):
        result, bm25, dense = self._run('hybrid')
        bm25.assert_called_once()
        dense.assert_called_once()
        self.assertEqual(result['telemetry']['retrieval_strategy'], 'hybrid')

    def test_default_is_hybrid(self):
        result, bm25, dense = self._run(None)
        bm25.assert_called_once()
        dense.assert_called_once()

    def test_sparse_with_too_few_candidates_falls_back(self):
        result, bm25, dense = self._run('sparse', bm25_n=1)
        dense.assert_called_once()
        tel = result['telemetry']
        self.assertTrue(tel['strategy_fallback'])
        self.assertEqual(tel['retrieval_strategy'], 'hybrid')
        self.assertEqual(tel['lanes_run'], ['bm25', 'dense'])

    def test_dense_with_too_few_candidates_falls_back(self):
        result, bm25, dense = self._run('dense', dense_n=0)
        bm25.assert_called_once()
        self.assertTrue(result['telemetry']['strategy_fallback'])


if __name__ == '__main__':
    unittest.main()
