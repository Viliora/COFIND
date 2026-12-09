#!/usr/bin/env python
"""
Evaluasi offline RAGAS reference-free (judge Gemini).

Metrik utama (bawaan): Faithfulness, Response Relevancy (answer_relevancy), Context Relevance.
Metrik opsional: context_utilization, response_groundedness.
Semuanya hanya butuh user_input, response, dan retrieved_contexts — tanpa jawaban acuan.

  pip install -r requirements-dev.txt
  python scripts/eval/ragas_eval.py --dataset data/eval/ragas_cases_40.jsonl --use-ragas --runs 3
  python scripts/eval/ragas_eval.py --dataset ... --use-ragas \\
      --metrics faithfulness,answer_relevancy,context_relevance,context_utilization

Memakai metrik `ragas.metrics.collections` yang dipanggil langsung per sampel (`ascore`),
kompatibel dengan InstructorLLM. Metrik legacy lewat `evaluate()` memanggil
`llm.agenerate_text` yang tidak dimiliki InstructorLLM, sehingga semua sampel jadi NaN.

Skor yang gagal TIDAK diisi nol: dicatat sebagai null beserta alasannya. `metric_coverage`
menunjukkan berapa sampel yang berhasil per metrik.

Dengan --runs N (disarankan 3), setiap sampel dinilai N kali. Laporan `aggregate` berisi:
  mean            rata-rata skor per sampel (dirata-rata antar-run), lalu dirata-rata antar-sampel
  sd_between_runs simpangan baku rata-rata metrik antar-run (stabilitas penilai)
  mean_within_case_sd  rata-rata simpangan skor satu sampel antar-run
  ci95            selang kepercayaan 95% bootstrap atas sampel (persentil, 2000 resampel)

Tanpa --use-ragas: hanya coverage field (tanpa API).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = Path(__file__).resolve().parent
for _p in (ROOT, EVAL_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from ragas_dataset import coverage_summary, load_cases, normalize_case  # noqa: E402

DEFAULT_DATASET = ROOT / 'scripts' / 'eval' / 'ragas_smoke_dataset.json'
DEFAULT_OUT = ROOT / 'scripts' / 'eval' / 'ragas_report.json'

# Metrik reference-free yang didukung.
SUPPORTED_METRICS = (
    'faithfulness',
    'answer_relevancy',
    'context_relevance',
    'context_utilization',
    'response_groundedness',
)
DEFAULT_METRICS = ('faithfulness', 'answer_relevancy', 'context_relevance')

CALL_TIMEOUT_SECONDS = 300
MAX_ATTEMPTS = 3
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 0


def _parse_metrics(raw: Optional[str]) -> List[str]:
    if not raw or not raw.strip():
        return list(DEFAULT_METRICS)
    names = [m.strip().lower() for m in raw.split(',') if m.strip()]
    unknown = [n for n in names if n not in SUPPORTED_METRICS]
    if unknown:
        raise ValueError(
            f'Metrik tidak didukung: {unknown}. Reference-free yang tersedia: {list(SUPPORTED_METRICS)}. '
            'context_precision / context_recall membutuhkan jawaban acuan sungguhan dan tidak dijalankan.'
        )
    return names


def _build_metrics(names: List[str], llm, embeddings) -> Dict[str, Any]:
    from ragas.metrics.collections import (
        AnswerRelevancy,
        ContextRelevance,
        ContextUtilization,
        Faithfulness,
        ResponseGroundedness,
    )

    registry = {
        'faithfulness': lambda: Faithfulness(llm=llm),
        'answer_relevancy': lambda: AnswerRelevancy(llm=llm, embeddings=embeddings),
        'context_relevance': lambda: ContextRelevance(llm=llm),
        'context_utilization': lambda: ContextUtilization(llm=llm),
        'response_groundedness': lambda: ResponseGroundedness(llm=llm),
    }
    return {name: registry[name]() for name in names}


_NEEDS_RESPONSE = {
    'faithfulness',
    'answer_relevancy',
    'context_utilization',
    'response_groundedness',
}
_NEEDS_CONTEXTS = {
    'faithfulness',
    'context_relevance',
    'context_utilization',
    'response_groundedness',
}


def _skip_reason(name: str, row: Dict[str, Any]) -> Optional[str]:
    """Alasan sampel tidak bisa dinilai (data kosong), bukan kegagalan judge."""
    if name != 'response_groundedness' and not row.get('user_input'):
        return 'user_input kosong'
    if name in _NEEDS_RESPONSE and not row.get('response'):
        return 'response kosong'
    if name in _NEEDS_CONTEXTS and not row.get('retrieved_contexts'):
        return 'retrieved_contexts kosong'
    return None


async def _call_metric(name: str, metric: Any, row: Dict[str, Any]):
    q, resp, ctx = row.get('user_input'), row.get('response'), row.get('retrieved_contexts')
    if name in ('faithfulness', 'context_utilization'):
        return await metric.ascore(user_input=q, response=resp, retrieved_contexts=ctx)
    if name == 'answer_relevancy':
        return await metric.ascore(user_input=q, response=resp)
    if name == 'response_groundedness':
        return await metric.ascore(response=resp, retrieved_contexts=ctx)
    return await metric.ascore(user_input=q, retrieved_contexts=ctx)


async def _score_one(name: str, metric: Any, row: Dict[str, Any]) -> Dict[str, Any]:
    skip = _skip_reason(name, row)
    if skip:
        return {'value': None, 'status': 'skipped', 'reason': skip}
    last_error = ''
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            result = await asyncio.wait_for(_call_metric(name, metric, row), CALL_TIMEOUT_SECONDS)
            value = getattr(result, 'value', result)
            if value is None or value != value:  # None atau NaN
                return {'value': None, 'status': 'failed', 'reason': 'judge mengembalikan NaN'}
            return {'value': round(float(value), 4), 'status': 'ok', 'reason': None}
        except Exception as err:  # noqa: BLE001 - dicatat sebagai kegagalan sampel
            last_error = f'{type(err).__name__}: {str(err)[:220]}'
            if attempt < MAX_ATTEMPTS:
                await asyncio.sleep(2.0 * attempt)
    return {'value': None, 'status': 'failed', 'reason': last_error}


PROGRESS_PATH: Optional[Path] = None  # diisi main(); file progres run yang sedang berjalan
_RUNS_TOTAL = 1


def _write_progress(run: int, done: int, total: int) -> None:
    if PROGRESS_PATH is None:
        return
    try:
        PROGRESS_PATH.write_text(
            json.dumps({'run': run, 'runs': _RUNS_TOTAL, 'done': done, 'total': total}),
            encoding='utf-8',
        )
    except OSError:
        pass  # pemantauan tidak boleh menggagalkan evaluasi


async def _score_all(
    rows: List[Dict[str, Any]], metrics: Dict[str, Any], max_workers: int, label: str
):
    semaphore = asyncio.Semaphore(max(1, max_workers))
    total = len(rows) * len(metrics)
    done = 0
    run_no = int(label.split()[-1]) if label.split()[-1].isdigit() else 1

    async def run(idx: int, name: str):
        nonlocal done
        async with semaphore:
            outcome = await _score_one(name, metrics[name], rows[idx])
        done += 1
        if done % 10 == 0 or done == total:
            print(f'  {label}: {done}/{total}', flush=True)
            _write_progress(run_no, done, total)
        return idx, name, outcome

    tasks = [run(i, name) for i in range(len(rows)) for name in metrics]
    return await asyncio.gather(*tasks)


def _bootstrap_ci(values: List[float]) -> Optional[List[float]]:
    if len(values) < 2:
        return None
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(values)
    means = sorted(
        sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOTSTRAP_RESAMPLES)
    )
    lo = means[int(0.025 * BOOTSTRAP_RESAMPLES)]
    hi = means[int(0.975 * BOOTSTRAP_RESAMPLES) - 1]
    return [round(lo, 4), round(hi, 4)]


def _aggregate(
    rows: List[Dict[str, Any]], runs_outcomes: List[list], names: List[str]
) -> Dict[str, Any]:
    n_runs = len(runs_outcomes)
    per_case: List[Dict[str, Any]] = [
        {
            'id': row.get('id'),
            **{name: [None] * n_runs for name in names},
            'status': {},
            'reasons': {},
        }
        for row in rows
    ]
    run_summaries = []
    for r, outcomes in enumerate(runs_outcomes):
        statuses: Dict[str, List[str]] = {name: [] for name in names}
        values: Dict[str, List[float]] = {name: [] for name in names}
        for idx, name, outcome in outcomes:
            per_case[idx][name][r] = outcome['value']
            statuses[name].append(outcome['status'])
            if outcome['value'] is not None:
                values[name].append(outcome['value'])
            if outcome['reason']:
                per_case[idx]['reasons'].setdefault(name, []).append(
                    f'run{r + 1}: {outcome["reason"]}'
                )
            per_case[idx]['status'].setdefault(name, []).append(outcome['status'])
        run_summaries.append(
            {
                'run': r + 1,
                'metric_means': {
                    n: (round(statistics.mean(v), 4) if v else None) for n, v in values.items()
                },
                'metric_coverage': {
                    n: {
                        'total': len(s),
                        'scored': s.count('ok'),
                        'skipped': s.count('skipped'),
                        'failed': s.count('failed'),
                    }
                    for n, s in statuses.items()
                },
            }
        )

    aggregate: Dict[str, Any] = {}
    for name in names:
        case_means, within_sd = [], []
        for c in per_case:
            vals = [v for v in c[name] if v is not None]
            c[f'{name}_mean'] = round(statistics.mean(vals), 4) if vals else None
            if vals:
                case_means.append(statistics.mean(vals))
            if len(vals) >= 2:
                within_sd.append(statistics.stdev(vals))
        run_means = [
            s['metric_means'][name] for s in run_summaries if s['metric_means'][name] is not None
        ]
        aggregate[name] = {
            'mean': round(statistics.mean(case_means), 4) if case_means else None,
            'sd_between_runs': round(statistics.stdev(run_means), 4)
            if len(run_means) >= 2
            else None,
            'mean_within_case_sd': round(statistics.mean(within_sd), 4) if within_sd else None,
            'ci95': _bootstrap_ci(case_means),
            'n_cases_scored': len(case_means),
            'n_cases_total': len(per_case),
        }
    return {'aggregate': aggregate, 'runs': run_summaries, 'per_case_scores': per_case}


def run_ragas_eval(
    cases: List[Dict[str, Any]],
    metric_names: List[str],
    *,
    max_workers: int,
    runs: int = 1,
) -> Dict[str, Any]:
    from ragas_gemini import (
        _load_project_env,
        build_ragas_embeddings,
        build_ragas_llm,
        judge_info,
    )

    _load_project_env()
    import ragas as ragas_pkg

    llm = build_ragas_llm()
    embeddings = build_ragas_embeddings() if 'answer_relevancy' in metric_names else None
    metrics = _build_metrics(metric_names, llm, embeddings)

    rows = [normalize_case(c) for c in cases]
    global _RUNS_TOTAL
    _RUNS_TOTAL = max(1, runs)
    runs_outcomes = []
    for r in range(max(1, runs)):
        print(f'Run {r + 1}/{runs}', flush=True)
        runs_outcomes.append(asyncio.run(_score_all(rows, metrics, max_workers, f'run {r + 1}')))

    judge_model, embed_model = judge_info()
    summary = _aggregate(rows, runs_outcomes, metric_names)
    return {
        'ragas_version': getattr(ragas_pkg, '__version__', None),
        'judge_model': judge_model,
        'embedding_model': embed_model,
        'judge_temperature': 0.0,
        'metrics_requested': metric_names,
        'runs_requested': runs,
        'answer_relevancy_strictness': 3 if 'answer_relevancy' in metric_names else None,
        'bootstrap': {'resamples': BOOTSTRAP_RESAMPLES, 'seed': BOOTSTRAP_SEED, 'unit': 'case'},
        # Kompatibel dengan laporan lama: rata-rata dan cakupan gabungan.
        'metric_means': {n: a['mean'] for n, a in summary['aggregate'].items()},
        **summary,
    }


def _print_summary(report: Dict[str, Any]) -> bool:
    """Cetak ringkasan; return True bila tidak ada sampel yang gagal dinilai."""
    all_ok = True
    print('\nHasil RAGAS (reference-free)')
    for name, agg in report['aggregate'].items():
        failed = sum(r['metric_coverage'][name]['failed'] for r in report['runs'])
        all_ok = all_ok and failed == 0
        mean = 'n/a' if agg['mean'] is None else f'{agg["mean"]:.4f}'
        ci = agg['ci95']
        ci_txt = f' CI95=[{ci[0]:.3f}, {ci[1]:.3f}]' if ci else ''
        sd = agg['sd_between_runs']
        sd_txt = f' SD_run={sd:.4f}' if sd is not None else ''
        wsd = agg['mean_within_case_sd']
        wsd_txt = f' SD_dalam_sampel={wsd:.4f}' if wsd is not None else ''
        mark = '  <-- ADA YANG GAGAL' if failed else ''
        print(
            f'  {name:22} mean={mean}{ci_txt}{sd_txt}{wsd_txt} '
            f'sampel={agg["n_cases_scored"]}/{agg["n_cases_total"]} gagal={failed}{mark}'
        )
    return all_ok


def main() -> int:
    parser = argparse.ArgumentParser(description='Eval RAGAS reference-free (judge Gemini).')
    parser.add_argument('--dataset', type=Path, default=DEFAULT_DATASET)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--use-ragas', action='store_true')
    parser.add_argument(
        '--metrics',
        type=str,
        default=None,
        help=f'Comma-separated; bawaan: {",".join(DEFAULT_METRICS)}. Tersedia: {",".join(SUPPORTED_METRICS)}',
    )
    parser.add_argument(
        '--runs', type=int, default=1, help='Jumlah run penilaian per sampel (disarankan 3).'
    )
    parser.add_argument(
        '--context-relevance',
        action='store_true',
        help='(Usang) context_relevance sudah termasuk metrik bawaan; flag ini diabaikan.',
    )
    parser.add_argument('--max-workers', type=int, default=2)
    args = parser.parse_args()

    if not args.dataset.is_file():
        print(f'Dataset tidak ada: {args.dataset}', file=sys.stderr)
        return 1

    global PROGRESS_PATH
    PROGRESS_PATH = args.out.with_suffix('.progress.json')
    cases = load_cases(args.dataset)
    report: Dict[str, Any] = {
        'dataset': str(args.dataset),
        'case_count': len(cases),
        'simple_coverage': [coverage_summary(c) for c in cases],
        'ragas': None,
    }

    exit_code = 0
    if args.use_ragas:
        try:
            metric_names = _parse_metrics(args.metrics)
            if args.context_relevance and 'context_relevance' not in metric_names:
                metric_names.append('context_relevance')
            report['ragas'] = run_ragas_eval(
                cases,
                metric_names,
                max_workers=args.max_workers,
                runs=args.runs,
            )
        except Exception as err:  # noqa: BLE001
            report['ragas_error'] = str(err)[:800]
            print(f'RAGAS gagal: {err}', file=sys.stderr)
            args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            return 1
        if not _print_summary(report['ragas']):
            print(
                '\nPERINGATAN: ada sampel yang gagal dinilai; jangan laporkan rata-rata '
                "metrik tersebut sebelum penyebabnya dicek (lihat 'reasons' di laporan).",
                file=sys.stderr,
            )
            exit_code = 2

    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\nLaporan: {args.out}')
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
