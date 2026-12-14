"""Perbaikan vektor otomatis (retrieval/embedding_store.py) dan tugas Celery embed_review_task."""

from __future__ import annotations

import pytest

from retrieval import embedding_store as es

MODEL = 'model-aktif'
TEXT_OK = 'Tempatnya nyaman dan wifi kencang sekali.'


def _hash(text: str) -> str:
    return es.source_text_hash(es.canonical_embedding_text(text))


@pytest.fixture
def states(monkeypatch):
    rows: list = []
    monkeypatch.setattr(es, '_fetch_review_vector_states', lambda: rows)
    monkeypatch.setattr(es, 'model_name', lambda: MODEL)
    return rows


def test_find_reviews_needing_embedding_detects_missing_stale_and_sentence_gaps(states):
    good = (_hash(TEXT_OK), MODEL)
    states.extend(
        [
            (1, TEXT_OK, good, good),  # lengkap
            (2, TEXT_OK, (None, None), (None, None)),  # belum ada vektor sama sekali
            (3, TEXT_OK, ('hash-lama', MODEL), good),  # teks berubah, vektor ulasan basi
            (4, TEXT_OK, good, (None, None)),  # vektor kalimat hilang
            (5, TEXT_OK, good, (_hash(TEXT_OK), 'model-lama')),  # model kalimat lama
            (6, TEXT_OK, good, ('mixed', MODEL)),  # potongan setengah tertulis
            (7, TEXT_OK, good, None),  # COFIND_DENSE_CHUNKS mati
        ]
    )
    ids = [rid for rid, _ in es.find_reviews_needing_embedding()]
    assert ids == [2, 3, 4, 5, 6]
    assert [rid for rid, _ in es.find_reviews_needing_embedding(limit=2)] == [2, 3]


class _FakeCursor:
    def __init__(self, lock_ok: bool, log: list):
        self._lock_ok = lock_ok
        self._log = log
        self._last = None

    def execute(self, sql, params=None):
        self._log.append(sql)
        self._last = sql

    def fetchone(self):
        return (self._lock_ok,) if 'try_advisory_lock' in (self._last or '') else None


class _FakeConn:
    def __init__(self, lock_ok: bool, log: list):
        self._cur = _FakeCursor(lock_ok, log)

    def cursor(self):
        return self._cur

    def commit(self):
        pass

    def close(self):
        pass


def _setup_repair(monkeypatch, *, lock_ok=True, targets=(), upsert=lambda rid, text: True):
    log: list = []
    monkeypatch.setenv('COFIND_EMBEDDING_STORE', 'pgvector')
    monkeypatch.delenv('COFIND_DEFER_REVIEW_EMBEDDING', raising=False)
    monkeypatch.setattr(es, 'get_connection', lambda: _FakeConn(lock_ok, log))
    monkeypatch.setattr(es, 'find_reviews_needing_embedding', lambda limit=None: list(targets))
    calls: list = []

    def _upsert(rid, text):
        calls.append(rid)
        return upsert(rid, text)

    monkeypatch.setattr(es, 'upsert_review_embedding', _upsert)
    return log, calls


def test_repair_rebuilds_targets_and_releases_lock(monkeypatch):
    log, calls = _setup_repair(
        monkeypatch,
        targets=[(2, TEXT_OK), (3, TEXT_OK)],
        upsert=lambda rid, text: rid == 2,
    )
    result = es.repair_missing_embeddings()
    assert result == {'status': 'done', 'found': 2, 'repaired': 1, 'failed': 1}
    assert calls == [2, 3]
    assert any('pg_advisory_unlock' in sql for sql in log)


def test_repair_skips_when_other_process_holds_lock(monkeypatch):
    _, calls = _setup_repair(monkeypatch, lock_ok=False, targets=[(2, TEXT_OK)])
    assert es.repair_missing_embeddings()['reason'] == 'locked_by_other_process'
    assert calls == []


def test_repair_survives_exception_and_still_unlocks(monkeypatch):
    def _boom(rid, text):
        raise RuntimeError('API embedding mati')

    log, _ = _setup_repair(monkeypatch, targets=[(2, TEXT_OK)], upsert=_boom)
    assert es.repair_missing_embeddings()['failed'] == 1
    assert any('pg_advisory_unlock' in sql for sql in log)


def test_repair_loop_disabled_by_interval_zero(monkeypatch):
    monkeypatch.setenv('COFIND_EMBEDDING_STORE', 'pgvector')
    monkeypatch.setenv('COFIND_EMBEDDING_REPAIR_INTERVAL_SECONDS', '0')
    assert es.start_embedding_repair_loop() is False


# --- Tugas Celery -------------------------------------------------------------------------


class _TaskConn:
    def __init__(self, text):
        self._text = text

    def cursor(self):
        return self

    def execute(self, sql, params=None):
        pass

    def fetchone(self):
        return None if self._text is None else (self._text,)

    def close(self):
        pass


def _setup_task(monkeypatch, text, upsert_result=True):
    import core.db

    monkeypatch.setenv('COFIND_EMBEDDING_STORE', 'pgvector')
    monkeypatch.setattr(core.db, 'get_connection', lambda: _TaskConn(text))
    calls = {'upsert': 0, 'delete': 0}

    def _upsert(rid, t):
        calls['upsert'] += 1
        return upsert_result

    def _delete(rid):
        calls['delete'] += 1

    monkeypatch.setattr(es, 'upsert_review_embedding', _upsert)
    monkeypatch.setattr(es, 'delete_review_embedding', _delete)
    from tasks import embed_review_task

    return embed_review_task, calls


def test_task_embeds_review(monkeypatch):
    task, calls = _setup_task(monkeypatch, TEXT_OK)
    assert task.apply(args=[7]).get()['status'] == 'success'
    assert calls['upsert'] == 1


def test_task_retries_then_gives_up(monkeypatch):
    task, calls = _setup_task(monkeypatch, TEXT_OK, upsert_result=False)
    result = task.apply(args=[7]).get()
    assert result['status'] == 'error'
    assert calls['upsert'] == 1 + task.max_retries


def test_task_deletes_vectors_of_emptied_review(monkeypatch):
    task, calls = _setup_task(monkeypatch, '   ')
    assert task.apply(args=[7]).get()['status'] == 'deleted'
    assert calls == {'upsert': 0, 'delete': 1}


def test_task_skips_missing_review(monkeypatch):
    task, calls = _setup_task(monkeypatch, None)
    assert task.apply(args=[7]).get()['status'] == 'skipped'
    assert calls['upsert'] == 0
