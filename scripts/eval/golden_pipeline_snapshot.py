#!/usr/bin/env python
"""
Golden snapshot pipeline rekomendasi penuh (jaring pengaman refactor).

Menjalankan ``recommendation_pipeline_events`` untuk setiap kueri di
data/eval/eval_queries.json lalu menyimpan body hasil akhirnya. Supaya hasil
deterministik dan aman dijalankan berulang:

- Semua panggilan LLM chat diganti stub yang selalu gagal
  (``llm._chat_with_fallback``), sehingga pipeline memakai jalur
  fallback deterministik. Prompt/parsing LLM tetap diuji oleh unit test.
- ``record_pipeline_run`` (INSERT telemetri) dan ``upsert_review_embedding``
  (isi vektor lazy) diganti no-op; jumlah pemanggilannya dicatat.
- Field yang berubah tiap run (durasi, run id, timestamp) dibuang.

Embedding kueri tetap memakai Gemini; setelah run pertama tersaji dari cache.

Usage:
  python scripts/eval/golden_pipeline_snapshot.py --out data/refactor/pipeline_base.json
  python scripts/eval/golden_pipeline_snapshot.py --out data/refactor/pipeline_now.json \
      --compare data/refactor/pipeline_base.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Kunci yang nilainya berubah tiap run (waktu, id) dan tidak mencerminkan perilaku.
_VOLATILE_KEY_PARTS = (
    '_ms',
    'ms_',
    'latency',
    'elapsed',
    'duration',
    'timestamp',
    'run_id',
    'created_at',
    'updated_at',
    'generated_at',
    'seconds',
)


def _is_volatile(key: str) -> bool:
    k = str(key).lower()
    # clause_hits: jumlah vektor klausa yang kebetulan masih ada di cache Redis/file
    # (ber-TTL), jadi berubah antar-run tanpa perubahan kode.
    return k in {'ms', 't', 'time', 'cache', 'clause_hits'} or any(
        part in k for part in _VOLATILE_KEY_PARTS
    )


def _scrub(value):
    """Buang kunci volatil dan bulatkan float supaya snapshot stabil."""
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in sorted(value.items()) if not _is_volatile(k)}
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    if isinstance(value, float):
        return round(value, 6)
    return value


def _install_stubs(counters: dict) -> None:
    from generation import llm
    from retrieval import embedding_store

    def _llm_unavailable(*_args, **_kwargs):
        counters['llm_calls'] += 1
        raise RuntimeError('golden snapshot: LLM di-stub')

    def _no_upsert(*_args, **_kwargs):
        counters['embedding_upserts'] += 1
        return False

    def _probe_ok(*_args, **_kwargs):
        # Probe asli memanggil Gemini 1 token; hasilnya bergantung jaringan/kuota.
        # Baseline dibuat saat probe sukses, jadi di sini selalu dianggap tersedia.
        counters['llm_probes'] += 1
        return True, None

    llm._chat_with_fallback = _llm_unavailable
    llm._probe_provider_once = _probe_ok
    embedding_store.upsert_review_embedding = _no_upsert


def _install_pipeline_stubs(counters: dict) -> None:
    import recommendation.pipeline as pipeline

    def _no_record(*_args, **_kwargs):
        counters['telemetry_writes'] += 1

    pipeline.record_pipeline_run = _no_record


def _run_query(pipeline_fn, item: dict) -> dict:
    inp = item.get('input') or {}
    if item.get('route') == 'pill':
        events = pipeline_fn(list(inp.get('pills') or []), {}, '')
    else:
        events = pipeline_fn([], {}, str(inp.get('query_text') or ''))
    stages, result = [], None
    for kind, payload in events:
        if kind == 'progress':
            stages.append((payload or {}).get('stage'))
        elif kind == 'result':
            result = payload
    if result is None:
        return {'id': item.get('id'), 'error': 'no_result', 'stages': stages}
    body, status = result
    return {'id': item.get('id'), 'status_code': status, 'stages': stages, 'body': _scrub(body)}


def _compare(before_path: Path, after: dict) -> int:
    before = _scrub(json.loads(before_path.read_text(encoding='utf-8')))
    by_before = {q['id']: q for q in before.get('queries') or []}
    by_after = {q['id']: q for q in after.get('queries') or []}
    diffs = [
        qid
        for qid in sorted(set(by_before) | set(by_after))
        if by_before.get(qid) != by_after.get(qid)
    ]
    if before.get('side_effects') != after.get('side_effects'):
        diffs.append('side_effects')
    if diffs:
        print('BERBEDA:', ', '.join(diffs))
        return 1
    print('identical')
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument(
        '--compare', type=Path, default=None, help='snapshot acuan; exit 1 bila berbeda'
    )
    parser.add_argument('--queries', type=Path, default=None)
    args = parser.parse_args()

    for path in (ROOT, ROOT / 'scripts' / 'eval'):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    os.chdir(ROOT)

    from dotenv import load_dotenv

    load_dotenv(ROOT / '.env')

    counters = {'llm_calls': 0, 'llm_probes': 0, 'embedding_upserts': 0, 'telemetry_writes': 0}
    _install_stubs(counters)

    from eval_queries_io import DEFAULT_EVAL_QUERIES, load_eval_queries

    from recommendation.pipeline import recommendation_pipeline_events

    _install_pipeline_stubs(counters)

    rows = [
        _run_query(recommendation_pipeline_events, item)
        for item in load_eval_queries(args.queries or DEFAULT_EVAL_QUERIES)
    ]
    snapshot = {
        'queries': rows,
        'side_effects': {
            'embedding_upserts': counters['embedding_upserts'],
            'telemetry_writes': counters['telemetry_writes'],
        },
        'llm_calls_stubbed': counters['llm_calls'],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8'
    )
    print(
        f'Snapshot: {args.out} ({len(rows)} query, '
        f'LLM di-stub {counters["llm_calls"]}x, upsert lazy {counters["embedding_upserts"]}x)'
    )
    if args.compare:
        return _compare(args.compare, snapshot)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
