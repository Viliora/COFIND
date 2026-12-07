#!/usr/bin/env python
"""
Export case RAGAS dari pipeline rekomendasi (Gemini-only): query pill atau free text.

  python scripts/eval/export_ragas_dataset.py --dry-run
  python scripts/eval/export_ragas_dataset.py --limit 18
  python scripts/eval/export_ragas_dataset.py --include-free-text --per-query 2 --out data/eval/ragas_cases_40.jsonl

Konteks = kutipan ulasan yang dilihat LLM ringkasan + kutipan modal (lihat
generation.claim_verifier.faithfulness_context_quotes), sama dengan yang diperiksa Claim Verifier.
Setiap kutipan konteks diawali nama toko ("[Nama Toko] kutipan"), sama seperti blok data
yang dilihat LLM ringkasan. Tanpa ini penilai Faithfulness menolak setiap klaim yang
menyebut nama toko karena nama itu tidak ada di konteks.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / 'data' / 'eval' / 'ragas_cases.jsonl'

MAX_CONTEXT_CHUNKS = 12  # panjang per kutipan: generation.claim_verifier.CONTEXT_CHUNK_CHARS (280)


def _configure_gemini_only_env() -> None:
    """Matikan HF agar probe pipeline memakai Gemini."""
    os.environ['HF_API_TOKEN'] = ''
    os.environ['HF_TOKEN'] = ''
    os.environ.setdefault('COFIND_LLM_GROUNDING_CHECK', 'true')
    os.environ.setdefault('COFIND_MODAL_QUOTE_LLM', 'false')
    os.environ.setdefault('COFIND_LLM_KEYWORD_EXPANSION', 'false')


def _quote_text(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get('quote') or item.get('text') or '').strip()
    return str(item or '').strip()


def _collect_contexts(evidence: Dict[str, Any], shop_name: str = '') -> List[str]:
    """Konteks RAGAS = daftar kutipan yang sama dengan yang diperiksa Claim Verifier."""
    from generation.claim_verifier import faithfulness_context_quotes

    prefix = f'[{shop_name.strip()}] ' if shop_name and shop_name.strip() else ''
    return [prefix + q for q in faithfulness_context_quotes(evidence, limit=MAX_CONTEXT_CHUNKS)]


def _build_response(rec: Dict[str, Any]) -> str:
    parts: List[str] = []
    name = rec.get('name') or ''
    if name:
        parts.append(f'Rekomendasi: {name}.')
    # Response = teks yang benar-benar dibaca pengguna di UI: ringkasan terverifikasi + bukti.
    explanation = (rec.get('explanation') or '').strip()
    # Kalimat guard need (dari data sistem, bukan klaim LLM; mis. "Belum ada ulasan yang
    # membahas X") dikecualikan dari Faithfulness — diukur terpisah sebagai need coverage.
    guard = (rec.get('need_coverage') or {}).get('guard_sentences') or []
    for sentence in guard:
        explanation = explanation.replace(str(sentence), ' ')
    explanation = ' '.join(explanation.split())
    if explanation:
        parts.append(explanation)
    evidence = rec.get('supporting_evidence') or {}
    for item in (evidence.get('modal_display_quotes') or [])[:3]:
        q = _quote_text(item)
        if q:
            parts.append(f'Bukti: "{q}"')
    return ' '.join(parts).strip()


def _user_input_from_query(query: Dict[str, Any]) -> str:
    inp = query.get('input') or {}
    pills = inp.get('pills') or []
    if pills:
        # Label yang dibaca pengguna di UI (mis. "Working Space/WFC"), bukan kunci internal.
        from query.pills import PILL_LABELS

        labels = [str(PILL_LABELS.get(p) or p) for p in pills]
        return 'Cari coffee shop dengan preferensi: ' + ', '.join(labels)
    text = (inp.get('query_text') or '').strip()
    return text or str(query.get('id') or '')


def _ground_truth_from_query(query: Dict[str, Any]) -> str:
    verbatim = (query.get('verbatim') or '').strip()
    if verbatim:
        return verbatim
    pills = (query.get('input') or {}).get('pills') or []
    if pills:
        return f'Rekomendasi relevan untuk pill: {", ".join(pills)}.'
    return str((query.get('input') or {}).get('query_text') or query.get('id') or '')


def _run_pipeline(
    pills: List[str],
    auth_user: Dict[str, Any],
    *,
    query_text: str = '',
) -> Dict[str, Any]:
    import app
    from recommendation.pipeline import recommendation_pipeline_events

    with app.app.test_request_context():
        for kind, payload in recommendation_pipeline_events(
            pills, auth_user, query_text=query_text
        ):
            if kind == 'result':
                body, status = payload
                return {'status': status, 'body': body}
    return {'status': 500, 'body': {'recommendations': []}}


def _pipeline_inputs_from_query(query: Dict[str, Any]) -> tuple[List[str], str]:
    inp = query.get('input') or {}
    route = str(query.get('route') or '').strip().lower()
    raw_text = (inp.get('query_text') or '').strip()
    pills = [str(p).strip() for p in (inp.get('pills') or []) if str(p).strip()]

    if route == 'free_text' or (not pills and raw_text):
        from query.intent import normalize_free_text_query

        return [], normalize_free_text_query(raw_text)
    return pills, ''


def export_case(
    query: Dict[str, Any],
    auth_user: Dict[str, Any],
    *,
    per_query: int = 1,
) -> List[Dict[str, Any]]:
    """Satu baris per rekomendasi (hingga `per_query` teratas) untuk satu kueri."""
    pills, query_text = _pipeline_inputs_from_query(query)
    result = _run_pipeline(pills, auth_user, query_text=query_text)
    body = result.get('body') or {}
    recs = body.get('recommendations') or []
    base: Dict[str, Any] = {
        'query_id': query.get('id'),
        'route': query.get('route'),
        'user_input': _user_input_from_query(query),
        'ground_truth': _ground_truth_from_query(query),
        'export_status': result.get('status'),
        'pipeline_message': body.get('message'),
    }
    llm_pipe = body.get('llm_pipeline') or {}
    deg = llm_pipe.get('degradation') or {}
    strategy = (llm_pipe.get('retrieval') or {}).get('retrieval_strategy')
    verify_by_pid = {
        str(row.get('place_id')): row
        for row in ((llm_pipe.get('claim_verification') or {}).get('per_shop') or [])
    }
    if not recs:
        return [
            {
                **base,
                'id': query.get('id'),
                'rank': None,
                'export_error': 'no_recommendations',
                'contexts': [],
                'response': '',
            }
        ]

    rows: List[Dict[str, Any]] = []
    for rank, rec in enumerate(recs[: max(1, per_query)], start=1):
        evidence = rec.get('supporting_evidence') or {}
        shop_name = str(rec.get('name') or '')
        rows.append(
            {
                **base,
                'id': query.get('id') if per_query <= 1 else f'{query.get("id")}#r{rank}',
                'rank': rank,
                'shop_name': shop_name,
                'contexts': _collect_contexts(evidence, shop_name),
                'response': _build_response(rec),
                'place_id': rec.get('place_id'),
                'ranking_source': rec.get('ranking_source'),
                'retrieval_strategy': strategy,
                'llm_route': deg.get('llm_route') or deg.get('route'),
                'claim_verification': verify_by_pid.get(str(rec.get('place_id'))),
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--limit', type=int, default=None)
    parser.add_argument('--queries', type=Path, default=None, help='eval_queries.json')
    parser.add_argument('--ids', type=str, default=None, help='Comma-separated query ids')
    parser.add_argument('--dry-run', action='store_true', help='Hanya 1 query pertama')
    parser.add_argument('--include-free-text', action='store_true')
    parser.add_argument(
        '--per-query',
        type=int,
        default=1,
        help='Jumlah rekomendasi teratas yang diekspor per kueri (1 = hanya teratas).',
    )
    args = parser.parse_args()

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    from dotenv import load_dotenv

    load_dotenv(ROOT / '.env')
    _configure_gemini_only_env()

    _eval_dir = ROOT / 'scripts' / 'eval'
    if str(_eval_dir) not in sys.path:
        sys.path.insert(0, str(_eval_dir))
    from eval_queries_io import DEFAULT_EVAL_QUERIES, load_eval_queries

    id_list = [x.strip() for x in args.ids.split(',')] if args.ids else None
    limit = 1 if args.dry_run else args.limit
    queries_path = args.queries or DEFAULT_EVAL_QUERIES
    try:
        queries = load_eval_queries(
            queries_path,
            limit=limit,
            ids=id_list,
            pill_only=not args.include_free_text,
        )
    except FileNotFoundError as err:
        print(err, file=sys.stderr)
        return 1
    if not queries:
        print(f'Tidak ada query di {queries_path}.', file=sys.stderr)
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    auth_user = {'id': 1}
    written = 0
    with args.out.open('w', encoding='utf-8') as fh:
        for query in queries:
            print(f'Export {query.get("id")} ...', flush=True)
            try:
                rows = export_case(query, auth_user, per_query=args.per_query)
            except Exception as err:
                rows = [
                    {
                        'id': query.get('id'),
                        'query_id': query.get('id'),
                        'export_error': str(err)[:500],
                        'user_input': _user_input_from_query(query),
                        'contexts': [],
                        'response': '',
                        'ground_truth': _ground_truth_from_query(query),
                    }
                ]
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + '\n')
                written += 1
            fh.flush()

    print(f'Tulis {written} baris → {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
