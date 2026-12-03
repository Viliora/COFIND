#!/usr/bin/env python
"""
Evaluasi Query Intent Classifier.

Bagian 1 (offline, tanpa DB): akurasi klasifikasi strategi terhadap label manual
  data/eval/intent_classifier_queries.json (per kelas + confusion matrix).

Bagian 2 (butuh DATABASE_URL): retrieval nyata pada set golden
  data/eval/eval_queries.json + relevance_judgments.json, membandingkan
  routed (strategi dari classifier) vs always-hybrid vs sparse-only vs dense-only:
  Recall@k, nDCG@k, dan latensi retrieval (ms) per kueri.

Usage:
  python scripts/eval/intent_routing_ablation.py --classifier-only
  python scripts/eval/intent_routing_ablation.py --k 7
  python scripts/eval/intent_routing_ablation.py --out data/eval/intent_routing_ablation.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
EVAL_DIR = ROOT / "scripts" / "eval"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

CLASSIFIER_SET = ROOT / "data" / "eval" / "intent_classifier_queries.json"
GOLDEN_QUERIES = ROOT / "data" / "eval" / "eval_queries.json"
JUDGMENTS = ROOT / "data" / "eval" / "relevance_judgments.json"
DEFAULT_OUT = ROOT / "data" / "eval" / "intent_routing_ablation.json"

VARIANTS = ("routed", "hybrid", "sparse", "dense")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _classify(item: dict, profiles: Sequence[dict]):
    from pill_config import FACILITY_ATTRIBUTE_PILLS
    from query_intent_classifier import classify_retrieval_strategy

    pills = list(item.get("pills") or (item.get("input") or {}).get("pills") or [])
    if pills:
        return classify_retrieval_strategy(
            activity_pills=[p for p in pills if p not in FACILITY_ATTRIBUTE_PILLS],
            attribute_pills=[p for p in pills if p in FACILITY_ATTRIBUTE_PILLS],
            profiles=profiles,
        )
    text = item.get("query_text") or (item.get("input") or {}).get("query_text") or ""
    sparse = item.get("sparse_tokens")
    if sparse is None and item.get("input"):
        from hybrid_retrieval import sparse_tokens_from_keywords

        sparse = sparse_tokens_from_keywords((item.get("input") or {}).get("keywords_mock") or [])
    return classify_retrieval_strategy(query_text=text, sparse_tokens=sparse, profiles=profiles)


def classifier_accuracy(profiles: Sequence[dict]) -> dict:
    data = _load_json(CLASSIFIER_SET)
    rows = []
    confusion: Dict[str, Counter] = defaultdict(Counter)
    per_class: Dict[str, List[bool]] = defaultdict(list)
    for item in data["queries"]:
        result = _classify(item, profiles)
        ok = result.mode == item["expected_strategy"]
        confusion[item["expected_strategy"]][result.mode] += 1
        per_class[item.get("class") or "-"].append(ok)
        rows.append({
            "id": item["id"],
            "query": item.get("query_text") or ",".join(item.get("pills") or []),
            "expected": item["expected_strategy"],
            "predicted": result.mode,
            "reason": result.reason,
            "correct": ok,
        })
    total = len(rows)
    correct = sum(r["correct"] for r in rows)
    return {
        "n": total,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "per_class_accuracy": {k: round(sum(v) / len(v), 4) for k, v in sorted(per_class.items())},
        "confusion": {exp: dict(pred) for exp, pred in confusion.items()},
        "errors": [r for r in rows if not r["correct"]],
        "rows": rows,
    }


def _retrieve(profiles, item: dict, mode: str, top_k: int):
    from hybrid_retrieval import retrieve_top_k, retrieve_top_k_by_text
    from pill_config import FACILITY_ATTRIBUTE_PILLS, PILL_LABELS, PILL_MAPPING

    inp = item.get("input") or {}
    if item.get("route") == "pill":
        pills = list(inp.get("pills") or [])
        return retrieve_top_k(
            profiles,
            pills,
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
            top_k=top_k,
            activity_pills=[p for p in pills if p not in FACILITY_ATTRIBUTE_PILLS],
            attribute_pills=[p for p in pills if p in FACILITY_ATTRIBUTE_PILLS],
            retrieval_mode=mode,
        )
    return retrieve_top_k_by_text(
        profiles,
        query_tokens=list(inp.get("keywords_mock") or []),
        dense_query_text=str(inp.get("dense_query_mock") or inp.get("query_text") or ""),
        top_k=top_k,
        retrieval_mode=mode,
    )


def retrieval_ablation(profiles, k: int, repeats: int = 5) -> dict:
    from activity_gate_ablation import _load_judgments
    from relevance_metrics import ndcg_at_k, recall_at_k

    judgments = _load_judgments(JUDGMENTS)
    queries = [q for q in _load_json(GOLDEN_QUERIES)["queries"] if q["id"] in judgments]
    per_query = []
    for item in queries:
        strategy = _classify(item, profiles)
        rel = judgments[item["id"]]
        row = {"id": item["id"], "route": item.get("route"), "strategy": strategy.mode,
               "reason": strategy.reason}
        for variant in VARIANTS:
            mode = strategy.mode if variant == "routed" else variant
            # Pemanasan tanpa dihitung (cache embedding/model), lalu median dari beberapa ulangan.
            result = _retrieve(profiles, item, mode, top_k=k)
            timings = []
            for _ in range(max(1, repeats)):
                started = time.perf_counter()
                result = _retrieve(profiles, item, mode, top_k=k)
                timings.append((time.perf_counter() - started) * 1000.0)
            timings.sort()
            elapsed = timings[len(timings) // 2]
            ranked = [c["place_id"] for c in result.get("candidates") or []]
            tel = result.get("telemetry") or {}
            row[variant] = {
                "recall": round(recall_at_k(ranked, rel, k), 4),
                "ndcg": round(ndcg_at_k(ranked, rel, k), 4),
                "ms": round(elapsed, 1),
                "effective": tel.get("retrieval_strategy"),
                "fallback": bool(tel.get("strategy_fallback")),
            }
        per_query.append(row)
        print(f"  {item['id']:28} {strategy.mode:6} "
              + " ".join(f"{v}:nDCG={row[v]['ndcg']:.3f}/{row[v]['ms']:.0f}ms" for v in VARIANTS))

    def macro(variant: str, key: str) -> float:
        vals = [r[variant][key] for r in per_query]
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    summary = {
        v: {f"R@{k}": macro(v, "recall"), f"nDCG@{k}": macro(v, "ndcg"), "avg_ms": macro(v, "ms")}
        for v in VARIANTS
    }
    by_strategy: Dict[str, dict] = {}
    for mode in sorted({r["strategy"] for r in per_query}):
        rows = [r for r in per_query if r["strategy"] == mode]
        by_strategy[mode] = {
            "n": len(rows),
            **{
                v: round(sum(r[v]["ndcg"] for r in rows) / len(rows), 4)
                for v in ("routed", "hybrid")
            },
        }
    return {"k": k, "n_queries": len(per_query), "summary": summary,
            "routed_vs_hybrid_by_strategy_ndcg": by_strategy, "per_query": per_query}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--k", type=int, default=7)
    parser.add_argument("--classifier-only", action="store_true")
    parser.add_argument("--repeats", type=int, default=5, help="ulangan terukur per varian (median)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")

    profiles: List[dict] = []
    if not args.classifier_only:
        sys.path.insert(0, str(ROOT / "scripts" / "bab4"))
        from _common import load_profiles

        profiles, _ = load_profiles()

    print("== Akurasi Query Intent Classifier ==")
    acc = classifier_accuracy(profiles or _fallback_profiles())
    print(f"  akurasi: {acc['accuracy']:.3f} ({acc['n']} kueri)")
    print(f"  per kelas: {acc['per_class_accuracy']}")
    for err in acc["errors"]:
        print(f"  SALAH {err['id']}: '{err['query']}' expected={err['expected']} "
              f"predicted={err['predicted']} ({err['reason']})")

    out: dict = {"classifier": acc}
    if not args.classifier_only:
        print(f"\n== Retrieval: routed vs hybrid vs sparse vs dense (k={args.k}) ==")
        out["retrieval"] = retrieval_ablation(profiles, args.k, args.repeats)
        for variant, metrics in out["retrieval"]["summary"].items():
            print(f"  {variant:7} {metrics}")
        print(f"  per strategi (nDCG routed vs hybrid): {out['retrieval']['routed_vs_hybrid_by_strategy_ndcg']}")

    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTersimpan: {args.out}")
    return 0


def _fallback_profiles() -> List[dict]:
    """Profil minimal (nama + alamat) untuk uji classifier tanpa DB."""
    return [
        {"name": "Upz Coffee Space", "address": "Jl. Komp. Perdana Square, Parit Tokaya, Kec. Pontianak Sel."},
        {"name": "Anomali Coffee & Kitchen - Pontianak", "address": "Jl. Mujahidin No.4, Akcaya, Kec. Pontianak Sel."},
        {"name": "Tropic di Merdeka", "address": "Jl. Hos Cokroaminoto No.326, Darat Sekip, Kec. Pontianak Kota"},
        {"name": "Lokale KHW Hasyim", "address": "Jl. Khw. Hasyim No.150, Sungai Bangkong, Kec. Pontianak Kota"},
    ]


if __name__ == "__main__":
    raise SystemExit(main())
