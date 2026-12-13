#!/usr/bin/env python
"""
Ablasi lajur sparse Fase 2 dengan label relevansi manual pada katalog aktif.

Latar belakang: lajur sparse produksi memakai Postgres FTS (ts_rank_cd) atas satu dokumen per
toko yang tokennya dideduplikasi, jadi setiap kata hanya punya satu posisi. Kueri satu kata
memberi skor sama (0,1) ke semua toko yang cocok, dan urutan toko yang seri ditentukan urutan
muat profil (urutan baris SELECT, bukan bukti).

Varian (lajur lain identik; skor lajur di-cache per kueri):
  fts_shop+order            produksi lama: FTS, seri dipecah urutan masukan
  fts_shop+average          FTS, skor seri mendapat peringkat rata-rata (COFIND_RRF_TIES)
  fts_positions+average     FTS dengan tsquery sama, tetapi dokumen toko TIDAK dideduplikasi
                            (frekuensi dan kedekatan kata terjaga); dihitung baca-saja dari
                            ulasan, tanpa menulis review_tsv
  bm25_review+order         BM25Okapi per ulasan (OR), jumlah 3 ulasan teratas per toko
  bm25_review+average       idem, dengan peringkat rata-rata untuk skor seri

Pembanding: lajur tunggal (sparse saja, dense saja) dan urutan acak. Untuk daftar yang punya
skor seri, metrik dihitung sebagai nilai harapan atas pemecahan seri acak
(McSherry & Najork 2008).

Label manual dibuat dengan pooling saat katalog masih 20 toko, jadi pada katalog aktif banyak
pasangan (kueri, toko) belum berlabel. Karena itu ada dua versi metrik:
  standar    toko tanpa label dianggap tidak relevan (grade 0)
  condensed  toko tanpa label dibuang dari daftar sebelum dihitung (Sakai 2007)
ditambah judged@k (porsi top-k yang berlabel) dan daftar pasangan tanpa label yang masuk top-5
salah satu varian (bahan pelabelan berikutnya).

Urutan profil (urutan SELECT tanpa ORDER BY) tidak dijamin stabil, jadi tiap varian juga
dijalankan pada urutan profil acak. Uji berpasangan memakai nilai harapan per kueri atas
pengacakan itu (untuk varian average nilainya sama dengan satu kali jalan). Statistik: bootstrap
CI95 persentil dan uji permutasi berpasangan dua sisi. Latensi lajur sparse diukur tanpa cache.

  python scripts/eval/sparse_lane_ablation.py
  python scripts/eval/sparse_lane_ablation.py --shuffles 50

Output: data/eval/sparse_lane_ablation.json
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence, Tuple
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = ROOT / 'scripts' / 'eval'
DEFAULT_JUDGMENTS = ROOT / 'data' / 'eval' / 'relevance_judgments_manual.json'
OUT = ROOT / 'data' / 'eval' / 'sparse_lane_ablation.json'

FTS_SHOP = {'COFIND_BM25_BACKEND': 'postgres', 'COFIND_BM25_UNIT': 'shop'}
BM25_REVIEW = {'COFIND_BM25_BACKEND': 'memory', 'COFIND_BM25_UNIT': 'review'}
VARIANTS = {
    'fts_shop+order': {**FTS_SHOP, 'COFIND_RRF_TIES': 'order'},
    'fts_shop+average': {**FTS_SHOP, 'COFIND_RRF_TIES': 'average'},
    'fts_positions+average': {
        **FTS_SHOP,
        'COFIND_RRF_TIES': 'average',
        'COFIND_EVAL_SPARSE': 'fts_positions',
    },
    'bm25_review+order': {**BM25_REVIEW, 'COFIND_RRF_TIES': 'order'},
    'bm25_review+average': {**BM25_REVIEW, 'COFIND_RRF_TIES': 'average'},
}
BASELINE = 'fts_shop+order'
K_VALUES = (3, 5, 7)
PRIMARY_METRIC = 'ndcg@3'
COMPARE_METRICS = ('ndcg@3', 'ndcg@5', 'ndcg@7', 'cond_ndcg@3', 'cond_ndcg@5', 'recall@5')
PER_QUERY_METRICS = COMPARE_METRICS + ('judged@3', 'judged@5', 'mrr@5')
WORKLIST_DEPTH = 5
PERMUTATIONS = 10_000
BOOTSTRAP = 10_000
TIE_SAMPLES = 1_000
LATENCY_REPEATS = 3
SEED = 13


def _setup_path() -> None:
    for path in (ROOT, EVAL_DIR):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))


def _display(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


# --------------------------------------------------------------------------
# Metrik dan statistik
# --------------------------------------------------------------------------


def _metrics(ranked: Sequence[str], rel: Dict[str, float]) -> Dict[str, float]:
    from relevance_metrics import mrr_at_k, ndcg_at_k, recall_at_k

    condensed = [pid for pid in ranked if pid in rel]
    out: Dict[str, float] = {}
    for k in K_VALUES:
        out[f'ndcg@{k}'] = ndcg_at_k(ranked, rel, k)
        out[f'recall@{k}'] = recall_at_k(ranked, rel, k)
        out[f'mrr@{k}'] = mrr_at_k(ranked, rel, k)
        out[f'judged@{k}'] = sum(1 for pid in ranked[:k] if pid in rel) / k
        out[f'cond_ndcg@{k}'] = ndcg_at_k(condensed, rel, k)
    return out


def _expected_metrics(
    scores: Dict[str, float],
    place_ids: Sequence[str],
    rel: Dict[str, float],
    rng: random.Random,
) -> Dict[str, float]:
    """Nilai harapan metrik bila skor seri dipecah acak; toko tanpa skor = seri di ekor."""
    keys = {pid: round(float(scores.get(pid) or 0.0), 9) for pid in place_ids}
    samples = 1 if len(set(keys.values())) == len(keys) else TIE_SAMPLES
    total: Dict[str, float] = {}
    for _ in range(samples):
        noise = {pid: rng.random() for pid in place_ids}
        ranked = sorted(place_ids, key=lambda pid: (-keys[pid], noise[pid]))
        for name, value in _metrics(ranked, rel).items():
            total[name] = total.get(name, 0.0) + value
    return {name: value / samples for name, value in total.items()}


def _macro(rows: Dict[str, Dict[str, float]]) -> Dict[str, float]:
    names = next(iter(rows.values())).keys()
    return {name: round(statistics.fmean(r[name] for r in rows.values()), 4) for name in names}


def _paired_permutation_p(diffs: Sequence[float]) -> float:
    """Uji permutasi berpasangan dua sisi (tukar tanda selisih per kueri)."""
    arr = np.asarray(diffs, dtype=float)
    observed = abs(arr.sum())
    if observed == 0:
        return 1.0
    signs = np.random.default_rng(SEED).choice((-1.0, 1.0), size=(PERMUTATIONS, arr.size))
    hits = int((np.abs((signs * arr).sum(axis=1)) >= observed - 1e-12).sum())
    return (hits + 1) / (PERMUTATIONS + 1)


def _bootstrap_ci(diffs: Sequence[float]) -> Tuple[float, float]:
    """CI95 persentil untuk rerata selisih (resample kueri dengan pengembalian)."""
    arr = np.asarray(diffs, dtype=float)
    idx = np.random.default_rng(SEED).integers(0, arr.size, size=(BOOTSTRAP, arr.size))
    means = arr[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def _compare(
    rows_a: Dict[str, Dict[str, float]],
    rows_b: Dict[str, Dict[str, float]],
    metric: str,
) -> dict:
    """Selisih a - b per kueri untuk satu metrik."""
    diffs = [rows_a[q][metric] - rows_b[q][metric] for q in sorted(rows_a)]
    low, high = _bootstrap_ci(diffs)
    return {
        'mean_diff': round(statistics.fmean(diffs), 4),
        'ci95': [round(low, 4), round(high, 4)],
        'p_value_permutation': round(_paired_permutation_p(diffs), 4),
        'wins': sum(1 for d in diffs if d > 1e-9),
        'losses': sum(1 for d in diffs if d < -1e-9),
        'ties': sum(1 for d in diffs if abs(d) <= 1e-9),
    }


# --------------------------------------------------------------------------
# Retrieval dengan cache lajur
# --------------------------------------------------------------------------


def _build_fts_docs(place_ids: Sequence[str]) -> Dict[str, str]:
    """
    Dokumen FTS per toko seperti refresh_shop_search_document, tetapi tanpa deduplikasi
    token (setiap kemunculan kata tetap punya posisi). Hanya membaca basis data.
    """
    from features.reviews import get_reviews_for_shop
    from preprocessing.normalize import normalize_text_with_slang
    from preprocessing.review_text import tokenize_review_for_match
    from retrieval.bm25 import coffee_shop_search_document_text
    from retrieval.hybrid import tokenize_for_match
    from retrieval.search_store import load_coffee_shop_profile

    docs: Dict[str, str] = {}
    for pid in place_ids:
        shop = load_coffee_shop_profile(pid) or {'place_id': pid}
        result = get_reviews_for_shop(pid, limit=None)
        reviews = (result.get('reviews') or []) if isinstance(result, dict) else []
        tokens = tokenize_for_match(
            normalize_text_with_slang(coffee_shop_search_document_text(shop, []))
        )
        for review in reviews:
            tokens.extend(tokenize_review_for_match(review))
        docs[pid] = ' '.join(tokens)
    return docs


def _fts_positions_scores(
    docs: Dict[str, str],
    query_tokens: Sequence[str],
    expansion_tokens: Sequence[str],
) -> Dict[str, float]:
    """ts_rank_cd + filter @@ yang sama dengan produksi, atas dokumen yang tidak dideduplikasi."""
    from core.db import get_connection
    from retrieval.fts import build_fts_tsquery

    tsquery = build_fts_tsquery(list(query_tokens), list(expansion_tokens))
    if not tsquery or not docs:
        return {}
    values = ','.join(['(%s, %s)'] * len(docs))
    sql = f"""
        WITH q AS (SELECT to_tsquery('simple', %s) AS q),
             d(pid, vec) AS (
                 SELECT v.pid, to_tsvector('simple', v.doc) FROM (VALUES {values}) AS v(pid, doc)
             )
        SELECT d.pid, ts_rank_cd(d.vec, q.q) FROM d, q WHERE d.vec @@ q.q
    """
    params: List[str] = [tsquery]
    for pid, doc in docs.items():
        params.extend((pid, doc))
    conn = get_connection()
    try:
        rows = conn.execute(sql, tuple(params)).fetchall()
    finally:
        conn.close()
    return {str(r[0]): float(r[1] or 0.0) for r in rows}


def _install_lane_cache(hr) -> dict:
    """
    Cache skor lajur sparse dan dense per kueri. Skor lajur tidak bergantung pada urutan
    profil, jadi aman dipakai ulang antarvarian dan antarpengacakan; yang berubah hanya
    peringkat dan fusinya. Skor mentah lajur dari panggilan terakhir dicatat untuk
    pembanding lajur tunggal.
    """
    state: dict = {'bm25': {}, 'dense': {}, 'last': {}, 'bm25_inputs': {}}
    orig_bm25 = hr.score_bm25_for_hybrid_retrieval
    orig_dense = hr.score_shops_dense
    orig_lanes = hr._run_lanes

    def bm25(profiles, query_tokens, *, expansion_tokens=None):
        inputs = (tuple(query_tokens or ()), tuple(expansion_tokens or ()))
        if os.getenv('COFIND_EVAL_SPARSE') == 'fts_positions':
            key = (('fts_positions', 'shop'), inputs)
            if key not in state['bm25']:
                raw = _fts_positions_scores(state['fts_docs'], *inputs)
                state['bm25'][key] = (raw, {'bm25_backend': 'fts_positions'})
            raw, meta = state['bm25'][key]
            return dict(raw), dict(meta)
        backend = (os.getenv('COFIND_BM25_BACKEND') or 'memory', hr.bm25_document_unit())
        key = (backend, inputs)
        if key not in state['bm25']:
            raw, meta = orig_bm25(profiles, query_tokens, expansion_tokens=expansion_tokens)
            state['bm25'][key] = (dict(raw), dict(meta))
            state['bm25_inputs'][inputs] = True
        raw, meta = state['bm25'][key]
        return dict(raw), dict(meta)

    def dense(
        profiles, query_text, *, query_tokens=None, primary_tokens=None, activity_matcher=None
    ):
        matcher = (
            json.dumps(activity_matcher, sort_keys=True, default=str) if activity_matcher else ''
        )
        key = (query_text, tuple(query_tokens or ()), tuple(primary_tokens or ()), matcher)
        if key not in state['dense']:
            raw, telemetry = orig_dense(
                profiles,
                query_text,
                query_tokens=query_tokens,
                primary_tokens=primary_tokens,
                activity_matcher=activity_matcher,
            )
            state['dense'][key] = (dict(raw), dict(telemetry))
        raw, telemetry = state['dense'][key]
        return dict(raw), dict(telemetry)

    def lanes(mode, run_bm25, run_dense, telemetry):
        bm25_raw, dense_raw, lanes_run = orig_lanes(mode, run_bm25, run_dense, telemetry)
        state['last'] = {'bm25': dict(bm25_raw), 'dense': dict(dense_raw)}
        return bm25_raw, dense_raw, lanes_run

    hr.score_bm25_for_hybrid_retrieval = bm25
    hr.score_shops_dense = dense
    hr._run_lanes = lanes
    state['orig_bm25'] = orig_bm25
    return state


def _rank_queries(items, profiles, quality, state) -> Tuple[Dict[str, List[str]], Dict[str, dict]]:
    from relevance_metrics import retrieve_eval_item

    rankings: Dict[str, List[str]] = {}
    lanes: Dict[str, dict] = {}
    for item in items:
        qid = str(item['id'])
        result = retrieve_eval_item(item, profiles, quality_by_place=quality, top_k=len(profiles))
        candidates = (result or {}).get('candidates') or []
        rankings[qid] = [str(c['place_id']) for c in candidates if c.get('place_id')]
        lanes[qid] = state['last']
    return rankings, lanes


def _sparse_latency_ms(state: dict, profiles: Sequence[dict]) -> Dict[str, dict]:
    """Waktu lajur sparse per kueri tanpa cache (median dari beberapa ulangan)."""
    out: Dict[str, dict] = {}
    for label, env in (('fts_shop', FTS_SHOP), ('bm25_review', BM25_REVIEW)):
        per_query = []
        with patch.dict(os.environ, env):
            for tokens, expansion in state['bm25_inputs']:
                runs = []
                for _ in range(LATENCY_REPEATS):
                    started = time.perf_counter()
                    state['orig_bm25'](profiles, list(tokens), expansion_tokens=list(expansion))
                    runs.append((time.perf_counter() - started) * 1000.0)
                per_query.append(statistics.median(runs))
        per_query.sort()
        out[label] = {
            'queries': len(per_query),
            'median_ms': round(statistics.median(per_query), 1),
            'p90_ms': round(per_query[int(0.9 * (len(per_query) - 1))], 1),
            'max_ms': round(per_query[-1], 1),
        }
    return out


def _print_row(name: str, macro: Dict[str, float]) -> None:
    cells = '  '.join(f'{m}={macro[m]:.4f}' for m in COMPARE_METRICS + ('judged@3',))
    print(f'{name:<27} {cells}')


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description='Ablasi lajur sparse + penanganan skor seri RRF.')
    parser.add_argument('--judgments', type=Path, default=DEFAULT_JUDGMENTS)
    parser.add_argument(
        '--shuffles', type=int, default=30, help='Pengacakan urutan profil per varian'
    )
    parser.add_argument('--out', type=Path, default=OUT, help='Berkas hasil (menimpa bila ada)')
    args = parser.parse_args()

    _setup_path()
    from dotenv import load_dotenv

    load_dotenv(ROOT / '.env')
    from eval_queries_io import load_eval_queries
    from relevance_metrics import _load_judgments

    import retrieval.hybrid as hr
    from features.facilities import load_facilities_index
    from recommendation.profiles import _build_profiles_for_recommendation, _load_all_place_ids

    rel = _load_judgments(args.judgments)
    items = [q for q in load_eval_queries() if str(q.get('id')) in rel]
    if not items:
        print('Tidak ada kueri yang berlabel.', file=sys.stderr)
        return 1
    profiles, _ = _build_profiles_for_recommendation(
        _load_all_place_ids(), facilities_index=load_facilities_index()
    )
    place_ids = [str(p['place_id']) for p in profiles if p.get('place_id')]
    names = {str(p['place_id']): p.get('name') or '' for p in profiles if p.get('place_id')}
    quality = {pid: 0.5 for pid in place_ids}
    qids = [str(q['id']) for q in items]
    state = _install_lane_cache(hr)
    state['fts_docs'] = _build_fts_docs(place_ids)

    # 1. Varian pada urutan profil apa adanya (urutan SELECT, sama seperti produksi).
    rows: Dict[str, Dict[str, Dict[str, float]]] = {}
    rankings_by_variant: Dict[str, Dict[str, List[str]]] = {}
    lanes_by_backend: Dict[str, Dict[str, dict]] = {}
    for name, env in VARIANTS.items():
        with patch.dict(os.environ, env):
            rankings, lanes = _rank_queries(items, profiles, quality, state)
        rankings_by_variant[name] = rankings
        rows[name] = {q: _metrics(rankings[q], rel[q]) for q in qids}
        lanes_by_backend.setdefault(name.split('+')[0], lanes)
        _print_row(name, _macro(rows[name]))

    # 2. Pembanding: lajur tunggal dan urutan acak (nilai harapan atas pemecahan seri).
    rng = random.Random(SEED)
    single_lane = {
        'sparse_only:fts_shop': {q: lanes_by_backend['fts_shop'][q]['bm25'] for q in qids},
        'sparse_only:fts_positions': {
            q: lanes_by_backend['fts_positions'][q]['bm25'] for q in qids
        },
        'sparse_only:bm25_review': {q: lanes_by_backend['bm25_review'][q]['bm25'] for q in qids},
        'dense_only': {q: lanes_by_backend['bm25_review'][q]['dense'] for q in qids},
        'random': {q: {} for q in qids},
    }
    for name, scores_by_query in single_lane.items():
        rows[name] = {
            q: _expected_metrics(scores_by_query[q], place_ids, rel[q], rng) for q in qids
        }
        _print_row(name, _macro(rows[name]))

    # 3. Urutan profil acak: apakah seri yang dipecah sembarang mengubah hasil? Nilai harapan
    #    per kueri atas pengacakan dipakai untuk uji berpasangan.
    shuffle_rng = random.Random(SEED)
    orders = []
    for _ in range(max(0, args.shuffles)):
        shuffled = list(profiles)
        shuffle_rng.shuffle(shuffled)
        orders.append(shuffled)
    expected_rows: Dict[str, Dict[str, Dict[str, float]]] = {}
    order_sensitivity = {}
    for name, env in VARIANTS.items():
        runs = []
        changed_top3 = 0
        with patch.dict(os.environ, env):
            for shuffled in orders:
                rankings, _ = _rank_queries(items, shuffled, quality, state)
                runs.append({q: _metrics(rankings[q], rel[q]) for q in qids})
                changed_top3 += sum(
                    1 for q in qids if rankings[q][:3] != rankings_by_variant[name][q][:3]
                )
        if not runs:
            expected_rows[name] = rows[name]
            continue
        expected_rows[name] = {
            q: {m: statistics.fmean(r[q][m] for r in runs) for m in runs[0][q]} for q in qids
        }
        macro_runs = [_macro(r) for r in runs]
        order_sensitivity[name] = {
            metric: {
                'min': round(min(r[metric] for r in macro_runs), 4),
                'mean': round(statistics.fmean(r[metric] for r in macro_runs), 4),
                'max': round(max(r[metric] for r in macro_runs), 4),
            }
            for metric in ('ndcg@3', 'ndcg@5', 'cond_ndcg@3', 'judged@3')
        }
        order_sensitivity[name]['top3_changed_share'] = round(
            changed_top3 / (len(orders) * len(qids)), 4
        )
        print(f'urutan acak {name:<24} {order_sensitivity[name]}')

    # 4. Uji berpasangan atas nilai harapan per kueri.
    def rows_for(name: str) -> Dict[str, Dict[str, float]]:
        return expected_rows.get(name) or rows[name]

    pairs = {f'{name}_vs_{BASELINE}': (name, BASELINE) for name in VARIANTS if name != BASELINE}
    pairs['fts_positions+average_vs_fts_shop+average'] = (
        'fts_positions+average',
        'fts_shop+average',
    )
    pairs['bm25_review+average_vs_fts_shop+average'] = ('bm25_review+average', 'fts_shop+average')
    pairs['fts_shop+average_vs_dense_only'] = ('fts_shop+average', 'dense_only')
    pairs['fts_positions+average_vs_dense_only'] = ('fts_positions+average', 'dense_only')
    comparisons = {
        label: {m: _compare(rows_for(a), rows_for(b), m) for m in COMPARE_METRICS}
        for label, (a, b) in pairs.items()
    }

    # 5. Pasangan tanpa label yang masuk top-5 salah satu varian (bahan pelabelan).
    worklist = sorted(
        {
            (q, pid)
            for rankings in rankings_by_variant.values()
            for q in qids
            for pid in rankings[q][:WORKLIST_DEPTH]
            if pid not in rel[q]
        }
    )

    # 6. Latensi lajur sparse tanpa cache.
    latency = _sparse_latency_ms(state, profiles)
    print('latensi lajur sparse:', latency)

    coverage = {
        'active_shops': len(place_ids),
        'queries': len(qids),
        'pairs_total': len(place_ids) * len(qids),
        'pairs_labeled': sum(len(rel[q]) for q in qids),
    }
    coverage['pairs_unlabeled'] = coverage['pairs_total'] - coverage['pairs_labeled']
    payload = {
        'question': (
            'Apakah mengganti lajur sparse produksi (FTS per toko, token dideduplikasi) dengan '
            'BM25 per ulasan, dan memberi peringkat rata-rata untuk skor seri di RRF, '
            'memperbaiki retrieval?'
        ),
        'judgments': _display(args.judgments),
        'label_coverage': coverage,
        'setup': {
            'variants': VARIANTS,
            'baseline': BASELINE,
            'primary_metric': PRIMARY_METRIC,
            'rrf_k': hr.rrf_k_constant(),
            'ranking_depth': 'semua toko aktif (top_k = jumlah toko)',
            'unlabeled_pairs': 'standar: grade 0; cond_*: dibuang dari daftar (Sakai 2007)',
            'ties_in_single_lane': f'nilai harapan, {TIE_SAMPLES} pemecahan seri acak',
            'significance': (
                f'bootstrap CI95 persentil ({BOOTSTRAP} resample) dan uji permutasi '
                f'berpasangan ({PERMUTATIONS} permutasi), seed {SEED}'
            ),
            'order_shuffles': len(orders),
            'paired_tests_on': 'nilai harapan per kueri atas urutan profil acak',
        },
        'summary_loaded_order': {name: _macro(r) for name, r in rows.items()},
        'summary_expected_over_orders': {name: _macro(r) for name, r in expected_rows.items()},
        'sparse_lane_matched_shops': {
            backend: {q: sum(1 for v in lanes[q]['bm25'].values() if v > 1e-9) for q in qids}
            for backend, lanes in lanes_by_backend.items()
        },
        'paired_comparisons': comparisons,
        'order_sensitivity': order_sensitivity,
        'sparse_latency': latency,
        'labeling_worklist': {
            'depth': WORKLIST_DEPTH,
            'pairs': len(worklist),
            'items': [
                {'query_id': q, 'place_id': pid, 'name': names.get(pid, '')} for q, pid in worklist
            ],
        },
        'per_query': {
            name: {q: {m: round(rows[name][q][m], 4) for m in PER_QUERY_METRICS} for q in qids}
            for name in rows
        },
        'top5': {
            name: {q: [names.get(pid, pid) for pid in r[q][:5]] for q in qids}
            for name, r in rankings_by_variant.items()
        },
    }
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'\nPasangan tanpa label di top-{WORKLIST_DEPTH} varian mana pun: {len(worklist)}')
    print(f'Hasil: {_display(args.out)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
