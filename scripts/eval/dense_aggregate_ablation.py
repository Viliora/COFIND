#!/usr/bin/env python
"""
Bandingkan agregasi skor dense per toko (COFIND_DENSE_AGGREGATE) pada judgments yang ada.

  max          : kemiripan ulasan tertinggi (satu ulasan kebetulan bisa mengangkat toko)
  topk_mean@k  : rata-rata m ulasan teratas, m = min(jumlah ulasan, k) (default sistem)
  topk_decay@k : rata-rata berbobot 1/i atas k ulasan teratas per toko (ANN per toko)

Pipeline yang diukur: BM25 + dense -> RRF (pembantu dari activity_gate_ablation.py).
Output: data/eval/dense_aggregate_ablation.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_JUDGMENTS = ROOT / 'data' / 'eval' / 'relevance_judgments.json'
OUT = ROOT / 'data' / 'eval' / 'dense_aggregate_ablation.json'

VARIANTS = (
    ('max', 'max', 3),
    ('topk_mean@3', 'topk_mean', 3),
    ('topk_mean@5', 'topk_mean', 5),
    ('topk_decay@2', 'topk_decay', 2),
    ('topk_decay@3', 'topk_decay', 3),
    ('topk_decay@5', 'topk_decay', 5),
)


def main() -> int:
    parser = argparse.ArgumentParser(description='Ablation agregasi skor dense (max vs top-k).')
    parser.add_argument('--judgments', type=Path, default=DEFAULT_JUDGMENTS)
    parser.add_argument('--out', type=Path, default=OUT, help='Berkas hasil (menimpa bila ada)')
    args = parser.parse_args()

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    _eval = ROOT / 'scripts' / 'eval'
    if str(_eval) not in sys.path:
        sys.path.insert(0, str(_eval))

    from dotenv import load_dotenv

    load_dotenv(ROOT / '.env')
    os.environ['COFIND_BM25_UNIT'] = 'review'

    from activity_gate_ablation import VARIANTS as GATE_VARIANTS
    from activity_gate_ablation import _load_judgments, _precompute_query_caches, _run_variant
    from eval_queries_io import load_eval_queries

    from features.facilities import load_facilities_index
    from recommendation.profiles import (
        _build_profiles_for_recommendation,
        _load_all_place_ids,
    )
    from retrieval.hybrid import dense_use_ann_enabled

    rel = _load_judgments(args.judgments)
    if not rel:
        print('Judgments kosong', file=sys.stderr)
        return 1

    place_ids = _load_all_place_ids()
    profiles, _ = _build_profiles_for_recommendation(
        place_ids,
        facilities_index=load_facilities_index(),
    )
    query_items = load_eval_queries()
    k_vals = [7, 30]
    top_k = int(os.getenv('COFIND_RETRIEVAL_TOP_K') or '30')

    rows = {}
    for label, mode, k in VARIANTS:
        os.environ['COFIND_DENSE_AGGREGATE'] = mode
        os.environ['COFIND_DENSE_TOP_K'] = str(k)
        caches, _ = _precompute_query_caches(profiles, query_items)
        block = _run_variant(
            GATE_VARIANTS['C_rrf_list_only'],
            profiles=profiles,
            query_caches=caches,
            rel_by_query=rel,
            k_values=k_vals,
            top_k_retrieval=top_k,
        )
        rows[label] = block['summary']
        print(f'=== {label} ===')
        print(json.dumps(block['summary'], ensure_ascii=False, indent=2))

    best = max(rows, key=lambda name: rows[name].get('macro_ndcg@7') or 0.0)
    payload = {
        'dense_backend': 'ann_pgvector' if dense_use_ann_enabled() else 'encode_fallback',
        'judgments': str(args.judgments.resolve().relative_to(ROOT)),
        'variants': rows,
        'best_by_macro_ndcg@7': best,
    }
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Terbaik (macro nDCG@7): {best}')
    print(f'Saved: {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
