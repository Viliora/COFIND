#!/usr/bin/env python3
"""Ablasi dense-only vs hybrid RRF untuk satu query free-text (+ telemetri)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

os.environ.setdefault("COFIND_CROSS_ENCODER", "false")
os.environ.setdefault("COFIND_ACTIVITY_GATE_MODE", "off")

QUERY = (
    sys.argv[1]
    if len(sys.argv) > 1
    else "coffee shop yang nyaman untuk belajar ada musala dan ruangan dingin"
)


def _top_by_score(raw: dict, profiles: list, k: int) -> list[tuple[str, str, float]]:
    from hybrid_retrieval import retrieval_top_k

    k = k or retrieval_top_k()
    by_pid = {str(p.get("place_id")): p for p in profiles if p.get("place_id")}
    ranked = sorted(
        (pid for pid in by_pid if float(raw.get(pid) or 0.0) > 1e-9),
        key=lambda pid: -float(raw.get(pid) or 0.0),
    )
    out = []
    for pid in ranked[:k]:
        prof = by_pid.get(pid) or {}
        out.append((pid, str(prof.get("name") or pid), float(raw.get(pid) or 0.0)))
    return out


def _lex_hits(profile: dict, tokens: list[str]) -> list[str]:
    from hybrid_retrieval import review_text, text_matches_tokens

    hits = []
    for row in profile.get("reviews") or []:
        body = review_text(row)
        for tok in tokens:
            if text_matches_tokens(body, [tok]):
                hits.append(tok)
    return sorted(set(hits))


def main() -> int:
    from free_text_intent import extract_search_intent, normalize_free_text_query
    from hybrid_retrieval import (
        retrieval_top_k,
        score_bm25_for_hybrid_retrieval,
        score_shops_dense,
        sparse_tokens_from_keywords,
        retrieve_top_k_by_text,
    )
    from pill_config import PILL_LABELS, PILL_MAPPING
    from query_expansion import free_text_expansion_tokens
    from recommendation.helpers import (
        _build_profiles_for_recommendation,
        _llm_chat_for_pipeline,
        _load_all_place_ids,
        _parse_llm_json_with_repair,
        load_facilities_index,
    )

    q = normalize_free_text_query(QUERY)
    print(f"Query normalised: {q!r}\n", flush=True)

    intent = extract_search_intent(
        q,
        pill_labels=PILL_LABELS,
        pill_mapping=PILL_MAPPING,
        chat_fn=_llm_chat_for_pipeline,
        parse_json_fn=_parse_llm_json_with_repair,
    )
    keywords = [str(x).strip() for x in (intent.get("keywords") or []) if str(x).strip()]
    dense_q = str(intent.get("dense_query") or "").strip() or q
    expansion = free_text_expansion_tokens(intent, original_tokens=keywords)
    sparse = sparse_tokens_from_keywords(keywords)

    print("=== Intent ===")
    print(json.dumps({
        "backend": (intent.get("telemetry") or {}).get("backend"),
        "keywords": keywords,
        "dense_query": dense_q,
        "keyword_expansions": expansion,
        "sparse_tokens_bm25": sparse,
        "query_class": intent.get("query_class"),
        "telemetry": intent.get("telemetry"),
    }, ensure_ascii=False, indent=2))

    place_ids = _load_all_place_ids()
    profiles, _ = _build_profiles_for_recommendation(place_ids, facilities_index=load_facilities_index())
    k = retrieval_top_k()

    bm25_raw, bm25_meta = score_bm25_for_hybrid_retrieval(profiles, sparse, expansion_tokens=expansion)
    dense_raw, dense_telemetry = score_shops_dense(
        profiles, dense_q, query_tokens=sparse, primary_tokens=sparse,
    )

    dense_top = _top_by_score(dense_raw, profiles, k)
    bm25_top = _top_by_score(bm25_raw, profiles, k)

    hybrid = retrieve_top_k_by_text(
        profiles,
        query_tokens=keywords,
        dense_query_text=dense_q,
        top_k=k,
        expansion_tokens=expansion,
    )
    candidates = list(hybrid.get("candidates") or [])
    hybrid_ids = [str(c.get("place_id")) for c in candidates if c.get("place_id")]
    by_pid = {str(p.get("place_id")): p for p in profiles}

    print(f"\n=== Top-{k} dense-only (skor cosine/max-pool) ===")
    for i, (pid, name, sc) in enumerate(dense_top, 1):
        lex = _lex_hits(by_pid.get(pid) or {}, sparse)
        print(f"  {i}. {name[:42]:42} score={sc:.4f} lex_hits={lex[:8]}")

    print(f"\n=== Top-{k} BM25-only ===")
    for i, (pid, name, sc) in enumerate(bm25_top, 1):
        lex = _lex_hits(by_pid.get(pid) or {}, sparse)
        print(f"  {i}. {name[:42]:42} score={sc:.4f} lex_hits={lex[:8]}")

    print(f"\n=== Top-{k} hybrid RRF (produksi free-text) ===")
    cand_by_pid = {str(c.get("place_id")): c for c in candidates if c.get("place_id")}
    for i, pid in enumerate(hybrid_ids[:k], 1):
        name = str((by_pid.get(pid) or {}).get("name") or pid)
        sc = float((cand_by_pid.get(pid) or {}).get("score") or 0)
        lex = _lex_hits(by_pid.get(pid) or {}, sparse)
        print(f"  {i}. {name[:42]:42} rrf={sc:.5f} lex_hits={lex[:8]}")

    dense_set = {x[0] for x in dense_top}
    hybrid_set = set(hybrid_ids[:k])
    only_hybrid = hybrid_set - dense_set
    only_dense = dense_set - hybrid_set

    print("\n=== Perbandingan set top-k ===")
    print(f"  hanya di hybrid: {len(only_hybrid)} →", [str((by_pid.get(p) or {}).get('name'))[:30] for p in only_hybrid])
    print(f"  hanya di dense:  {len(only_dense)} →", [str((by_pid.get(p) or {}).get('name'))[:30] for p in only_dense])

    print("\n=== Telemetri hybrid ===")
    telem = hybrid.get("telemetry") or {}
    print(json.dumps({
        k: telem.get(k)
        for k in sorted(telem)
        if k not in ("dense",)
    }, ensure_ascii=False, indent=2, default=str))
    dense_t = telem.get("dense") or dense_telemetry
    print("\n=== Telemetri dense (intake) ===")
    print(json.dumps(dense_t, ensure_ascii=False, indent=2, default=str))

    issues = []
    if (dense_t.get("error") or telem.get("bm25_error")):
        issues.append(f"errors: dense={dense_t.get('error')} bm25={telem.get('bm25_error')}")
    if dense_t.get("pool") == "ann" and (dense_t.get("ann_rows") or 0) == 0:
        issues.append("ANN mengembalikan 0 baris — fallback max-pool?")
    if not keywords:
        issues.append("keywords kosong setelah intent")
    if "musala" in q.lower() and "musala" not in sparse and "mushola" not in sparse:
        issues.append("token musala/musholla tidak masuk BM25 — leksikal fasilitas bisa terlewat")
    if telem.get("bm25_matched", 0) == 0:
        issues.append("BM25 tidak match satu pun toko")

    print("\n=== Analisis masalah potensial ===")
    if issues:
        for line in issues:
            print(f"  - {line}")
    else:
        print("  Tidak ada error keras; perbedaan ranking murni trade-off dense vs RRF.")

    out_path = ROOT / "data" / "eval" / "single_query_ablation_latest.json"
    out_path.write_text(
        json.dumps({
            "query": q,
            "intent": intent,
            "dense_top": dense_top,
            "bm25_top": bm25_top,
            "hybrid_top_ids": hybrid_ids[:k],
            "telemetry": telem,
            "dense_telemetry": dense_t,
            "issues": issues,
        }, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"\nDisimpan: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())