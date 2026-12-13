"""record_pipeline_run dan fetch_pipeline_dashboard_stats dengan koneksi palsu (tanpa DB)."""

from __future__ import annotations

import json

import core.telemetry as telemetry


class _Cursor:
    def __init__(self, conn):
        self.conn = conn
        self.description = None
        self._rows = []

    def execute(self, sql, params=()):
        self.conn.calls.append((' '.join(sql.split()), tuple(params)))
        self._rows = self.conn.respond(' '.join(sql.split()))
        return self

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, respond=lambda sql: []):
        self.calls = []
        self.respond = respond
        self.committed = False

    def cursor(self):
        return _Cursor(self)

    def commit(self):
        self.committed = True

    def close(self):
        pass


def _patch_conn(monkeypatch, conn):
    monkeypatch.setattr(telemetry, 'ensure_pipeline_runs_table', lambda: True)
    monkeypatch.setattr('features.auth.get_db_connection', lambda: conn)


def test_record_pipeline_run_stores_outcome_columns(monkeypatch):
    conn = _Conn()
    _patch_conn(monkeypatch, conn)
    telemetry.record_pipeline_run(
        run_id='r1',
        user_id=7,
        preferences_key='',
        status='blocked',
        delivered_count=0,
        stage_ms={'total_ms': 12.5},
        retrieval_telemetry={},
        snapshot={},
        token_usage={},
        input_mode='free_text',
        query_text='  ' + 'x' * 500,
        outcome_reason='guardrail:prompt_injection',
        delivered_place_ids=['a', '', 'b'],
    )
    sql, params = conn.calls[0]
    assert sql.count('%s') == len(params) == 19
    assert params[3] == 'blocked'
    assert params[15] == 'free_text'
    assert params[16] == 'x' * telemetry._QUERY_TEXT_MAX_CHARS
    assert params[17] == 'guardrail:prompt_injection'
    assert json.loads(params[18]) == ['a', 'b']
    assert conn.committed


def test_record_pipeline_run_leaves_optional_columns_null(monkeypatch):
    conn = _Conn()
    _patch_conn(monkeypatch, conn)
    telemetry.record_pipeline_run(
        run_id='r2',
        user_id=None,
        preferences_key='wfc',
        status='success',
        delivered_count=2,
        stage_ms={},
        retrieval_telemetry={},
        snapshot={},
        token_usage={},
    )
    params = conn.calls[0][1]
    assert params[15:18] == (None, None, None)
    assert params[18] == '[]'


def test_dashboard_stats_average_only_successful_runs(monkeypatch):
    def respond(sql):
        if 'GROUP BY status' in sql:
            return [
                {'status': 'success', 'cnt': 3},
                {'status': 'empty', 'cnt': 2},
                {'status': 'weird', 'cnt': 1},
            ]
        if 'AS day_key' in sql:
            return [{'day_key': '2026-12-12', 'cnt': 6, 'success_cnt': 3}]
        if 'snapshot_json' in sql:
            assert "status = 'success'" in sql
            return [
                {'snapshot_json': '{"hybrid_retrieval_ms": 100, "dense_pool": "ann"}'},
                {'snapshot_json': '{"hybrid_retrieval_ms": 200}'},
            ]
        assert "CASE WHEN status = 'success' THEN total_ms END" in sql
        return [
            {
                'runs_total': 6,
                'runs_success': 3,
                'avg_total_ms': 1500.0,
                'max_total_ms': 2500.0,
                'avg_clause_sentiment_ms': 10.0,
                'clause_applied_rate': 0.5,
                'avg_llm_tokens': 800.0,
                'max_llm_tokens': 1200,
                'avg_metadata_prior_applied': 1.0,
            }
        ]

    _patch_conn(monkeypatch, _Conn(respond))
    out = telemetry.fetch_pipeline_dashboard_stats(days=14)
    assert (out['runs_total'], out['runs_success']) == (6, 3)
    assert out['status_counts'] == {
        'success': 3,
        'empty': 2,
        'blocked': 0,
        'error': 0,
        'weird': 1,
    }
    assert out['daily_runs'] == [{'date': '2026-12-12', 'count': 6, 'success': 3}]
    assert out['avg_total_ms'] == 1500.0
    assert out['clause_applied_rate'] == 50.0
    assert out['avg_hybrid_retrieval_ms'] == 150.0
    assert out['ann_usage_rate'] == 50.0


def test_dashboard_stats_without_table_returns_defaults(monkeypatch):
    monkeypatch.setattr(telemetry, 'ensure_pipeline_runs_table', lambda: False)
    out = telemetry.fetch_pipeline_dashboard_stats()
    assert out['runs_total'] == 0
    assert out['status_counts'] == dict.fromkeys(telemetry.RUN_STATUSES, 0)
    assert out['daily_runs'] == []


def test_pill_demand_splits_served_and_unserved_per_pill(monkeypatch):
    from query.pills import FACILITY_ATTRIBUTE_PILLS, PILL_MAPPING

    activity = next(p for p in PILL_MAPPING if p not in FACILITY_ATTRIBUTE_PILLS)
    attribute = next(iter(sorted(FACILITY_ATTRIBUTE_PILLS & set(PILL_MAPPING))))

    def respond(sql):
        assert "input_mode IS NULL OR input_mode = 'pill'" in sql
        return [
            {'preferences_key': f'{activity}+{attribute}', 'status': 'success', 'cnt': 4},
            {'preferences_key': activity, 'status': 'empty', 'cnt': 1},
            {'preferences_key': 'pill_pensiun_xyz', 'status': 'success', 'cnt': 9},
        ]

    _patch_conn(monkeypatch, _Conn(respond))
    out = telemetry.fetch_pill_demand_stats(days=14)
    assert out['pill_runs'] == 5  # run dengan pill pensiun saja tidak dihitung
    [act] = out['activities']
    assert (act['pill'], act['total'], act['served'], act['not_served']) == (activity, 5, 4, 1)
    [attr] = out['attributes']
    assert (attr['pill'], attr['total'], attr['not_served']) == (attribute, 4, 0)
    assert act['label'] and attr['label']


def test_pill_demand_without_table_returns_empty(monkeypatch):
    monkeypatch.setattr(telemetry, 'ensure_pipeline_runs_table', lambda: False)
    assert telemetry.fetch_pill_demand_stats() == {
        'days': 0,
        'pill_runs': 0,
        'activities': [],
        'attributes': [],
    }
