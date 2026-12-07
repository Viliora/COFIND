"""
4.6 Retrieval hibrida (BM25 + dense/ANN -> RRF).

Contoh:
  python scripts/demo_bab4/s4_6_hybrid_retrieval.py --pills kerja,wifi_kencang --table
  python scripts/demo_bab4/s4_6_hybrid_retrieval.py --query "wifi kencang wfc" --top-k 5
"""

from __future__ import annotations

import argparse
import sys

from _common import (
    EarlyExit,
    add_route_args,
    banner,
    build_query_bundle,
    clip,
    kv,
    line,
    load_profiles,
    parse_pills,
    run_retrieval_for_bundle,
    section,
)


def main() -> int:
    from retrieval.hybrid import retrieval_quality_blend_weight

    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.6.')
    add_route_args(parser)
    parser.add_argument('--top-k', type=int, default=None)
    parser.add_argument('--table', action='store_true', help='Tabel ringkas bm25/dense/rrf')
    args = parser.parse_args()

    banner('4.6 Hybrid Retrieval (Fase 2)')
    try:
        bundle = build_query_bundle(parse_pills(args.pills), args.query or '')
    except EarlyExit as stop:
        print(f'Kueri dihentikan: {stop}')
        return 0

    profiles, no_rev = load_profiles()
    result = run_retrieval_for_bundle(profiles, bundle, top_k=args.top_k)
    tele = result.get('telemetry') or {}

    section('A. Konteks')
    kv('profil toko (>=1 ulasan)', len(profiles))
    kv('tanpa ulasan', len(no_rev))
    kv('COFIND_RETRIEVAL_QUALITY_WEIGHT', retrieval_quality_blend_weight())
    kv('mode', tele.get('mode'))
    kv('bm25_shops', tele.get('bm25_shops'))
    kv('bm25_matched', tele.get('bm25_matched'))
    kv('dense_matched', tele.get('dense_matched'))
    dense = tele.get('dense') or {}
    kv('dense pool', dense.get('pool'))
    kv('ANN rows', dense.get('ann_reviews') or dense.get('reviews_embedded'))

    candidates = result.get('candidates') or []
    section('B. Kandidat terurut (skor = RRF norm [+ quality jika env > 0])')
    if args.table:
        print(f'\n  {"#":>3}  {"bm25":>7}  {"dense":>7}  {"rrf":>8}  {"score":>7}  name')
        print('  ' + '-' * 68)
        for i, item in enumerate(candidates, 1):
            d = item.get('score_detail') or {}
            print(
                f'  {i:>3}  {float(d.get("bm25_raw") or 0):7.4f}  '
                f'{float(d.get("dense_raw") or 0):7.4f}  '
                f'{float(d.get("rrf_score") or 0):8.6f}  '
                f'{float(item.get("score") or 0):7.4f}  {clip(item.get("name"), 36)}'
            )
    else:
        for i, item in enumerate(candidates, 1):
            d = item.get('score_detail') or {}
            print(
                f'  [{i}] {item.get("name")}  score={item.get("score")}  rrf={d.get("rrf_score")}'
            )

    print()
    print(line('='))
    return 0


if __name__ == '__main__':
    sys.exit(main())
