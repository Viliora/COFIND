#!/usr/bin/env python
"""
Tuning konstanta RRF k terhadap label relevansi; bandingkan tiap nilai dengan k acuan secara
berpasangan (menang/kalah per query + CI95 bootstrap) supaya hasil 19 query tidak dibaca berlebihan.

Usage:
  python scripts/eval/threshold_tuning.py --judgments data/eval/relevance_judgments_manual.json
  python scripts/eval/threshold_tuning.py --rrf-k 5,10,20,40,60,100 --set COFIND_DENSE_CHUNKS=true
  python scripts/eval/threshold_tuning.py --dry-run

Hasil ditulis ke --out (default data/eval/rrf_k_tuning.json).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts' / 'eval'))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / '.env')

import variant_eval as ve  # noqa: E402

DEFAULT_JUDGMENTS = ROOT / 'data' / 'eval' / 'relevance_judgments.json'
DEFAULT_OUT = ROOT / 'data' / 'eval' / 'rrf_k_tuning.json'
DEFAULT_GRID = '5,10,20,40,60,100'


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--judgments', type=Path, default=DEFAULT_JUDGMENTS)
    parser.add_argument('--k', type=int, default=7, help='cutoff metrik (nDCG@k dst.)')
    parser.add_argument(
        '--rrf-k', default=DEFAULT_GRID, help='daftar nilai COFIND_RRF_K, dipisah koma'
    )
    parser.add_argument('--reference', default='60', help='nilai RRF k acuan untuk perbandingan')
    parser.add_argument(
        '--set',
        action='append',
        default=[],
        metavar='KEY=VAL',
        help='env tambahan untuk semua varian (boleh berulang)',
    )
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    grid = [v.strip() for v in args.rrf_k.split(',') if v.strip()]
    if args.reference not in grid:
        grid.append(args.reference)
    extra = dict(item.split('=', 1) for item in args.set)
    if args.dry_run:
        print(
            json.dumps({'rrf_k': grid, 'reference': args.reference, 'extra_env': extra}, indent=2)
        )
        return 0

    rel = ve.load_judgments(args.judgments)
    if not rel:
        print('Judgments kosong.', file=sys.stderr)
        return 1
    judged = {q: list(m.keys()) for q, m in rel.items()}

    per_value = {}
    for value in grid:
        rankings = ve.run_rankings({**extra, 'COFIND_RRF_K': value})
        pq = ve.per_query_metrics(rankings, rel, args.k)
        per_value[value] = {
            'rankings': rankings,
            'per_query': pq,
            'macro': ve.macro(pq),
            'unjudged': ve.unjudged_at_k(rankings, judged, args.k),
        }

    ref = per_value[args.reference]['per_query']
    report = {
        'judgments': str(args.judgments),
        'k': args.k,
        'extra_env': extra,
        'reference_rrf_k': args.reference,
        'results': [],
    }
    print(
        f'{"RRF k":>6} {"nDCG":>7} {"Recall":>7} {"MRR":>7}  dNDCG vs {args.reference:<4} '
        f'menang/kalah  CI95            tak-berlabel'
    )
    for value in grid:
        row = per_value[value]
        cmp = ve.paired_compare(ref, row['per_query'])
        n, r, m = row['macro']
        print(
            f'{value:>6} {n:7.4f} {r:7.4f} {m:7.4f}  {cmp["mean"]:+.4f}      '
            f'{cmp["wins"]:>2}/{cmp["losses"]:<2}        [{cmp["ci_low"]:+.3f}, {cmp["ci_high"]:+.3f}]  '
            f'{row["unjudged"]}'
        )
        report['results'].append(
            {
                'rrf_k': value,
                f'ndcg@{args.k}': round(n, 4),
                f'recall@{args.k}': round(r, 4),
                f'mrr@{args.k}': round(m, 4),
                'vs_reference': {
                    key: (round(v, 4) if isinstance(v, float) else v) for key, v in cmp.items()
                },
                'unjudged_in_topk': row['unjudged'],
                'per_query_ndcg': {q: round(v[0], 4) for q, v in row['per_query'].items()},
            }
        )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\nHasil: {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
