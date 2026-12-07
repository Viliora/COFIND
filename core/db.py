"""
Backend database: Supabase (PostgreSQL).
- DATABASE_URL (atau SUPABASE_DB_URL) wajib ter-set.
- Kode aplikasi menulis SQL bergaya SQLite (placeholder `?`), lalu diadaptasi
  ke sintaks Postgres oleh AdaptingCursor/AdaptingConnection di modul ini.
"""

from __future__ import annotations

import os
import re
import threading
import time
from typing import Any, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = (os.getenv('DATABASE_URL') or os.getenv('SUPABASE_DB_URL') or '').strip()

# Tabel yang memakai SERIAL id dan kode membaca cursor.lastrowid setelah INSERT biasa.
_INSERT_RETURNING_TABLES = frozenset(
    {
        'users',
        'favorites',
        'want_to_visit',
        'reviews',
        'coffee_shops',
        'review_reports',
        'recommendation_feedback',
        'preference_suggestions',
    }
)


def use_postgres() -> bool:
    return bool(DATABASE_URL)


def sql_user_flag_true(column: str) -> str:
    """Filter users where boolean flag is true (Postgres)."""
    return f'COALESCE({column}, false) = true'


def sql_user_flag_false(column: str) -> str:
    return f'COALESCE({column}, false) = false'


def _adapt_sql_postgres(sql: str) -> str:
    s = sql.replace('?', '%s')
    s = s.replace("datetime('now')", 'NOW()')
    s = s.replace('datetime("now")', 'NOW()')
    s = re.sub(r'COALESCE\(rr\.status,\s*"pending"\)', "COALESCE(rr.status, 'pending')", s)
    s = s.replace(', "")', ", ''")
    s = s.replace(', ""))', ", ''))")
    s = s.replace('LOWER(COALESCE(rr.status, "pending"))', "LOWER(COALESCE(rr.status, 'pending'))")

    return s


def _insert_table_for_returning(sql: str) -> Optional[str]:
    m = re.search(r'INSERT\s+INTO\s+(\w+)', sql, re.IGNORECASE | re.DOTALL)
    return m.group(1).lower() if m else None


def _needs_returning_id(original_sql: str, adapted_sql: str) -> bool:
    if 'INSERT OR' in original_sql.upper():
        return False
    if 'RETURNING' in adapted_sql.upper():
        return False
    table = _insert_table_for_returning(original_sql)
    return bool(table and table in _INSERT_RETURNING_TABLES)


def dict_from_row(cursor: Any, row: Any) -> Optional[dict]:
    if row is None:
        return None
    if isinstance(row, dict):
        return dict(row)
    try:
        return dict(row)
    except (TypeError, ValueError):
        pass
    desc = cursor.description
    if not desc:
        return None
    cols = [d[0] for d in desc]
    return dict(zip(cols, row))


class AdaptingCursor:
    def __init__(self, raw: Any):
        self._cur = raw
        self._last_insert_id: Optional[int] = None

    def execute(self, sql: str, params: Optional[tuple] = None):
        params = params or ()
        original = sql
        sql_adapted = _adapt_sql_postgres(sql)
        if _needs_returning_id(original, sql_adapted):
            sql_adapted = sql_adapted.rstrip().rstrip(';') + ' RETURNING id'
            self._cur.execute(sql_adapted, params)
            row = self._cur.fetchone()
            self._last_insert_id = int(row[0]) if row and row[0] is not None else None
        else:
            self._cur.execute(sql_adapted, params)
            self._last_insert_id = None
        return self

    def executemany(self, sql: str, seq_of_params):
        sql = _adapt_sql_postgres(sql)
        return self._cur.executemany(sql, seq_of_params)

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    @property
    def description(self):
        return self._cur.description

    @property
    def lastrowid(self):
        return self._last_insert_id

    def __getattr__(self, name: str):
        return getattr(self._cur, name)


# --------------------------------------------------------------------------
# Pool koneksi kecil (per proses)
# --------------------------------------------------------------------------
# Membuka koneksi baru ke Supabase pooler memakan ~0,3 dtk (TLS + auth). Satu request
# rekomendasi dulu membuka puluhan koneksi; sekarang `close()` mengembalikan koneksi ke
# pool dan `get_connection()` memakainya lagi. Pool dikosongkan di proses anak (fork)
# karena koneksi tidak boleh dibagi antarproses.
#   COFIND_DB_POOL_SIZE  jumlah koneksi idle maksimum (default 4; 0 = matikan pool)

_POOL_IDLE_MAX_SECONDS = 240.0  # lebih lama dari ini → buang (server bisa sudah menutupnya)
_POOL_PING_AFTER_SECONDS = 20.0  # idle lebih lama dari ini → cek hidup (SELECT 1) sebelum dipakai

_pool: List[Tuple[Any, float]] = []
_pool_lock = threading.Lock()
_pool_pid = os.getpid()


def _pool_size() -> int:
    try:
        return max(0, min(32, int(os.getenv('COFIND_DB_POOL_SIZE', '4') or '4')))
    except ValueError:
        return 4


def _discard(raw: Any) -> None:
    try:
        raw.close()
    except Exception:
        pass


def _pool_take() -> Optional[Any]:
    global _pool_pid
    if _pool_size() <= 0:
        return None
    pid = os.getpid()
    while True:
        with _pool_lock:
            if _pool_pid != pid:
                _pool.clear()  # koneksi milik proses induk: jangan dipakai / ditutup di sini
                _pool_pid = pid
            if not _pool:
                return None
            raw, idle_since = _pool.pop()
        age = time.monotonic() - idle_since
        if getattr(raw, 'closed', 1) or age > _POOL_IDLE_MAX_SECONDS:
            _discard(raw)
            continue
        if age > _POOL_PING_AFTER_SECONDS:
            try:
                cur = raw.cursor()
                cur.execute('SELECT 1')
                cur.close()
                raw.rollback()
            except Exception:
                _discard(raw)
                continue
        return raw


def _pool_give(raw: Any) -> None:
    if _pool_size() <= 0 or getattr(raw, 'closed', 1):
        _discard(raw)
        return
    try:
        raw.rollback()  # sama seperti close(): transaksi yang belum di-commit dibuang
    except Exception:
        _discard(raw)
        return
    with _pool_lock:
        if _pool_pid == os.getpid() and len(_pool) < _pool_size():
            _pool.append((raw, time.monotonic()))
            return
    _discard(raw)


class AdaptingConnection:
    def __init__(self, raw: Any):
        self._raw = raw

    def __enter__(self):
        self._raw.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb):
        return self._raw.__exit__(exc_type, exc, tb)

    def cursor(self, *args, **kwargs):
        return AdaptingCursor(self._raw.cursor(*args, **kwargs))

    def execute(self, sql, params=None):
        cur = self.cursor()
        cur.execute(sql, params or ())
        return cur

    def commit(self):
        return self._raw.commit()

    def rollback(self):
        return self._raw.rollback()

    def close(self):
        raw, self._raw = self._raw, None
        if raw is not None:
            _pool_give(raw)

    @property
    def row_factory(self):
        return getattr(self._raw, 'row_factory', None)

    @row_factory.setter
    def row_factory(self, value):
        if hasattr(self._raw, 'row_factory'):
            self._raw.row_factory = value


def _connect_max_attempts() -> int:
    try:
        return max(1, min(12, int(os.getenv('COFIND_DB_CONNECT_RETRIES', '6') or '6')))
    except ValueError:
        return 6


def _is_transient_db_error(message: str) -> bool:
    msg = (message or '').lower()
    return any(
        s in msg
        for s in (
            'could not translate host name',
            'name or service not known',
            'temporary failure in name resolution',
            'could not connect to server',
            'timeout expired',
            'connection timed out',
            'network is unreachable',
        )
    )


def get_connection() -> AdaptingConnection:
    import time

    import psycopg2
    from psycopg2 import OperationalError

    if not DATABASE_URL:
        raise RuntimeError(
            'DATABASE_URL (atau SUPABASE_DB_URL) wajib untuk backend Postgres/Supabase.'
        )

    # Transient DNS / network blips (umum pada Supabase pooler saat Wi‑Fi/VPN belum stabil).
    attempts = _connect_max_attempts()
    last_err: Optional[BaseException] = None
    pooled = _pool_take()
    if pooled is not None:
        return AdaptingConnection(pooled)

    for attempt in range(attempts):
        try:
            raw = psycopg2.connect(DATABASE_URL, connect_timeout=15)
            return AdaptingConnection(raw)
        except OperationalError as e:
            last_err = e
            if not _is_transient_db_error(str(e)) or attempt >= attempts - 1:
                raise
            time.sleep(min(10.0, 1.0 * (2**attempt)))
    raise last_err  # pragma: no cover
