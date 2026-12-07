#!/usr/bin/env python
"""
Kesepakatan antar-penilai manusia dan antara penilai LLM (RAGAS) dengan manusia.

  python scripts/eval/judge_human_agreement.py \\
      --rater1 data/eval/human_validation/validasi_penilai_1_hasil.csv \\
      --rater2 data/eval/human_validation/validasi_penilai_2_hasil.csv \\
      --ragas scripts/eval/ragas_report_40.json

Skala manusia: ya = 1, sebagian = 0.5, tidak = 0.
Pemetaan pertanyaan → metrik: q1 → faithfulness, q2 → answer_relevancy, q3 → context_relevance.

Yang dihitung per pertanyaan:
  - Cohen's kappa berbobot kuadratik antar-manusia (skala ordinal 3 kelas) + persentase setuju.
  - Spearman antara skor RAGAS per kasus (rata-rata antar-run) dan rata-rata skor dua manusia.
  - Cohen's kappa berbobot antara RAGAS (dibagi 3 kelas) dan konsensus manusia.
    Ambang kelas RAGAS ditetapkan SEBELUM melihat data: < 0.5 tidak, 0.5–< 0.85 sebagian, >= 0.85 ya.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_KEY = ROOT / 'data' / 'eval' / 'human_validation' / 'validation_key.json'

QUESTION_TO_METRIC = {
    'q1_didukung_kutipan': 'faithfulness',
    'q2_sesuai_kebutuhan': 'answer_relevancy',
    'q3_kutipan_relevan': 'context_relevance',
}
SCALE = {'ya': 1.0, 'sebagian': 0.5, 'tidak': 0.0}
CLASSES = (0.0, 0.5, 1.0)
RAGAS_THRESHOLDS = (0.5, 0.85)  # ditetapkan sebelum melihat data


def _read_rater(path: Path) -> Dict[str, Dict[str, Optional[float]]]:
    out: Dict[str, Dict[str, Optional[float]]] = {}
    with path.open(encoding='utf-8-sig', newline='') as fh:
        for row in csv.DictReader(fh):
            pid = (row.get('pair_id') or '').strip()
            if not pid:
                continue
            out[pid] = {}
            for q in QUESTION_TO_METRIC:
                raw = (row.get(q) or '').strip().lower()
                out[pid][q] = SCALE.get(raw)
                if raw and raw not in SCALE:
                    print(
                        f"Peringatan: {path.name} {pid} {q} berisi '{raw}' (bukan ya/sebagian/tidak)",
                        file=sys.stderr,
                    )
    return out


def _ragas_class(score: float) -> float:
    if score < RAGAS_THRESHOLDS[0]:
        return 0.0
    if score < RAGAS_THRESHOLDS[1]:
        return 0.5
    return 1.0


def weighted_kappa(a: Sequence[float], b: Sequence[float]) -> Optional[float]:
    """Cohen's kappa berbobot kuadratik untuk kelas {0, 0.5, 1}."""
    n = len(a)
    if n == 0:
        return None
    k = len(CLASSES)
    idx = {c: i for i, c in enumerate(CLASSES)}
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1
    row = [sum(obs[i]) for i in range(k)]
    col = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    w = [[((i - j) ** 2) / ((k - 1) ** 2) for j in range(k)] for i in range(k)]
    num = sum(w[i][j] * obs[i][j] for i in range(k) for j in range(k))
    den = sum(w[i][j] * row[i] * col[j] / n for i in range(k) for j in range(k))
    if den == 0:
        return 1.0 if num == 0 else None  # semua di satu kelas yang sama
    return round(1 - num / den, 4)


def _ranks(values: Sequence[float]) -> List[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for t in range(i, j + 1):
            ranks[order[t]] = avg
        i = j + 1
    return ranks


def spearman(x: Sequence[float], y: Sequence[float]) -> Optional[float]:
    if len(x) < 3:
        return None
    rx, ry = _ranks(x), _ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx) ** 0.5
    vy = sum((b - my) ** 2 for b in ry) ** 0.5
    if vx == 0 or vy == 0:
        return None  # salah satu sisi konstan (mis. Context Relevance selalu 1.0)
    return round(cov / (vx * vy), 4)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    parser.add_argument('--rater1', type=Path, required=True)
    parser.add_argument('--rater2', type=Path, required=True)
    parser.add_argument('--ragas', type=Path, required=True, help='Laporan ragas_eval.py')
    parser.add_argument('--key', type=Path, default=DEFAULT_KEY)
    parser.add_argument(
        '--out',
        type=Path,
        default=ROOT / 'data' / 'eval' / 'human_validation' / 'agreement_report.json',
    )
    args = parser.parse_args()

    r1, r2 = _read_rater(args.rater1), _read_rater(args.rater2)
    key = json.loads(args.key.read_text(encoding='utf-8'))['pairs']
    ragas = json.loads(args.ragas.read_text(encoding='utf-8'))['ragas']
    ragas_by_case = {c['id']: c for c in ragas['per_case_scores']}

    report: Dict[str, object] = {
        'n_pairs': len(key),
        'ragas_thresholds': RAGAS_THRESHOLDS,
        'questions': {},
    }
    print(f'Pasangan: {len(key)}')
    for q, metric in QUESTION_TO_METRIC.items():
        h1, h2, both_ids = [], [], []
        for pid in key:
            a, b = (r1.get(pid) or {}).get(q), (r2.get(pid) or {}).get(q)
            if a is not None and b is not None:
                h1.append(a)
                h2.append(b)
                both_ids.append(pid)
        human_kappa = weighted_kappa(h1, h2)
        pct = round(sum(1 for a, b in zip(h1, h2) if a == b) / len(h1), 4) if h1 else None

        judge, human_mean, judge_cls, human_cls = [], [], [], []
        for pid, a, b in zip(both_ids, h1, h2):
            case = ragas_by_case.get(key[pid]['case_id']) or {}
            score = case.get(f'{metric}_mean')
            if score is None:
                continue
            judge.append(score)
            mean = (a + b) / 2
            human_mean.append(mean)
            judge_cls.append(_ragas_class(score))
            # Konsensus: jika berbeda satu tingkat, dibulatkan ke 'sebagian'
            human_cls.append(a if a == b else 0.5)
        res = {
            'metric': metric,
            'n_human_pairs': len(h1),
            'human_weighted_kappa': human_kappa,
            'human_percent_agreement': pct,
            'n_judge_pairs': len(judge),
            'judge_human_spearman': spearman(judge, human_mean),
            'judge_human_weighted_kappa': weighted_kappa(judge_cls, human_cls),
        }
        report['questions'][q] = res
        print(
            f'  {q:22} -> {metric:18} kappa_manusia={res["human_weighted_kappa"]} '
            f'setuju={res["human_percent_agreement"]} rho_judge={res["judge_human_spearman"]} '
            f'kappa_judge={res["judge_human_weighted_kappa"]} (n={len(judge)})'
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Laporan: {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
