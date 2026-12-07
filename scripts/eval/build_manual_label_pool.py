#!/usr/bin/env python
"""
Bangun antrean pelabelan manual (query, toko) dengan pooling ala TREC: gabungan top-k dari
semua varian yang akan dibandingkan, sehingga setiap varian dinilai pada toko yang sudah berlabel.

Antrean bersifat BUTA: tidak menyebut varian mana yang mengambil toko. Sumber pool disimpan
terpisah (manual_label_pool_sources.json) dan tidak ditampilkan saat pelabelan.

Usage:
  python scripts/eval/build_manual_label_pool.py
  python scripts/eval/build_manual_label_pool.py --k 7 --seed 20261203

Keluaran:
  data/eval/manual_label_queue.json          antrean (dibaca saat pelabelan di chat)
  data/eval/manual_label_pool_sources.json   varian asal tiap pasangan (untuk analisis)
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts' / 'eval'))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / '.env')

import variant_eval as ve  # noqa: E402

OUT_QUEUE = ROOT / 'data' / 'eval' / 'manual_label_queue.json'
OUT_SOURCES = ROOT / 'data' / 'eval' / 'manual_label_pool_sources.json'
QUOTE_CHARS = 240

# Varian yang dibandingkan di Tahap 4. Baseline = konfigurasi .env saat ini (RRF k 60, per ulasan).
VARIANTS = {
    'baseline': {},
    'chunks': {'COFIND_DENSE_CHUNKS': 'true'},
    **{f'rrf_k_{k}': {'COFIND_RRF_K': str(k)} for k in (5, 10, 20, 40, 100)},
}


def _query_view(item, pill_labels, pill_mapping):
    """Teks yang ditampilkan ke penilai + token/teks untuk memilih kutipan."""
    from retrieval.hybrid import build_dense_query_text, build_sparse_query_tokens

    inp = item.get('input') or {}
    if item.get('route') == 'pill':
        pills = list(inp.get('pills') or [])
        labels = [pill_labels.get(p, p) for p in pills]
        hints = [str((pill_mapping.get(p) or {}).get('definition') or '').strip() for p in pills]
        display = 'Pill: ' + ' + '.join(labels)
        need = ' | '.join(h for h in hints if h)[:300]
        tokens = build_sparse_query_tokens(
            pills, pill_labels=pill_labels, pill_mapping=pill_mapping
        )
        dense = build_dense_query_text(pills, pill_labels=pill_labels, pill_mapping=pill_mapping)
        return display, need, tokens, dense
    text = str(inp.get('query_text') or '').strip()
    tokens = [str(t) for t in (inp.get('keywords_mock') or []) if str(t).strip()]
    dense = str(inp.get('dense_query_mock') or text)
    return f'Teks: "{text}"', dense, tokens, dense


def _keyword_hits(reviews, tokens) -> int:
    from preprocessing.review_text import tokenize_review_for_match

    wanted = {t.lower() for tok in tokens for t in str(tok).split() if len(t) > 2}
    if not wanted:
        return 0
    return sum(1 for r in reviews if wanted & set(tokenize_review_for_match(r)))


def _quotes(reviews, tokens, dense_text):
    from recommendation.quote_snippet import snippet_for_modal_quote
    from retrieval.hybrid import rank_reviews_for_query, review_text

    ranked = rank_reviews_for_query(reviews, query_text=dense_text, query_tokens=tokens, limit=3)
    out = []
    for row in ranked:
        full = review_text(row)
        snip = snippet_for_modal_quote(full, preference_keywords=tokens, full_text=full) or full
        snip = ' '.join(snip.split())
        if len(snip) > QUOTE_CHARS:
            snip = snip[: QUOTE_CHARS - 1].rstrip() + '…'
        rating = row.get('rating') if isinstance(row, dict) else None
        out.append({'text': snip, 'rating': rating})
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--k', type=int, default=7, help='kedalaman pool per varian')
    parser.add_argument('--seed', type=int, default=20261203)
    args = parser.parse_args()

    from eval_queries_io import load_eval_queries

    from features.facilities import load_facilities_index
    from query.pills import PILL_LABELS, PILL_MAPPING
    from recommendation.profiles import (
        _build_profiles_for_recommendation,
        _load_all_place_ids,
    )

    queries = load_eval_queries()
    sources: dict = {}
    for name, overrides in VARIANTS.items():
        rankings = ve.run_rankings(overrides)
        for qid, ranked in rankings.items():
            for pid in ranked[: args.k]:
                sources.setdefault(qid, {}).setdefault(pid, []).append(name)
        print(f'  varian {name}: selesai', flush=True)

    profiles, _ = _build_profiles_for_recommendation(
        _load_all_place_ids(),
        facilities_index=load_facilities_index(),
    )
    by_pid = {str(p['place_id']): p for p in profiles}

    rng = random.Random(args.seed)
    order = [q for q in queries if q.get('id') in sources]
    rng.shuffle(order)
    items = []
    for item in order:
        qid = item['id']
        display, need, tokens, dense = _query_view(item, PILL_LABELS, PILL_MAPPING)
        pids = sorted(sources[qid])
        rng.shuffle(pids)
        for pid in pids:
            prof = by_pid.get(pid) or {}
            reviews = prof.get('reviews') or []
            items.append(
                {
                    'n': len(items) + 1,
                    'query_id': qid,
                    'route': item.get('route'),
                    'query_display': display,
                    'need_hint': need,
                    'place_id': pid,
                    'shop_name': prof.get('name') or pid,
                    'n_reviews': len(reviews),
                    'keyword_hits': _keyword_hits(reviews, tokens),
                    'quotes': _quotes(reviews, tokens, dense),
                }
            )
        print(f'  {qid}: {len(pids)} toko', flush=True)

    meta = {
        'built_at': datetime.now(timezone.utc).isoformat(),
        'pool_depth': args.k,
        'variants': list(VARIANTS),
        'seed': args.seed,
        'pairs': len(items),
        'queries': len(order),
    }
    OUT_QUEUE.write_text(
        json.dumps({'meta': meta, 'items': items}, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    OUT_SOURCES.write_text(
        json.dumps({'meta': meta, 'sources': sources}, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    print(f'Antrean: {len(items)} pasangan dari {len(order)} query -> {OUT_QUEUE}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
