#!/usr/bin/env python3
"""
Ablasi end-to-end: jawaban user penuh (ringkasan LLM + kutipan) untuk
dense-only retrieval vs hybrid RRF, dengan jalur pipeline produksi.

  python scripts/eval/e2e_dense_hybrid_ablation.py
  python scripts/eval/e2e_dense_hybrid_ablation.py "coffee shop nyaman belajar musala dingin"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

DEFAULT_QUERY = (
    "coffee shop yang nyaman untuk belajar ada musala dan ruangan dingin"
)


def _retrieve_top_k_by_text_dense_only(
    profiles,
    *,
    query_tokens,
    dense_query_text,
    top_k=None,
    expansion_tokens=None,
    quality_by_place=None,
    **_kwargs,
):
    """Drop-in: kandidat diurutkan skor dense/ANN saja (tanpa BM25/RRF)."""
    from hybrid_retrieval import (
        blend_rrf_norm_with_quality,
        empty_activity_matcher,
        retrieval_top_k,
        score_shops_dense,
        sparse_tokens_from_keywords,
    )

    limit = top_k if top_k is not None else retrieval_top_k()
    quality_by_place = quality_by_place or {}
    raw_keywords = [str(t).strip() for t in (query_tokens or []) if str(t or "").strip()]
    clean_tokens = sparse_tokens_from_keywords(raw_keywords)
    dense_text = str(dense_query_text or "").strip()
    dense_raw, dense_telemetry = score_shops_dense(
        profiles,
        dense_text,
        query_tokens=clean_tokens,
        primary_tokens=clean_tokens,
    )
    max_d = max((float(v) for v in dense_raw.values()), default=0.0)
    scored: list[dict] = []
    for profile in profiles or []:
        pid = str(profile.get("place_id") or "").strip()
        if not pid:
            continue
        d = float(dense_raw.get(pid) or 0.0)
        if d <= 1e-9:
            continue
        dense_norm = d / max_d if max_d > 0 else d
        _rrf_norm, total, quality_s = blend_rrf_norm_with_quality(
            dense_norm,
            1.0,
            quality_by_place.get(pid),
        )
        scored.append({
            "place_id": pid,
            "name": profile.get("name") or "",
            "score": round(total, 6),
            "profile": profile,
            "score_detail": {
                "bm25_raw": 0.0,
                "bm25_score": 0.0,
                "dense_raw": round(d, 4),
                "dense_score": round(dense_norm, 4),
                "rrf_score": 0.0,
                "rrf_norm": round(dense_norm, 4),
                "retrieval_score": round(total, 4),
                "total_score": round(total, 4),
                "quality_score": None if quality_s is None else round(quality_s, 4),
            },
        })
    scored.sort(key=lambda item: (-item["score"], -float(item["score_detail"].get("dense_raw") or 0)))
    telemetry = {
        "mode": "dense_only_e2e",
        "profiles": len(profiles or []),
        "top_k": limit,
        "bm25_matched": 0,
        "dense_matched": len(scored),
        "dense": dense_telemetry,
        "kept_with_signal": len(scored),
        "ablation_lane": "dense_only",
    }
    matcher = empty_activity_matcher()
    return {
        "candidates": scored[:limit],
        "query_tokens": clean_tokens,
        "query_text": dense_text,
        "activity_tokens": clean_tokens,
        "attribute_tokens": [],
        "activity_query_text": dense_text,
        "activity_matcher": matcher,
        "telemetry": telemetry,
    }


def _run_pipeline(query: str, *, lane: str) -> dict[str, Any]:
    from free_text_intent import normalize_free_text_query
    from recommendation.pipeline import recommendation_pipeline_events

    q = normalize_free_text_query(query)
    auth_user = {"id": 1, "username": "ablation"}
    prefs: list = []

    patch_target = "recommendation.pipeline.retrieve_top_k_by_text"
    body: dict[str, Any] = {}
    status = 0

    def _consume():
        nonlocal body, status
        for kind, payload in recommendation_pipeline_events(prefs, auth_user, query_text=q):
            if kind == "result":
                body, status = payload
                return

    if lane == "dense_only":
        with patch(patch_target, side_effect=_retrieve_top_k_by_text_dense_only):
            _consume()
    else:
        _consume()

    return {
        "lane": lane,
        "http_status": status,
        "query_normalised": q,
        "body": body,
    }


def _user_facing_bundle(body: dict) -> dict:
    """Ringkas payload seperti yang dilihat user di UI."""
    recs = []
    for rec in body.get("recommendations") or []:
        evidence = rec.get("supporting_evidence") or rec.get("evidence") or {}
        quotes = evidence.get("modal_display_quotes") or evidence.get("display_quotes") or []
        snippet_quotes = [
            str((row.get("quote") if isinstance(row, dict) else row) or "")[:220]
            for row in quotes[:3]
        ]
        recs.append({
            "name": rec.get("name"),
            "place_id": rec.get("place_id"),
            "summary": rec.get("explanation") or rec.get("summary") or rec.get("reason"),
            "final_score": rec.get("final_score") or rec.get("score"),
            "quotes": snippet_quotes,
        })
    pipe = body.get("llm_pipeline") or {}
    return {
        "message": body.get("message"),
        "search_keywords": body.get("search_keywords"),
        "recommendations": recs,
        "other_options": [
            {
                "name": o.get("name"),
                "place_id": o.get("place_id"),
            }
            for o in (body.get("other_options") or [])[:5]
        ],
        "stage_ms": pipe.get("stage_ms"),
        "retrieval_mode": (pipe.get("retrieval") or {}).get("mode"),
        "rerank_backend": (pipe.get("rerank") or {}).get("backend") or pipe.get("stage_ms", {}).get("rerank_backend"),
        "degradation": pipe.get("degradation"),
    }


def _compare(rec_hybrid: list, rec_dense: list) -> dict:
    h_ids = [r.get("place_id") for r in rec_hybrid]
    d_ids = [r.get("place_id") for r in rec_dense]
    return {
        "delivered_hybrid": [r.get("name") for r in rec_hybrid],
        "delivered_dense_only": [r.get("name") for r in rec_dense],
        "only_in_hybrid": [r.get("name") for r in rec_hybrid if r.get("place_id") not in d_ids],
        "only_in_dense_only": [r.get("name") for r in rec_dense if r.get("place_id") not in h_ids],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="E2E ablation dense-only vs hybrid")
    parser.add_argument("query", nargs="?", default=DEFAULT_QUERY)
    parser.add_argument(
        "-o",
        "--out",
        default=str(ROOT / "data" / "eval" / "e2e_dense_hybrid_ablation.json"),
    )
    args = parser.parse_args()

    print(f"Query: {args.query!r}\n", flush=True)
    print("=== Menjalankan pipeline HYBRID (produksi) ===", flush=True)
    hybrid_run = _run_pipeline(args.query, lane="hybrid_rrf")
    print(f"status={hybrid_run['http_status']}", flush=True)

    print("\n=== Menjalankan pipeline DENSE-ONLY (ablasi) ===", flush=True)
    dense_run = _run_pipeline(args.query, lane="dense_only")
    print(f"status={dense_run['http_status']}", flush=True)

    hybrid_ui = _user_facing_bundle(hybrid_run.get("body") or {})
    dense_ui = _user_facing_bundle(dense_run.get("body") or {})
    cmp = _compare(hybrid_ui["recommendations"], dense_ui["recommendations"])

    report = {
        "query": args.query,
        "hybrid": hybrid_ui,
        "dense_only": dense_ui,
        "comparison": cmp,
        "raw_hybrid_retrieval": (hybrid_run.get("body") or {}).get("llm_pipeline", {}).get("retrieval"),
        "raw_dense_retrieval": (dense_run.get("body") or {}).get("llm_pipeline", {}).get("retrieval"),
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "=" * 60)
    print("OUTPUT USER — HYBRID")
    print("=" * 60)
    print(f"Pesan: {hybrid_ui.get('message') or '(default)'}")
    print(f"Keywords: {hybrid_ui.get('search_keywords')}")
    for i, rec in enumerate(hybrid_ui.get("recommendations") or [], 1):
        print(f"\n{i}. {rec.get('name')} (final={rec.get('final_score')})")
        print(f"   {str(rec.get('summary') or '')[:400]}")
        for q in rec.get("quotes") or []:
            print(f"   • «{q}»")

    print("\n" + "=" * 60)
    print("OUTPUT USER — DENSE ONLY")
    print("=" * 60)
    for i, rec in enumerate(dense_ui.get("recommendations") or [], 1):
        print(f"\n{i}. {rec.get('name')} (final={rec.get('final_score')})")
        print(f"   {str(rec.get('summary') or '')[:400]}")
        for q in rec.get("quotes") or []:
            print(f"   • «{q}»")

    print("\n=== Perbandingan ===")
    print(json.dumps(cmp, ensure_ascii=False, indent=2))
    print(f"\nLaporan: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())