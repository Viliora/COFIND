#!/usr/bin/env python
"""Bandingkan COFIND_BM25_REVIEW_AGGREGATE max vs sum_top pada judgments yang ada."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_JUDGMENTS = ROOT / 'data' / 'eval' / 'relevance_judgments.json'


def main() -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    _eval = ROOT / 'scripts' / 'eval'
    if str(_eval) not in sys.path:
        sys.path.insert(0, str(_eval))

    from dotenv import load_dotenv

    load_dotenv(ROOT / '.env')
    os.environ['COFIND_BM25_UNIT'] = 'review'
    os.environ.setdefault('COFIND_DENSE_USE_ANN', 'false')

    from activity_gate_ablation import (
        VARIANTS,
        _load_judgments,
        _precompute_query_caches,
        _run_variant,
    )
    from eval_queries_io import load_eval_queries

    from features.facilities import load_facilities_index
    from recommendation.profiles import (
        _build_profiles_for_recommendation,
        _load_all_place_ids,
    )

    rel = _load_judgments(DEFAULT_JUDGMENTS)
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
    # Evaluasi harus independen dari .env produksi (TOP_K=3 memotong ranking
    # sehingga recall@7 == recall@30).
    os.environ['COFIND_RRF_POOL_SIZE'] = '50'
    os.environ['COFIND_RETRIEVAL_TOP_K'] = '30'
    top_k = 30

    from retrieval import hybrid as _hr

    # Sweep N untuk sum_top; "all" = jumlah semua ulasan toko (patch di sini
    # agar batas max_value=10 pada env produksi tidak berubah).
    configs = [('max', 1)] + [(f'sum_top_n{n}', n) for n in (2, 3, 5, 10)] + [('sum_all', 100000)]
    rows = {}
    for label, n in configs:
        agg = 'max' if label == 'max' else 'sum_top'
        os.environ['COFIND_BM25_REVIEW_AGGREGATE'] = agg
        _hr.bm25_review_top_n = lambda n=n: n
        caches, _ = _precompute_query_caches(profiles, query_items)
        block = _run_variant(
            VARIANTS['C_rrf_list_only'],
            profiles=profiles,
            query_caches=caches,
            rel_by_query=rel,
            k_values=k_vals,
            top_k_retrieval=top_k,
        )
        rows[label] = block['summary']
        print(f'=== {label} ===')
        print(json.dumps(block['summary'], ensure_ascii=False, indent=2))

    out = ROOT / 'data' / 'eval' / 'bm25_aggregate_ablation.json'
    out.write_text(
        json.dumps({'variants': rows}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    print(f'Saved: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
