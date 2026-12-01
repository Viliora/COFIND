#!/usr/bin/env python
"""
Evaluasi offline RAGAS reference-free (judge Gemini):
Faithfulness, Response Relevancy (answer_relevancy), Context Relevance.

Ketiganya hanya butuh user_input, response, dan retrieved_contexts — tanpa jawaban acuan.

  pip install -r requirements-dev.txt
  python scripts/eval/ragas_eval.py --dataset data/eval/ragas_cases_12q.jsonl --use-ragas

Memakai metrik `ragas.metrics.collections` yang dipanggil langsung per sampel (`ascore`),
kompatibel dengan InstructorLLM. Metrik legacy lewat `evaluate()` memanggil
`llm.agenerate_text` yang tidak dimiliki InstructorLLM, sehingga semua sampel jadi NaN.

Skor yang gagal TIDAK diisi nol: dicatat sebagai null beserta alasannya, dan rata-rata hanya
dihitung dari sampel yang berhasil. `metric_coverage` menunjukkan berapa yang berhasil per metrik.

Tanpa --use-ragas: hanya coverage field (tanpa API).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = Path(__file__).resolve().parent
for _p in (ROOT, EVAL_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from ragas_dataset import coverage_summary, load_cases, normalize_case  # noqa: E402

DEFAULT_DATASET = ROOT / "scripts" / "eval" / "ragas_smoke_dataset.json"
DEFAULT_OUT = ROOT / "scripts" / "eval" / "ragas_report.json"

# Metrik reference-free yang didukung.
SUPPORTED_METRICS = ("faithfulness", "answer_relevancy", "context_relevance")
DEFAULT_METRICS = SUPPORTED_METRICS

CALL_TIMEOUT_SECONDS = 300
MAX_ATTEMPTS = 3


def _parse_metrics(raw: Optional[str]) -> List[str]:
    if not raw or not raw.strip():
        return list(DEFAULT_METRICS)
    names = [m.strip().lower() for m in raw.split(",") if m.strip()]
    unknown = [n for n in names if n not in SUPPORTED_METRICS]
    if unknown:
        raise ValueError(
            f"Metrik tidak didukung: {unknown}. Reference-free yang tersedia: {list(SUPPORTED_METRICS)}. "
            "context_precision / context_recall membutuhkan jawaban acuan sungguhan dan tidak dijalankan."
        )
    return names


def _build_metrics(names: List[str], llm, embeddings) -> Dict[str, Any]:
    from ragas.metrics.collections import AnswerRelevancy, ContextRelevance, Faithfulness

    registry = {
        "faithfulness": lambda: Faithfulness(llm=llm),
        "answer_relevancy": lambda: AnswerRelevancy(llm=llm, embeddings=embeddings),
        "context_relevance": lambda: ContextRelevance(llm=llm),
    }
    return {name: registry[name]() for name in names}


def _skip_reason(name: str, row: Dict[str, Any]) -> Optional[str]:
    """Alasan sampel tidak bisa dinilai (data kosong), bukan kegagalan judge."""
    if not row.get("user_input"):
        return "user_input kosong"
    if name in ("faithfulness", "answer_relevancy") and not row.get("response"):
        return "response kosong"
    if name in ("faithfulness", "context_relevance") and not row.get("retrieved_contexts"):
        return "retrieved_contexts kosong"
    return None


async def _call_metric(name: str, metric: Any, row: Dict[str, Any]):
    if name == "faithfulness":
        return await metric.ascore(
            user_input=row["user_input"],
            response=row["response"],
            retrieved_contexts=row["retrieved_contexts"],
        )
    if name == "answer_relevancy":
        return await metric.ascore(user_input=row["user_input"], response=row["response"])
    return await metric.ascore(
        user_input=row["user_input"], retrieved_contexts=row["retrieved_contexts"],
    )


async def _score_one(name: str, metric: Any, row: Dict[str, Any]) -> Dict[str, Any]:
    skip = _skip_reason(name, row)
    if skip:
        return {"value": None, "status": "skipped", "reason": skip}
    last_error = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            result = await asyncio.wait_for(_call_metric(name, metric, row), CALL_TIMEOUT_SECONDS)
            value = getattr(result, "value", result)
            if value is None or value != value:  # None atau NaN
                return {"value": None, "status": "failed", "reason": "judge mengembalikan NaN"}
            return {"value": round(float(value), 4), "status": "ok", "reason": None}
        except Exception as err:  # noqa: BLE001 - dicatat sebagai kegagalan sampel
            last_error = f"{type(err).__name__}: {str(err)[:220]}"
            if attempt < MAX_ATTEMPTS:
                await asyncio.sleep(2.0 * attempt)
    return {"value": None, "status": "failed", "reason": last_error}


async def _score_all(rows: List[Dict[str, Any]], metrics: Dict[str, Any], max_workers: int):
    semaphore = asyncio.Semaphore(max(1, max_workers))
    total = len(rows) * len(metrics)
    done = 0

    async def run(idx: int, name: str):
        nonlocal done
        async with semaphore:
            outcome = await _score_one(name, metrics[name], rows[idx])
        done += 1
        if done % 5 == 0 or done == total:
            print(f"  RAGAS {done}/{total}", flush=True)
        return idx, name, outcome

    tasks = [run(i, name) for i in range(len(rows)) for name in metrics]
    return await asyncio.gather(*tasks)


def _summarize(rows: List[Dict[str, Any]], outcomes, names: List[str]) -> Dict[str, Any]:
    per_case: List[Dict[str, Any]] = [
        {"id": row.get("id"), **{name: None for name in names}, "status": {}, "reasons": {}}
        for row in rows
    ]
    for idx, name, outcome in outcomes:
        per_case[idx][name] = outcome["value"]
        per_case[idx]["status"][name] = outcome["status"]
        if outcome["reason"]:
            per_case[idx]["reasons"][name] = outcome["reason"]

    means: Dict[str, Optional[float]] = {}
    coverage: Dict[str, Dict[str, int]] = {}
    for name in names:
        statuses = [c["status"].get(name) for c in per_case]
        values = [c[name] for c in per_case if c[name] is not None]
        means[name] = round(sum(values) / len(values), 4) if values else None
        coverage[name] = {
            "total": len(per_case),
            "scored": statuses.count("ok"),
            "skipped": statuses.count("skipped"),
            "failed": statuses.count("failed"),
        }
    return {"metric_means": means, "metric_coverage": coverage, "per_case_scores": per_case}


def run_ragas_eval(
    cases: List[Dict[str, Any]],
    metric_names: List[str],
    *,
    max_workers: int,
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
    embeddings = build_ragas_embeddings() if "answer_relevancy" in metric_names else None
    metrics = _build_metrics(metric_names, llm, embeddings)

    rows = [normalize_case(c) for c in cases]
    outcomes = asyncio.run(_score_all(rows, metrics, max_workers))

    judge_model, embed_model = judge_info()
    summary = _summarize(rows, outcomes, metric_names)
    return {
        "ragas_version": getattr(ragas_pkg, "__version__", None),
        "judge_model": judge_model,
        "embedding_model": embed_model,
        "metrics_requested": metric_names,
        "answer_relevancy_strictness": 3 if "answer_relevancy" in metric_names else None,
        **summary,
    }


def _print_summary(ragas_report: Dict[str, Any]) -> bool:
    """Cetak ringkasan; return True bila semua sampel yang bisa dinilai berhasil."""
    all_ok = True
    print("\nHasil RAGAS (reference-free)")
    for name, mean in ragas_report["metric_means"].items():
        cov = ragas_report["metric_coverage"][name]
        mark = "" if cov["failed"] == 0 else "  <-- ADA YANG GAGAL"
        all_ok = all_ok and cov["failed"] == 0
        shown = "n/a" if mean is None else f"{mean:.4f}"
        print(f"  {name:18} mean={shown}  berhasil={cov['scored']}/{cov['total']} "
              f"dilewati={cov['skipped']} gagal={cov['failed']}{mark}")
    return all_ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Eval RAGAS reference-free (judge Gemini).")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--use-ragas", action="store_true")
    parser.add_argument(
        "--metrics", type=str, default=None,
        help=f"Comma-separated; default semua: {','.join(SUPPORTED_METRICS)}",
    )
    parser.add_argument(
        "--context-relevance", action="store_true",
        help="(Usang) context_relevance sudah termasuk metrik bawaan; flag ini diabaikan.",
    )
    parser.add_argument("--max-workers", type=int, default=2)
    args = parser.parse_args()

    if not args.dataset.is_file():
        print(f"Dataset tidak ada: {args.dataset}", file=sys.stderr)
        return 1

    cases = load_cases(args.dataset)
    report: Dict[str, Any] = {
        "dataset": str(args.dataset),
        "case_count": len(cases),
        "simple_coverage": [coverage_summary(c) for c in cases],
        "ragas": None,
    }

    exit_code = 0
    if args.use_ragas:
        try:
            metric_names = _parse_metrics(args.metrics)
            if args.context_relevance and "context_relevance" not in metric_names:
                metric_names.append("context_relevance")
            report["ragas"] = run_ragas_eval(cases, metric_names, max_workers=args.max_workers)
        except Exception as err:  # noqa: BLE001
            report["ragas_error"] = str(err)[:800]
            print(f"RAGAS gagal: {err}", file=sys.stderr)
            args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            return 1
        if not _print_summary(report["ragas"]):
            print("\nPERINGATAN: ada sampel yang gagal dinilai; jangan laporkan rata-rata "
                  "metrik tersebut sebelum penyebabnya dicek (lihat 'reasons' di laporan).",
                  file=sys.stderr)
            exit_code = 2

    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nLaporan: {args.out}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
