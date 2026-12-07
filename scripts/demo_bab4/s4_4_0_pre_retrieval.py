"""
4.4 Pre-Retrieval: ringkasan keluaran pemahaman kueri sebelum Fase 2.

Contoh:
  python scripts/demo_bab4/s4_4_0_pre_retrieval.py --pills kerja,wifi_kencang
  python scripts/demo_bab4/s4_4_0_pre_retrieval.py --query "wifi kencang wfc"
"""

from __future__ import annotations

import argparse
import sys

from _common import (
    EarlyExit,
    add_route_args,
    banner,
    build_query_bundle,
    kv,
    line,
    parse_pills,
    section,
)


def main() -> int:
    from hybrid_retrieval import (
        reciprocal_rank_fusion,
        retrieval_top_k,
        rrf_k_constant,
        rrf_pool_size,
    )

    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.4 Pre-Retrieval.')
    add_route_args(parser)
    args = parser.parse_args()

    banner('4.4 Pre-Retrieval (kueri sparse + dense)')
    try:
        bundle = build_query_bundle(parse_pills(args.pills), args.query or '')
    except EarlyExit as stop:
        section('Kueri tidak lanjut ke retrieval')
        kv('alasan', str(stop))
        if stop.handling:
            kv('query_class', stop.handling.get('query_class'))
        return 0

    section('A. Keluaran ke Fase 2')
    kv('rute', bundle.route)
    kv('token BM25', list(bundle.bm25_tokens))
    kv('token expansion BM25', list(bundle.expansion_tokens) or '(kosong / env off)')
    kv('teks dense', bundle.dense_text)
    if bundle.activity_pills:
        kv('pill aktivitas', list(bundle.activity_pills))
        kv('pill atribut', list(bundle.attribute_pills))

    section('B. Parameter fusi yang akan dipakai (RRF)')
    kv('COFIND_RRF_K', rrf_k_constant())
    kv('COFIND_RRF_POOL_SIZE', rrf_pool_size())
    kv('COFIND_RETRIEVAL_TOP_K', retrieval_top_k())
    demo = reciprocal_rank_fusion([['A', 'B'], ['B', 'A']])
    kv('contoh RRF(A,B)+RRF(B,A)', demo)

    print()
    print(line('='))
    print('Lanjut: s4_4_1_2 (BM25), s4_4_2 (embedding), s4_6 (hybrid)')
    print(line('='))
    return 0


if __name__ == '__main__':
    sys.exit(main())
