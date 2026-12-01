"""Indeks bukti aktivitas per (place_id, pill) — dibangun offline, dibaca saat gerbang."""

from __future__ import annotations

import os
import threading
import time
from typing import Dict, FrozenSet, Optional, Sequence

from logging_config import get_logger

logger = get_logger("review_activity_index")

_TABLE = "review_activity_hits"

# Tabel cukup dipastikan sekali per proses (DDL + koneksi jarak jauh ~0,3 dtk per panggilan).
_table_ready = False
_table_lock = threading.Lock()

# Indeks dibangun offline, jadi aman di-cache singkat di memori: satu query untuk
# seluruh toko menggantikan satu koneksi per toko per request.
_index_cache: Optional[Dict[str, FrozenSet[str]]] = None
_index_cache_at = 0.0
_index_lock = threading.Lock()


def _cache_ttl_seconds() -> float:
    try:
        return max(0.0, float(os.getenv("COFIND_ACTIVITY_INDEX_TTL_SECONDS") or 60))
    except ValueError:
        return 60.0


def invalidate_index_cache() -> None:
    global _index_cache
    with _index_lock:
        _index_cache = None


def _load_index() -> Dict[str, FrozenSet[str]]:
    """{place_id: pill dengan skor > 0}; di-cache selama TTL. Gagal baca → {} (tidak di-cache)."""
    global _index_cache, _index_cache_at
    now = time.monotonic()
    with _index_lock:
        if _index_cache is not None and (now - _index_cache_at) < _cache_ttl_seconds():
            return _index_cache
    if not ensure_review_activity_index_table():
        return {}
    try:
        from db_backend import get_connection

        conn = get_connection()
        try:
            rows = conn.execute(
                f"SELECT DISTINCT place_id, pill FROM {_TABLE} WHERE score > 0"
            ).fetchall()
        finally:
            conn.close()
        grouped: Dict[str, set] = {}
        for row in rows:
            if row and row[0] and row[1]:
                grouped.setdefault(str(row[0]), set()).add(str(row[1]))
        loaded = {pid: frozenset(pills) for pid, pills in grouped.items()}
    except Exception as err:
        logger.warning(f"_load_index: {err}")
        return {}
    with _index_lock:
        _index_cache = loaded
        _index_cache_at = time.monotonic()
    return loaded


def index_enabled() -> bool:
    raw = (os.getenv("COFIND_REVIEW_ACTIVITY_INDEX") or "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def ensure_review_activity_index_table() -> bool:
    global _table_ready
    if _table_ready:
        return True
    with _table_lock:
        if _table_ready:
            return True
        ok = _create_table()
        _table_ready = ok
        return ok


def _create_table() -> bool:
    try:
        from db_backend import get_connection

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {_TABLE} (
                place_id TEXT NOT NULL,
                pill TEXT NOT NULL,
                review_id INTEGER,
                score REAL NOT NULL DEFAULT 0,
                updated_at TEXT DEFAULT (datetime('now')),
                PRIMARY KEY (place_id, pill, review_id)
            )
            """
        )
        cur.execute(
            f"CREATE INDEX IF NOT EXISTS idx_{_TABLE}_place_pill ON {_TABLE}(place_id, pill)"
        )
        conn.commit()
        conn.close()
        return True
    except Exception as err:
        logger.warning(f"ensure_review_activity_index_table: {err}")
        return False


def clear_index() -> None:
    if not ensure_review_activity_index_table():
        return
    from db_backend import get_connection

    conn = get_connection()
    conn.execute(f"DELETE FROM {_TABLE}")
    conn.commit()
    conn.close()
    invalidate_index_cache()


def upsert_hit(place_id: str, pill: str, review_id: Optional[int], score: float) -> None:
    from db_backend import get_connection

    pid = str(place_id or "").strip()
    pl = str(pill or "").strip()
    if not pid or not pl:
        return
    conn = get_connection()
    conn.execute(
        f"""
        INSERT INTO {_TABLE} (place_id, pill, review_id, score, updated_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        ON CONFLICT(place_id, pill, review_id) DO UPDATE SET
            score = excluded.score,
            updated_at = excluded.updated_at
        """,
        (pid, pl, review_id, float(score)),
    )
    conn.commit()
    conn.close()
    invalidate_index_cache()


def place_has_activity_pills(place_id: str, pills: Sequence[str]) -> bool:
    if not index_enabled():
        return False
    pid = str(place_id or "").strip()
    wanted = {str(p).strip() for p in (pills or []) if str(p or "").strip()}
    if not pid or not wanted:
        return False
    return bool(_load_index().get(pid, frozenset()) & wanted)


def indexed_pills_for_place(place_id: str) -> FrozenSet[str]:
    pid = str(place_id or "").strip()
    if not pid or not index_enabled():
        return frozenset()
    return _load_index().get(pid, frozenset())
