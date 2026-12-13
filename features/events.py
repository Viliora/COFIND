"""Event penggunaan aplikasi (klik rute, buka detail toko, dll.) untuk analitik admin.

Hanya event dalam allow-list yang diterima, dengan batas panjang dan props primitif saja.
Tidak ada teks bebas atau data pribadi: pengguna dikenali lewat user_id (bila login) atau
anon_id acak yang dibuat browser.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from core.db import get_connection
from core.log import get_logger

logger = get_logger('events')

EVENT_NAMES = frozenset(
    {
        'app_open',
        'shop_view',
        'rec_detail_click',
        'rec_route_click',
        'directions_click',
        'maps_click',
        'login_prompt',
    }
)
MAX_EVENTS_PER_REQUEST = 20
MAX_PROP_KEYS = 8
MAX_PROPS_CHARS = 1024
_MAX_PLACE_ID = 128
_MAX_RUN_ID = 64
_MAX_PROP_KEY = 32
_MAX_PROP_STR = 64
_ANON_ID_RE = re.compile(r'^[A-Za-z0-9_-]{8,64}$')

_TABLE_READY = False


def ensure_app_events_table() -> bool:
    """Buat tabel app_events bila belum ada (idempoten), tanpa policy RLS."""
    global _TABLE_READY
    if _TABLE_READY:
        return True
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS app_events (
                id BIGSERIAL PRIMARY KEY,
                event_name TEXT NOT NULL,
                user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                anon_id TEXT,
                place_id TEXT,
                run_id TEXT,
                props TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        cursor.execute(
            'CREATE INDEX IF NOT EXISTS idx_app_events_name_time '
            'ON app_events (event_name, created_at)'
        )
        cursor.execute(
            'CREATE INDEX IF NOT EXISTS idx_app_events_place_time '
            'ON app_events (place_id, created_at)'
        )
        # Tanpa policy: akses lewat PostgREST/Supabase API ditolak; Flask memakai DATABASE_URL.
        cursor.execute('ALTER TABLE app_events ENABLE ROW LEVEL SECURITY')
        conn.commit()
        _TABLE_READY = True
        return True
    except Exception as err:
        logger.warning(f'ensure_app_events_table: {err}')
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def _short_text(value: Any, limit: int) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()[:limit]
    return text or None


def _clean_props(raw: Any) -> Optional[str]:
    """JSON ringkas dari props: kunci pendek, nilai bool/angka/string pendek saja."""
    if not isinstance(raw, dict):
        return None
    props: Dict[str, Any] = {}
    for key, value in raw.items():
        if len(props) >= MAX_PROP_KEYS:
            break
        if not isinstance(key, str) or not key or len(key) > _MAX_PROP_KEY:
            continue
        if isinstance(value, bool) or (
            isinstance(value, (int, float)) and value == value and abs(value) < 1e12
        ):
            props[key] = value
        elif isinstance(value, str):
            props[key] = value[:_MAX_PROP_STR]
    if not props:
        return None
    encoded = json.dumps(props, ensure_ascii=False, separators=(',', ':'))
    return encoded if len(encoded) <= MAX_PROPS_CHARS else None


def clean_event(raw: Any) -> Optional[Dict[str, Optional[str]]]:
    """Satu event dari klien -> baris siap simpan; None bila bukan event yang diizinkan."""
    if not isinstance(raw, dict):
        return None
    name = _short_text(raw.get('name'), 32)
    if name not in EVENT_NAMES:
        return None
    return {
        'event_name': name,
        'place_id': _short_text(raw.get('place_id'), _MAX_PLACE_ID),
        'run_id': _short_text(raw.get('run_id'), _MAX_RUN_ID),
        'props': _clean_props(raw.get('props')),
    }


def clean_events(raw_events: Any) -> List[Dict[str, Optional[str]]]:
    if not isinstance(raw_events, list):
        return []
    cleaned = []
    for raw in raw_events[:MAX_EVENTS_PER_REQUEST]:
        event = clean_event(raw)
        if event:
            cleaned.append(event)
    return cleaned


def clean_anon_id(raw: Any) -> Optional[str]:
    return raw if isinstance(raw, str) and _ANON_ID_RE.match(raw) else None


def record_events(
    events: List[Dict[str, Optional[str]]], *, user_id: Optional[int], anon_id: Optional[str]
) -> int:
    """Simpan event yang sudah dibersihkan; kembalikan jumlah yang tersimpan (0 bila gagal)."""
    if not events or not ensure_app_events_table():
        return 0
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        for event in events:
            cursor.execute(
                'INSERT INTO app_events (event_name, user_id, anon_id, place_id, run_id, props) '
                'VALUES (%s, %s, %s, %s, %s, %s)',
                (
                    event['event_name'],
                    user_id,
                    anon_id,
                    event['place_id'],
                    event['run_id'],
                    event['props'],
                ),
            )
        conn.commit()
        return len(events)
    except Exception as err:
        logger.warning(f'record_events gagal: {err}')
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return 0
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def count_events_since(hours: int = 24) -> Optional[int]:
    """Jumlah event dalam N jam terakhir; None bila tabel belum bisa dibaca."""
    if not ensure_app_events_table():
        return None
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        row = cursor.execute(
            "SELECT COUNT(*) FROM app_events WHERE created_at >= NOW() - (%s * INTERVAL '1 hour')",
            (max(1, int(hours)),),
        ).fetchone()
        return int(row[0]) if row else 0
    except Exception as err:
        logger.warning(f'count_events_since: {err}')
        return None
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass
