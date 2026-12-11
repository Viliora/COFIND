#!/usr/bin/env python
"""
Eksperimen granularitas embedding: ulasan vs kalimat vs klausa.

Pertanyaan: satuan teks apa yang paling baik di-embed agar lajur dense menemukan toko yang
relevan? Rujukan pendekatan kalimat: Cheng dkk. (2023), ERRA, yang memecah ulasan panjang
per kalimat sebelum di-encode (Sentence-BERT) supaya informasinya lebih halus.

Tiga varian, semua diproses sama kecuali satuan yang di-embed:

  review    satu vektor per ulasan utuh
  sentence  satu vektor per kalimat (retrieval.dense.split_sentences; dipakai sistem)
  clause    satu vektor per klausa: kalimat dipecah lagi pada "tapi/namun/..." dan koma
            (retrieval.dense.split_clauses)

Ulasan yang tidak menghasilkan kalimat/klausa (mis. satu kata) memakai teks kanoniknya pada
varian mana pun, supaya ketiga varian mencakup ulasan yang sama.

Langkah per kueri:
  1. kemiripan kosinus kueri dengan setiap satuan;
  2. skor ulasan = satuan terbaiknya (untuk varian review: vektor ulasan itu sendiri);
  3. skor toko = agregasi skor ulasan (topk_decay@5 seperti sistem, dan max sebagai cek);
  4. toko diurutkan, lalu dinilai dengan label relevansi manual (nDCG, Recall, MRR).

Hanya lajur dense yang diukur, tanpa BM25/RRF, supaya beda hasil berasal dari granularitas
saja. Semua satuan dinormalisasi sama (clean_clause_for_embedding) dan batas karakter
dinaikkan agar ulasan panjang tidak terpotong pada varian review. Vektor di-cache
(core.vector_cache), jadi menjalankan ulang tidak memanggil API embedding lagi.

  python scripts/eval/embedding_granularity_experiment.py
  python scripts/eval/embedding_granularity_experiment.py --judgments data/eval/relevance_judgments.json

Output: data/eval/embedding_granularity_experiment.json
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path
from statistics import mean
from typing import Callable, Dict, List, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = ROOT / 'scripts' / 'eval'
DEFAULT_JUDGMENTS = ROOT / 'data' / 'eval' / 'relevance_judgments_manual.json'
OUT = ROOT / 'data' / 'eval' / 'embedding_granularity_experiment.json'

GRANULARITIES = ('review', 'sentence', 'clause')
AGGREGATES = (('topk_decay@5', 'topk_decay', 5), ('max', 'max', 1))
PRIMARY_AGGREGATE = 'topk_decay@5'
PRIMARY_METRIC = 'ndcg@7'
K_VALUES = (3, 7)
PERMUTATIONS = 10_000
SEED = 13


def _setup_path() -> None:
    for path in (ROOT, EVAL_DIR):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))


def _dense_query_text(item: dict) -> str:
    """Teks kueri dense, sama dengan yang dipakai sistem (activity_gate_ablation)."""
    from query.pills import PILL_LABELS, PILL_MAPPING
    from recommendation.pipeline import _split_preference_pills
    from retrieval.hybrid import build_dense_query_text

    inp = item.get('input') or {}
    if item.get('route') == 'pill':
        pills = list(inp.get('pills') or [])
        activity, _ = _split_preference_pills(pills)
        return build_dense_query_text(
            activity or pills, pill_labels=PILL_LABELS, pill_mapping=PILL_MAPPING
        )
    return str(inp.get('dense_query_mock') or inp.get('query_text') or '')


def _unit_splitters() -> Dict[str, Callable[[str], List[str]]]:
    from retrieval.dense import clean_clause_for_embedding, split_clauses, split_sentences

    def whole(text: str) -> List[str]:
        canon = clean_clause_for_embedding(text)
        return [canon] if len(canon) >= 6 else []

    def with_fallback(split: Callable[[str], List[str]]) -> Callable[[str], List[str]]:
        # Pemecah dipanggil langsung (bukan review_embedding_chunks) agar varian tidak ikut
        # berubah bila satuan vektor sistem diganti.
        return lambda text: split(text) or whole(text)

    return {
        'review': whole,
        'sentence': with_fallback(split_sentences),
        'clause': with_fallback(split_clauses),
    }


def _build_units(profiles: Sequence[dict]) -> Dict[str, dict]:
    """granularity -> {'reviews': [(place_id, [unit, ...])], 'stats': {...}}."""
    from retrieval.dense import clean_clause_for_embedding
    from retrieval.hybrid import review_text

    splitters = _unit_splitters()
    out: Dict[str, dict] = {}
    for name in GRANULARITIES:
        split = splitters[name]
        reviews: List[Tuple[str, List[str]]] = []
        for profile in profiles:
            pid = str(profile.get('place_id') or '')
            for row in profile.get('reviews') or []:
                text = review_text(row)
                if not text:
                    continue
                # Normalisasi sama untuk semua satuan dan simetris dengan kueri.
                units = [clean_clause_for_embedding(u) for u in split(text)]
                units = [u for u in units if u]
                if units:
                    reviews.append((pid, units))
        all_units = [u for _, units in reviews for u in units]
        out[name] = {
            'reviews': reviews,
            'stats': {
                'reviews_embedded': len(reviews),
                'vectors': len(all_units),
                'unique_vectors': len({u.lower() for u in all_units}),
                'units_per_review': round(len(all_units) / max(1, len(reviews)), 2),
                'mean_chars_per_unit': round(mean(len(u) for u in all_units), 1)
                if all_units
                else 0.0,
            },
        }
    return out


def _embed_units(units_by_gran: Dict[str, dict]) -> Dict[str, object]:
    from retrieval.dense import embed_texts

    texts = sorted(
        {u for block in units_by_gran.values() for _, units in block['reviews'] for u in units}
    )
    print(f'Embedding {len(texts)} satuan unik (yang sudah di-cache tidak dipanggil ulang)...')
    vectors = embed_texts(texts, role='passage')
    missing = [t for t in texts if _vector_for(vectors, t) is None]
    if missing:
        raise RuntimeError(
            f'{len(missing)} satuan tidak mendapat vektor (model embedding tidak tersedia?)'
        )
    return vectors


def _vector_for(vectors: Dict[str, object], text: str):
    from retrieval.dense import _clean_clause, review_embed_max_chars

    return vectors.get(_clean_clause(text, limit=review_embed_max_chars()))


def _shop_scores(
    reviews: Sequence[Tuple[str, List[str]]],
    vectors: Dict[str, object],
    query_vec,
    *,
    mode: str,
    k: int,
) -> Dict[str, float]:
    import numpy as np

    from retrieval.hybrid import aggregate_shop_similarities

    sims_by_shop: Dict[str, List[float]] = {}
    for pid, units in reviews:
        best = max(float(np.dot(_vector_for(vectors, u), query_vec)) for u in units)
        sims_by_shop.setdefault(pid, []).append(best)
    return aggregate_shop_similarities(sims_by_shop, mode=mode, k=k)


def _paired_permutation_p(a: Sequence[float], b: Sequence[float]) -> float:
    """Uji permutasi berpasangan dua sisi (tukar tanda selisih per kueri)."""
    diffs = [x - y for x, y in zip(a, b)]
    observed = abs(sum(diffs))
    if observed == 0:
        return 1.0
    rng = random.Random(SEED)
    hits = 0
    for _ in range(PERMUTATIONS):
        total = sum(d if rng.random() < 0.5 else -d for d in diffs)
        if abs(total) >= observed - 1e-12:
            hits += 1
    return (hits + 1) / (PERMUTATIONS + 1)


def main() -> int:
    parser = argparse.ArgumentParser(description='Eksperimen granularitas embedding.')
    parser.add_argument('--judgments', type=Path, default=DEFAULT_JUDGMENTS)
    parser.add_argument('--out', type=Path, default=OUT, help='Berkas hasil (menimpa bila ada)')
    args = parser.parse_args()

    _setup_path()
    from dotenv import load_dotenv

    load_dotenv(ROOT / '.env')
    # Ulasan utuh tidak boleh terpotong 350 karakter (default batas klausa); kalimat dan
    # klausa jauh di bawah batas ini sehingga tidak terpengaruh.
    os.environ['COFIND_REVIEW_EMBED_MAX_CHARS'] = '4000'

    from eval_queries_io import load_eval_queries
    from relevance_metrics import _load_judgments, mrr_at_k, ndcg_at_k, recall_at_k

    from features.facilities import load_facilities_index
    from recommendation.profiles import _build_profiles_for_recommendation, _load_all_place_ids
    from retrieval.dense import embed_query_vector, embedding_provider, model_name

    rel = _load_judgments(args.judgments)
    queries = [q for q in load_eval_queries() if str(q.get('id')) in rel]
    if not queries:
        print('Tidak ada kueri yang berlabel.', file=sys.stderr)
        return 1

    profiles, _ = _build_profiles_for_recommendation(
        _load_all_place_ids(), facilities_index=load_facilities_index()
    )
    units = _build_units(profiles)
    vectors = _embed_units(units)

    query_vecs = {}
    for item in queries:
        vec, _ = embed_query_vector(_dense_query_text(item))
        if vec is None:
            raise RuntimeError(f'Vektor kueri gagal: {item.get("id")}')
        query_vecs[str(item['id'])] = vec

    per_query: Dict[str, Dict[str, Dict[str, dict]]] = {}
    summary: Dict[str, Dict[str, dict]] = {}
    for agg_label, mode, k in AGGREGATES:
        summary[agg_label] = {}
        for gran in GRANULARITIES:
            rows = {}
            for qid, qvec in query_vecs.items():
                scores = _shop_scores(units[gran]['reviews'], vectors, qvec, mode=mode, k=k)
                ranked = sorted(scores, key=lambda pid: (-scores[pid], pid))
                rmap = rel[qid]
                row = {f'ndcg@{n}': ndcg_at_k(ranked, rmap, n) for n in K_VALUES}
                row['recall@7'] = recall_at_k(ranked, rmap, 7)
                row['mrr@7'] = mrr_at_k(ranked, rmap, 7)
                row['judged@7'] = sum(1 for pid in ranked[:7] if pid in rmap) / 7
                row['top7'] = ranked[:7]
                rows[qid] = row
            per_query.setdefault(agg_label, {})[gran] = rows
            metrics = [m for m in next(iter(rows.values())) if m != 'top7']
            summary[agg_label][gran] = {
                f'macro_{m}': round(mean(r[m] for r in rows.values()), 4) for m in metrics
            }

    primary = per_query[PRIMARY_AGGREGATE]
    qids = list(query_vecs)
    comparisons = {}
    for i, a in enumerate(GRANULARITIES):
        for b in GRANULARITIES[i + 1 :]:
            va = [primary[a][q][PRIMARY_METRIC] for q in qids]
            vb = [primary[b][q][PRIMARY_METRIC] for q in qids]
            comparisons[f'{a}_vs_{b}'] = {
                'mean_diff': round(mean(x - y for x, y in zip(va, vb)), 4),
                f'{a}_wins': sum(1 for x, y in zip(va, vb) if x > y + 1e-9),
                f'{b}_wins': sum(1 for x, y in zip(va, vb) if y > x + 1e-9),
                'ties': sum(1 for x, y in zip(va, vb) if abs(x - y) <= 1e-9),
                'p_value_permutation': round(_paired_permutation_p(va, vb), 4),
            }

    best = max(
        GRANULARITIES,
        key=lambda g: summary[PRIMARY_AGGREGATE][g][f'macro_{PRIMARY_METRIC}'],
    )
    payload = {
        'question': 'Satuan embedding terbaik untuk lajur dense: ulasan, kalimat, atau klausa',
        'reference': 'Cheng dkk. 2023, ERRA (arXiv:2306.12657): retrieval per kalimat',
        'embedding': {'provider': embedding_provider(), 'model': model_name()},
        'judgments': str(args.judgments.resolve().relative_to(ROOT)),
        'n_queries': len(qids),
        'n_shops': len(profiles),
        'setup': {
            'lane': 'dense saja (tanpa BM25/RRF)',
            'review_score': 'kemiripan satuan terbaik dalam ulasan',
            'primary_aggregate': PRIMARY_AGGREGATE,
            'primary_metric': PRIMARY_METRIC,
            'significance': f'uji permutasi berpasangan, {PERMUTATIONS} permutasi, seed {SEED}',
        },
        'units': {g: units[g]['stats'] for g in GRANULARITIES},
        'summary': summary,
        'paired_comparisons': comparisons,
        'best_by_primary_metric': best,
        'per_query': per_query,
    }
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    print('\nSatuan per granularitas:')
    for g in GRANULARITIES:
        print(f'  {g:<9} {units[g]["stats"]}')
    for agg_label, _, _ in AGGREGATES:
        print(f'\nAgregasi {agg_label}:')
        cols = [f'macro_ndcg@{n}' for n in K_VALUES] + [
            'macro_recall@7',
            'macro_mrr@7',
            'macro_judged@7',
        ]
        print('  ' + f'{"":<9}' + ''.join(f'{c.replace("macro_", ""):>11}' for c in cols))
        for g in GRANULARITIES:
            print('  ' + f'{g:<9}' + ''.join(f'{summary[agg_label][g][c]:>11.4f}' for c in cols))
    print(f'\nPerbandingan berpasangan ({PRIMARY_METRIC}, {PRIMARY_AGGREGATE}):')
    for name, block in comparisons.items():
        print(f'  {name}: {block}')
    print(f'\nTerbaik ({PRIMARY_METRIC}, {PRIMARY_AGGREGATE}): {best}')
    print(f'Saved: {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
