"""
4.4.1.2 Token sparse dan skor BM25Okapi (per ulasan, agregasi ke toko).

Query expansion (4.4.1.1) hanya dijelaskan di naskah; skor di sini memakai
implementasi produksi (termasuk expansion bila COFIND_QUERY_EXPANSION=true).

Contoh:
  python scripts/demo_bab4/s4_4_1_2_token_sparse_bm25.py --pills kerja,wifi_kencang
  python scripts/demo_bab4/s4_4_1_2_token_sparse_bm25.py --query "wifi kencang buat wfc" --top 8
"""

from __future__ import annotations

import argparse
import inspect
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
    section,
)


def show_tokens(bundle) -> None:
    from hybrid_retrieval import build_sparse_query_tokens, tokenize_for_match
    from pill_config import PILL_LABELS, PILL_MAPPING

    section('A. Pembentukan token sparse (build_sparse_query_tokens / sparse_tokens_from_keywords)')
    kv('rute', bundle.route)
    if bundle.route == 'pill':
        for pill in bundle.pills:
            one = build_sparse_query_tokens(
                [pill],
                pill_labels=PILL_LABELS,
                pill_mapping=PILL_MAPPING,
            )
            print(f'  * {pill}: {one}')
    else:
        for phrase in bundle.keywords:
            print(f'  * {phrase!r} -> {tokenize_for_match(phrase)}')
    kv('token gabungan (BM25)', list(bundle.bm25_tokens))


def show_bm25_config() -> None:
    from bm25_utils import BM25Okapi
    from hybrid_retrieval import (
        bm25_document_unit,
        bm25_review_aggregate,
        bm25_review_top_n,
        score_bm25_for_hybrid_retrieval,
    )
    from postgres_fts import postgres_fts_enabled

    section('B. Konfigurasi BM25 Fase 2')
    defaults = {
        name: param.default
        for name, param in inspect.signature(BM25Okapi.__init__).parameters.items()
        if name in ('k1', 'b', 'epsilon')
    }
    kv('implementasi', 'rank_bm25.BM25Okapi (in-memory, unit=review)')
    kv('k1, b, epsilon (default pustaka)', defaults)
    kv('COFIND_BM25_UNIT', bm25_document_unit())
    kv('COFIND_BM25_REVIEW_AGGREGATE', bm25_review_aggregate())
    kv('COFIND_BM25_REVIEW_TOP_N', bm25_review_top_n())
    kv('COFIND_BM25_BACKEND=postgres', postgres_fts_enabled())
    kv('catatan', 'Produksi default: per-ulasan + sum_top; postgres FTS hanya bila unit=shop')


def show_live_scores(profiles, bundle, top: int) -> None:
    from hybrid_retrieval import score_bm25_for_hybrid_retrieval

    section('C. Skor BM25 mentah per toko (score_bm25_for_hybrid_retrieval)')
    raw, meta = score_bm25_for_hybrid_retrieval(
        profiles,
        list(bundle.bm25_tokens),
        expansion_tokens=list(bundle.expansion_tokens),
    )
    kv('meta backend', meta.get('bm25_backend'))
    kv('dokumen ulasan di indeks', (meta.get('bm25_review') or {}).get('review_docs'))
    ranked = sorted(raw.items(), key=lambda kv: -kv[1])[:top]
    print(f'\n  {"#":>3}  {"skor":>10}  toko')
    print('  ' + '-' * 60)
    for i, (pid, score) in enumerate(ranked, 1):
        name = next((p.get('name') for p in profiles if p.get('place_id') == pid), pid)
        print(f'  {i:>3}  {score:10.4f}  {clip(name, 48)}')


def main() -> int:
    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.4.1.2.')
    add_route_args(parser)
    parser.add_argument('--top', type=int, default=8, help='Jumlah toko teratas ditampilkan')
    args = parser.parse_args()

    banner('4.4.1.2 Token Sparse & BM25Okapi')
    try:
        bundle = build_query_bundle(parse_pills(args.pills), args.query or '')
    except EarlyExit as stop:
        print(f'Kueri dihentikan: {stop}')
        return 0

    profiles, _ = load_profiles()
    show_tokens(bundle)
    show_bm25_config()
    show_live_scores(profiles, bundle, args.top)
    print()
    print(line('='))
    return 0


if __name__ == '__main__':
    sys.exit(main())
