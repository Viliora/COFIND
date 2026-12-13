"""
Telemetri pipeline rekomendasi: konfigurasi terpadu, run id, snapshot degradasi,
log JSON terstruktur, dan persistensi ringkas untuk dashboard admin.
"""

from __future__ import annotations

import contextvars
import json
import uuid
from typing import Any, Dict, List, Optional

from core.log import get_logger

logger = get_logger('metric')

_llm_usage_bucket: contextvars.ContextVar[Optional[List[Dict[str, Any]]]] = contextvars.ContextVar(
    'cofind_llm_usage_bucket',
    default=None,
)

_TABLE_READY = False

# Hasil akhir satu run rekomendasi. Hanya 'success' yang mengirim rekomendasi ke pengguna.
RUN_STATUSES = ('success', 'empty', 'blocked', 'error')

# Kolom yang ditambahkan setelah tabel dibuat. ADD COLUMN IF NOT EXISTS membuat tabel lama
# di produksi ikut punya kolom ini tanpa migrasi terpisah.
_RUN_OUTCOME_COLUMNS = (
    ('input_mode', 'TEXT'),  # 'pill' | 'free_text'
    ('query_text', 'TEXT'),  # teks bebas yang sudah dinormalisasi; NULL untuk jalur pill
    ('outcome_reason', 'TEXT'),  # alasan run berhenti tanpa rekomendasi; NULL bila sukses
    ('delivered_place_ids', 'TEXT'),  # array JSON place_id yang dikirim, urut peringkat
)
_QUERY_TEXT_MAX_CHARS = 200


def new_pipeline_run_id() -> str:
    return uuid.uuid4().hex


def begin_llm_usage_collection() -> contextvars.Token:
    return _llm_usage_bucket.set([])


def reset_llm_usage_collection(token: contextvars.Token) -> None:
    try:
        _llm_usage_bucket.reset(token)
    except ValueError:
        _llm_usage_bucket.set(None)


def push_llm_usage(
    *,
    stage: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    model: Optional[str] = None,
) -> None:
    bucket = _llm_usage_bucket.get()
    if bucket is None:
        return
    if total_tokens <= 0:
        total_tokens = int(prompt_tokens or 0) + int(completion_tokens or 0)
    bucket.append(
        {
            'stage': str(stage or 'llm'),
            'prompt_tokens': int(prompt_tokens or 0),
            'completion_tokens': int(completion_tokens or 0),
            'total_tokens': int(total_tokens or 0),
            'model': (model or '').strip() or None,
        }
    )


def summarize_llm_usage(entries: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    rows = entries if entries is not None else (_llm_usage_bucket.get() or [])
    prompt = sum(int(r.get('prompt_tokens') or 0) for r in rows)
    completion = sum(int(r.get('completion_tokens') or 0) for r in rows)
    total = sum(int(r.get('total_tokens') or 0) for r in rows)
    if total <= 0:
        total = prompt + completion
    by_stage: Dict[str, Dict[str, int]] = {}
    for row in rows:
        stage = str(row.get('stage') or 'llm')
        slot = by_stage.setdefault(
            stage, {'calls': 0, 'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}
        )
        slot['calls'] += 1
        slot['prompt_tokens'] += int(row.get('prompt_tokens') or 0)
        slot['completion_tokens'] += int(row.get('completion_tokens') or 0)
        slot['total_tokens'] += int(row.get('total_tokens') or 0)
    return {
        'calls': len(rows),
        'prompt_tokens': prompt,
        'completion_tokens': completion,
        'total_tokens': total,
        'by_stage': by_stage,
    }


def full_pipeline_config() -> Dict[str, object]:
    """Gabungan flag env pipeline rekomendasi (audit / respons API)."""
    import os

    from generation.grounding import pipeline_config as llm_core_config
    from retrieval.dense import (
        gate_config as semantic_gate_config,
    )
    from retrieval.dense import (
        model_name as embedding_model_name,
    )
    from retrieval.embedding_store import (
        PGVECTOR_DIM,
        embedding_store_mode,
        use_pgvector_store,
    )
    from retrieval.hybrid import (
        ann_top_k,
        dense_use_ann_enabled,
        retrieval_top_k,
    )
    from retrieval.modes import intent_min_candidates

    def _flag(name: str, default: bool = False) -> bool:
        raw = (os.getenv(name) or '').strip().lower()
        if not raw:
            return default
        return raw in ('1', 'true', 'yes', 'on')

    core = dict(llm_core_config())
    from generation.evidence_verifier import verifier_config

    evidence = dict(verifier_config())
    semantic = dict(semantic_gate_config())
    return {
        **core,
        'retrieval_top_k': retrieval_top_k(),
        'intent_min_candidates': intent_min_candidates(),
        'evidence_verification': evidence,
        'semantic_gate': semantic,
        'dev_llm_strict': _flag('COFIND_DEV_LLM_STRICT', False),
        'modal_quote_llm': _flag('COFIND_MODAL_QUOTE_LLM', False),
        'embedding_store': embedding_store_mode(),
        'pgvector_active': use_pgvector_store(),
        'embedding_model': embedding_model_name(),
        'pgvector_dim': PGVECTOR_DIM,
        'dense_use_ann': dense_use_ann_enabled(),
        'ann_top_k': ann_top_k(),
        'embedding_async': _flag('COFIND_EMBEDDING_ASYNC', False),
    }


def build_degradation_snapshot(
    *,
    llm_available: bool,
    evidence_verification_telemetry: Optional[Dict[str, object]] = None,
    rerank_backend: str = 'hybrid',
    rerank_telemetry: Optional[Dict[str, object]] = None,
    delivered_count: int = 0,
    summary_fallback_count: int = 0,
) -> Dict[str, object]:
    evidence = dict(evidence_verification_telemetry or {})
    skipped = evidence.get('skipped')
    from generation.evidence_verifier import evidence_verifier_enabled

    if not evidence_verifier_enabled():
        evidence_mode = 'disabled'
    elif skipped:
        evidence_mode = f'skipped:{skipped}'
    else:
        # embedding | lexical
        evidence_mode = str(evidence.get('relevance_source') or 'lexical')

    rerank_tel = dict(rerank_telemetry or {})
    rerank_backend = str(rerank_backend or 'hybrid').strip().lower()
    ranking = 'rrf'

    return {
        'llm_available': bool(llm_available),
        'ranking': ranking,
        'rerank_error': rerank_tel.get('error'),
        'evidence_verification': evidence_mode,
        'summary': 'llm' if summary_fallback_count <= 0 and llm_available else 'mixed_or_fallback',
        'delivered_count': int(delivered_count or 0),
    }


def log_recommendation_run_json(payload: Dict[str, Any]) -> None:
    """Satu baris JSON untuk agregasi log (grep / Loki / skripsi)."""
    try:
        logger.info(
            json.dumps({'event': 'recommendation_pipeline_run', **payload}, ensure_ascii=False)
        )
    except Exception as err:
        logger.debug(f'log_recommendation_run_json gagal: {err}')


def ensure_pipeline_runs_table() -> bool:
    global _TABLE_READY
    if _TABLE_READY:
        return True
    conn = None
    try:
        from features.auth import get_db_connection

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS recommendation_pipeline_runs (
                id SERIAL PRIMARY KEY,
                run_id TEXT NOT NULL UNIQUE,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                preferences_key TEXT,
                status TEXT NOT NULL DEFAULT 'success',
                delivered_count INTEGER NOT NULL DEFAULT 0,
                total_ms REAL,
                clause_sentiment_ms REAL,
                rerank_backend TEXT,
                clause_sentiment_mode TEXT,
                metadata_prior_applied INTEGER DEFAULT 0,
                metadata_penalized INTEGER DEFAULT 0,
                llm_prompt_tokens INTEGER DEFAULT 0,
                llm_completion_tokens INTEGER DEFAULT 0,
                llm_total_tokens INTEGER DEFAULT 0,
                snapshot_json TEXT,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        for column, sql_type in _RUN_OUTCOME_COLUMNS:
            cursor.execute(
                'ALTER TABLE recommendation_pipeline_runs '
                f'ADD COLUMN IF NOT EXISTS {column} {sql_type}'
            )
        conn.commit()
        _TABLE_READY = True
        return True
    except Exception as err:
        logger.warning(f'ensure_pipeline_runs_table: {err}')
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def record_pipeline_run(
    *,
    run_id: str,
    user_id: Optional[int],
    preferences_key: str,
    status: str,
    delivered_count: int,
    stage_ms: Dict[str, object],
    retrieval_telemetry: Dict[str, object],
    snapshot: Dict[str, object],
    token_usage: Dict[str, object],
    input_mode: Optional[str] = None,
    query_text: Optional[str] = None,
    outcome_reason: Optional[str] = None,
    delivered_place_ids: Optional[List[str]] = None,
) -> None:
    """Simpan satu baris per run, baik sukses maupun berhenti lebih awal (lihat RUN_STATUSES)."""
    if not ensure_pipeline_runs_table():
        return
    conn = None
    try:
        from features.auth import get_db_connection

        # Kolom clause_sentiment_* dipertahankan (tanpa migrasi) dan kini berisi
        # data Evidence Verifier, pengganti clause aspect sentiment.
        clause_mode = str((snapshot or {}).get('evidence_verification') or '')
        place_ids = [str(pid) for pid in (delivered_place_ids or []) if pid]
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO recommendation_pipeline_runs (
                run_id, user_id, preferences_key, status, delivered_count, total_ms,
                clause_sentiment_ms, rerank_backend, clause_sentiment_mode,
                metadata_prior_applied, metadata_penalized,
                llm_prompt_tokens, llm_completion_tokens, llm_total_tokens,
                snapshot_json, input_mode, query_text, outcome_reason, delivered_place_ids
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                user_id,
                preferences_key or '',
                status or 'success',
                int(delivered_count or 0),
                float(stage_ms.get('total_ms') or 0),
                float(stage_ms.get('evidence_verification_ms') or 0),
                str(stage_ms.get('rerank_backend') or ''),
                clause_mode,
                int(retrieval_telemetry.get('metadata_prior_applied') or 0),
                int(retrieval_telemetry.get('metadata_penalized') or 0),
                int(token_usage.get('prompt_tokens') or 0),
                int(token_usage.get('completion_tokens') or 0),
                int(token_usage.get('total_tokens') or 0),
                json.dumps(snapshot or {}, ensure_ascii=False, default=str),
                (input_mode or None),
                (str(query_text or '').strip()[:_QUERY_TEXT_MAX_CHARS] or None),
                (outcome_reason or None),
                json.dumps(place_ids, ensure_ascii=False),
            ),
        )
        conn.commit()
    except Exception as err:
        logger.warning(f'record_pipeline_run gagal: {err}')
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _since_filter(days: int):
    """Fragmen WHERE 'dalam N hari terakhir' beserta parameternya, untuk Postgres atau SQLite."""
    from core.db import use_postgres

    if use_postgres():
        return "created_at >= NOW() - (%s * INTERVAL '1 day')", days
    return "datetime(created_at) >= datetime('now', ?)", f'-{days} days'


def fetch_pipeline_dashboard_stats(days: int = 14) -> Dict[str, object]:
    """Agregat ringkas untuk panel admin.

    runs_total, status_counts, dan daily_runs menghitung semua run. Latensi, token,
    metadata prior, hybrid retrieval, dan pemakaian ANN hanya dari run 'success', supaya
    run yang berhenti lebih awal (tanpa LLM ringkasan) tidak menurunkan rata-ratanya.
    """
    out: Dict[str, object] = {
        'runs_total': 0,
        'runs_success': 0,
        'status_counts': {status: 0 for status in RUN_STATUSES},
        'avg_total_ms': None,
        'max_total_ms': None,
        'avg_clause_sentiment_ms': None,
        'avg_llm_tokens': None,
        'max_llm_tokens': None,
        'clause_applied_rate': None,
        'avg_metadata_prior_applied': None,
        'avg_hybrid_retrieval_ms': None,
        'ann_usage_rate': None,
        'daily_runs': [],
    }
    if not ensure_pipeline_runs_table():
        return out
    conn = None
    try:
        from core.db import dict_from_row, use_postgres
        from features.auth import get_db_connection

        days = max(1, min(int(days or 14), 90))
        since_sql, since_param = _since_filter(days)
        if use_postgres():
            day_sql = "TO_CHAR(DATE(created_at), 'YYYY-MM-DD')"
            day_group = 'DATE(created_at)'
        else:
            day_sql = day_group = 'date(created_at)'
        conn = get_db_connection()
        cursor = conn.cursor()
        agg = cursor.execute(
            f"""
            SELECT COUNT(*) AS runs_total,
                   SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS runs_success,
                   AVG(CASE WHEN status = 'success' THEN total_ms END) AS avg_total_ms,
                   MAX(CASE WHEN status = 'success' THEN total_ms END) AS max_total_ms,
                   AVG(CASE WHEN status = 'success' THEN clause_sentiment_ms END)
                       AS avg_clause_sentiment_ms,
                   AVG(CASE WHEN status = 'success' THEN
                       CASE WHEN clause_sentiment_mode = 'embedding' THEN 1.0 ELSE 0.0 END
                   END) AS clause_applied_rate,
                   AVG(CASE WHEN status = 'success' THEN llm_total_tokens END) AS avg_llm_tokens,
                   MAX(CASE WHEN status = 'success' THEN llm_total_tokens END) AS max_llm_tokens,
                   AVG(CASE WHEN status = 'success' THEN metadata_prior_applied END)
                       AS avg_metadata_prior_applied
            FROM recommendation_pipeline_runs
            WHERE {since_sql}
            """,
            (since_param,),
        ).fetchone()
        rd = dict_from_row(cursor, agg) or {}
        out['runs_total'] = int(rd.get('runs_total') or 0)
        out['runs_success'] = int(rd.get('runs_success') or 0)
        if out['runs_success'] > 0:
            for key in (
                'avg_total_ms',
                'max_total_ms',
                'avg_clause_sentiment_ms',
                'avg_llm_tokens',
                'avg_metadata_prior_applied',
            ):
                val = rd.get(key)
                if val is not None:
                    out[key] = round(float(val), 1)
            max_tokens = rd.get('max_llm_tokens')
            if max_tokens is not None:
                out['max_llm_tokens'] = int(round(float(max_tokens)))
            for key in ('clause_applied_rate',):
                val = rd.get(key)
                if val is not None:
                    out[key] = round(100.0 * float(val), 1)

        status_rows = cursor.execute(
            f"""
            SELECT status, COUNT(*) AS cnt
            FROM recommendation_pipeline_runs
            WHERE {since_sql}
            GROUP BY status
            """,
            (since_param,),
        ).fetchall()
        status_counts = dict(out['status_counts'])
        for row in status_rows or []:
            srow = dict_from_row(cursor, row) or {}
            status = str(srow.get('status') or 'success')
            status_counts[status] = status_counts.get(status, 0) + int(srow.get('cnt') or 0)
        out['status_counts'] = status_counts

        daily_rows = cursor.execute(
            f"""
            SELECT {day_sql} AS day_key,
                   COUNT(*) AS cnt,
                   SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success_cnt
            FROM recommendation_pipeline_runs
            WHERE {since_sql}
            GROUP BY {day_group}
            ORDER BY {day_group}
            """,
            (since_param,),
        ).fetchall()
        trend = []
        for row in daily_rows or []:
            drow = dict_from_row(cursor, row) or {}
            trend.append(
                {
                    'date': str(drow.get('day_key') or '')[:10],
                    'count': int(drow.get('cnt') or 0),
                    'success': int(drow.get('success_cnt') or 0),
                }
            )
        out['daily_runs'] = trend

        snap_rows = cursor.execute(
            f"""
            SELECT snapshot_json, total_ms
            FROM recommendation_pipeline_runs
            WHERE {since_sql}
              AND status = 'success'
              AND snapshot_json IS NOT NULL AND snapshot_json != ''
            """,
            (since_param,),
        ).fetchall()
        hybrid_ms_vals = []
        ann_hits = 0
        snap_total = 0
        for row in snap_rows or []:
            srow = dict_from_row(cursor, row) or {}
            raw = srow.get('snapshot_json')
            if not raw:
                continue
            snap_total += 1
            try:
                snap = json.loads(raw) if isinstance(raw, str) else raw
            except (TypeError, json.JSONDecodeError):
                continue
            if not isinstance(snap, dict):
                continue
            hms = snap.get('hybrid_retrieval_ms')
            if hms is not None:
                try:
                    hybrid_ms_vals.append(float(hms))
                except (TypeError, ValueError):
                    pass
            if str(snap.get('dense_pool') or '').lower() == 'ann':
                ann_hits += 1
        if hybrid_ms_vals:
            out['avg_hybrid_retrieval_ms'] = round(
                sum(hybrid_ms_vals) / len(hybrid_ms_vals),
                1,
            )
        if snap_total > 0:
            out['ann_usage_rate'] = round(100.0 * ann_hits / snap_total, 1)
    except Exception as err:
        logger.warning(f'fetch_pipeline_dashboard_stats: {err}')
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return out


def fetch_pill_demand_stats(days: int = 14) -> Dict[str, object]:
    """Pill yang paling sering diminta, dipisah antara run yang ada hasilnya dan yang tidak.

    Hanya run jalur pill (preferences_key terisi). Satu run dengan beberapa pill dihitung
    sekali untuk tiap pill-nya. `served` = run 'success'; `not_served` = run 'empty'.
    Run 'error' (kegagalan sistem, bukan celah katalog) tidak dihitung. Pill yang sudah
    pensiun (tidak ada di PILL_MAPPING) dibuang setelah normalisasi alias.
    """
    out: Dict[str, object] = {'days': 0, 'pill_runs': 0, 'activities': [], 'attributes': []}
    if not ensure_pipeline_runs_table():
        return out
    conn = None
    try:
        from core.db import dict_from_row
        from features.auth import get_db_connection
        from query.pill_aliases import normalize_pill_keys
        from query.pills import FACILITY_ATTRIBUTE_PILLS, PILL_LABELS, PILL_MAPPING

        days = max(1, min(int(days or 14), 90))
        out['days'] = days
        since_sql, since_param = _since_filter(days)
        conn = get_db_connection()
        cursor = conn.cursor()
        rows = cursor.execute(
            f"""
            SELECT preferences_key, status, COUNT(*) AS cnt
            FROM recommendation_pipeline_runs
            WHERE {since_sql}
              AND preferences_key IS NOT NULL AND preferences_key <> ''
              AND (input_mode IS NULL OR input_mode = 'pill')
              AND status IN ('success', 'empty')
            GROUP BY preferences_key, status
            """,
            (since_param,),
        ).fetchall()

        by_pill: Dict[str, Dict[str, int]] = {}
        pill_runs = 0
        for row in rows or []:
            rd = dict_from_row(cursor, row) or {}
            count = int(rd.get('cnt') or 0)
            served = str(rd.get('status') or '') == 'success'
            pills = [
                p
                for p in normalize_pill_keys(str(rd.get('preferences_key') or '').split('+'))
                if p in PILL_MAPPING
            ]
            if not pills:
                continue
            pill_runs += count
            for pill in pills:
                slot = by_pill.setdefault(pill, {'served': 0, 'not_served': 0})
                slot['served' if served else 'not_served'] += count

        items = []
        for pill, slot in by_pill.items():
            items.append(
                {
                    'pill': pill,
                    'label': PILL_LABELS.get(pill, pill),
                    'group': 'attributes' if pill in FACILITY_ATTRIBUTE_PILLS else 'activities',
                    'total': slot['served'] + slot['not_served'],
                    'served': slot['served'],
                    'not_served': slot['not_served'],
                }
            )
        items.sort(key=lambda item: (-item['total'], item['label']))
        out['pill_runs'] = pill_runs
        out['activities'] = [i for i in items if i['group'] == 'activities']
        out['attributes'] = [i for i in items if i['group'] == 'attributes']
    except Exception as err:
        logger.warning(f'fetch_pill_demand_stats: {err}')
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return out
