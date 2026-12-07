#!/usr/bin/env python
"""
Analisis Tahap 4 dengan label manual (data/eval/relevance_judgments_manual.json):

  1. Kesepakatan label otomatis (rubric_v2_auto) vs manual pada pasangan yang sama.
  2. Varian retrieval vs baseline: vektor per klausa (COFIND_DENSE_CHUNKS) dan grid RRF k.
  3. Ambang dense: distribusi skor dense per grade + simulasi COFIND_DENSE_MIN_SIM.

Usage:
  python scripts/eval/compare_variants.py
  python scripts/eval/compare_variants.py --floors 0.70,0.72 --skip-rrf

Hasil: data/eval/manual_eval_report.json
"""

from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts' / 'eval'))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / '.env')

import relevance_metrics as rm  # noqa: E402
import variant_eval as ve  # noqa: E402

MANUAL = ROOT / 'data' / 'eval' / 'relevance_judgments_manual.json'
AUTO = ROOT / 'data' / 'eval' / 'relevance_judgments.json'
OUT = ROOT / 'data' / 'eval' / 'manual_eval_report.json'
RRF_GRID = ('5', '10', '20', '40', '100')


# --- statistik kecil (tanpa scipy) ---------------------------------------------------------
def _avg_ranks(values: Sequence[float]) -> List[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for t in range(i, j + 1):
            ranks[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def _pearson(x: Sequence[float], y: Sequence[float]) -> float:
    mx, my = st.fmean(x), st.fmean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sx = sum((a - mx) ** 2 for a in x) ** 0.5
    sy = sum((b - my) ** 2 for b in y) ** 0.5
    return sxy / (sx * sy) if sx and sy else 0.0


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    return _pearson(_avg_ranks(x), _avg_ranks(y))


def weighted_kappa(a: Sequence[int], b: Sequence[int], k: int = 4) -> float:
    """Cohen's kappa berbobot kuadratik untuk grade 0..k-1."""
    n = len(a)
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[x][y] += 1
    pa = [sum(obs[i]) / n for i in range(k)]
    pb = [sum(obs[i][j] for i in range(k)) / n for j in range(k)]
    w = [[(i - j) ** 2 / (k - 1) ** 2 for j in range(k)] for i in range(k)]
    o = sum(w[i][j] * obs[i][j] / n for i in range(k) for j in range(k))
    e = sum(w[i][j] * pa[i] * pb[j] for i in range(k) for j in range(k))
    return 1 - o / e if e else 0.0


# --- bagian analisis ------------------------------------------------------------------------
def agreement(
    auto: Mapping[str, Mapping[str, float]], manual: Mapping[str, Mapping[str, float]]
) -> dict:
    pairs = [
        (int(auto[q][p]), int(manual[q][p]))
        for q in manual
        for p in manual[q]
        if q in auto and p in auto[q]
    ]
    a = [x for x, _ in pairs]
    m = [y for _, y in pairs]
    confusion = {
        f'auto{i}': {f'manual{j}': sum(1 for x, y in pairs if x == i and y == j) for j in range(4)}
        for i in range(4)
    }
    manual_total = sum(len(v) for v in manual.values())
    return {
        'pairs_overlap': len(pairs),
        'manual_pairs': manual_total,
        'manual_pairs_without_auto_label': manual_total - len(pairs),
        'exact_agreement': round(sum(x == y for x, y in pairs) / len(pairs), 4) if pairs else 0.0,
        'within_1': round(sum(abs(x - y) <= 1 for x, y in pairs) / len(pairs), 4) if pairs else 0.0,
        'binary_agreement_ge1': round(sum((x >= 1) == (y >= 1) for x, y in pairs) / len(pairs), 4)
        if pairs
        else 0.0,
        'spearman': round(spearman(a, m), 4) if pairs else 0.0,
        'weighted_kappa_quadratic': round(weighted_kappa(a, m), 4) if pairs else 0.0,
        'mean_auto': round(st.fmean(a), 3) if a else 0.0,
        'mean_manual': round(st.fmean(m), 3) if m else 0.0,
        'confusion': confusion,
    }


def _row(name: str, rankings, rel, ref_pq, k: int) -> dict:
    pq = ve.per_query_metrics(rankings, rel, k)
    n, r, m = ve.macro(pq)
    judged = {q: list(v) for q, v in rel.items()}
    cmp = ve.paired_compare(ref_pq, pq) if ref_pq is not None else None
    return {
        'variant': name,
        f'ndcg@{k}': round(n, 4),
        f'recall@{k}': round(r, 4),
        f'mrr@{k}': round(m, 4),
        'unjudged_in_topk': ve.unjudged_at_k(rankings, judged, k),
        'vs_baseline': None
        if cmp is None
        else {key: (round(v, 4) if isinstance(v, float) else v) for key, v in cmp.items()},
        'per_query_ndcg': {q: round(v[0], 4) for q, v in pq.items()},
        '_pq': pq,
    }


def _print_rows(title: str, rows: List[dict], k: int) -> None:
    print(f'\n== {title}')
    print(
        f'{"varian":<22}{"nDCG":>8}{"Recall":>8}{"MRR":>8}  {"dNDCG":>8}  menang/kalah/seri  CI95'
    )
    for row in rows:
        cmp = row['vs_baseline']
        tail = (
            ''
            if cmp is None
            else (
                f'  {cmp["mean"]:+8.4f}  {cmp["wins"]:>3}/{cmp["losses"]:<3}/{cmp["ties"]:<3}'
                f'       [{cmp["ci_low"]:+.3f}, {cmp["ci_high"]:+.3f}]'
            )
        )
        print(
            f'{row["variant"]:<22}{row[f"ndcg@{k}"]:8.4f}{row[f"recall@{k}"]:8.4f}'
            f'{row[f"mrr@{k}"]:8.4f}{tail}'
        )


def dense_scores(overrides: Mapping[str, str], rel) -> List[Tuple[str, str, float, int]]:
    """Skor dense agregat per (query, toko berlabel), dari kandidat lengkap (top_k 50)."""
    with ve.env_overrides({**overrides, 'COFIND_RETRIEVAL_TOP_K': '50'}):
        cands = rm._candidates_from_retrieval()
    out = []
    for qid, rows in cands.items():
        for c in rows:
            pid = str(c.get('place_id') or '')
            if qid in rel and pid in rel[qid]:
                score = float((c.get('score_detail') or {}).get('dense_score') or 0.0)
                out.append((qid, pid, score, int(rel[qid][pid])))
    return out


def _dist(values: Sequence[float]) -> dict:
    if not values:
        return {'n': 0}
    qs = st.quantiles(values, n=10) if len(values) >= 2 else [values[0]] * 9
    return {
        'n': len(values),
        'min': round(min(values), 4),
        'p10': round(qs[0], 4),
        'median': round(st.median(values), 4),
        'p90': round(qs[-1], 4),
        'max': round(max(values), 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--k', type=int, default=7)
    parser.add_argument(
        '--floors', default='', help='ambang dense dipisah koma (default: dari distribusi)'
    )
    parser.add_argument('--skip-rrf', action='store_true')
    args = parser.parse_args()
    k = args.k

    manual = ve.load_judgments(MANUAL)
    auto = ve.load_judgments(AUTO)
    report: dict = {'judgments': str(MANUAL.relative_to(ROOT)), 'k': k}

    # 1. Kesepakatan label
    report['agreement_auto_vs_manual'] = agreement(auto, manual)
    ag = report['agreement_auto_vs_manual']
    print('== 1. Label otomatis vs manual')
    print(
        f'pasangan sama: {ag["pairs_overlap"]} dari {ag["manual_pairs"]} label manual | '
        f'sama persis {ag["exact_agreement"]:.1%} | selisih<=1 {ag["within_1"]:.1%} | '
        f'biner(>=1) {ag["binary_agreement_ge1"]:.1%} | Spearman {ag["spearman"]:.3f} | '
        f'kappa-w {ag["weighted_kappa_quadratic"]:.3f} | rata2 auto {ag["mean_auto"]} vs manual {ag["mean_manual"]}'
    )

    # 2. Varian
    variants: Dict[str, Dict[str, str]] = {
        'baseline': {},
        'chunks': {'COFIND_DENSE_CHUNKS': 'true'},
    }
    if not args.skip_rrf:
        variants.update({f'rrf_k_{v}': {'COFIND_RRF_K': v} for v in RRF_GRID})
        variants.update(
            {
                f'chunks+rrf_k_{v}': {'COFIND_DENSE_CHUNKS': 'true', 'COFIND_RRF_K': v}
                for v in RRF_GRID
            }
        )
    rankings = {name: ve.run_rankings(ov) for name, ov in variants.items()}
    base_pq = ve.per_query_metrics(rankings['baseline'], manual, k)
    rows = [_row(n, rankings[n], manual, None if n == 'baseline' else base_pq, k) for n in variants]
    _print_rows('2. Varian vs baseline (label manual)', rows, k)

    auto_base = ve.per_query_metrics(rankings['baseline'], auto, k)
    auto_rows = [
        _row(n, rankings[n], auto, None if n == 'baseline' else auto_base, k)
        for n in ('baseline', 'chunks')
    ]
    _print_rows('2b. Baseline vs chunks dengan label otomatis (pembanding)', auto_rows, k)

    # 3. Ambang dense
    print('\n== 3. Skor dense per grade (label manual)')
    floor_report = {}
    for name in ('baseline', 'chunks'):
        scores = dense_scores(variants[name], manual)
        by_grade = {g: [s for _, _, s, gg in scores if gg == g] for g in range(4)}
        relevant = [s for _, _, s, g in scores if g >= 1]
        dist = {f'grade_{g}': _dist(v) for g, v in by_grade.items()}
        dist['grade_ge1'] = _dist(relevant)
        auc_pairs = [(r, z) for r in relevant for z in by_grade[0]]
        auc = (
            sum(1.0 if r > z else 0.5 if r == z else 0.0 for r, z in auc_pairs) / len(auc_pairs)
            if auc_pairs
            else 0.0
        )
        dist['auc_ge1_vs_0'] = round(auc, 4)
        floor_report[name] = {'distribution': dist}
        print(f'[{name}] AUC(grade>=1 vs 0) = {auc:.3f}')
        for g in range(4):
            print(f'   grade {g}: {dist[f"grade_{g}"]}')

    base_scores = dense_scores({}, manual)
    if args.floors:
        floors = [f.strip() for f in args.floors.split(',') if f.strip()]
    else:
        rel_scores = sorted(s for _, _, s, g in base_scores if g >= 1)
        zero_scores = sorted(s for _, _, s, g in base_scores if g == 0)
        cands = {rel_scores[0] - 0.001} if rel_scores else set()
        if zero_scores:
            cands.update(st.quantiles(zero_scores, n=4))
        floors = [f'{v:.4f}' for v in sorted(cands)]
    floor_rows = []
    for f in floors:
        rk = ve.run_rankings({'COFIND_DENSE_MIN_SIM': f})
        floor_rows.append(_row(f'dense_min_sim={f}', rk, manual, base_pq, k))
    _print_rows('3b. Simulasi ambang dense (baseline + COFIND_DENSE_MIN_SIM)', floor_rows, k)
    floor_report['simulation'] = [
        {key: v for key, v in r.items() if key != '_pq'} for r in floor_rows
    ]

    report['variants_manual'] = [{key: v for key, v in r.items() if key != '_pq'} for r in rows]
    report['variants_auto'] = [{key: v for key, v in r.items() if key != '_pq'} for r in auto_rows]
    report['dense_floor'] = floor_report
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\nHasil: {OUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
