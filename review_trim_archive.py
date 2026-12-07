"""Arsip & restore ulasan google_places yang dibuang saat trim per bintang."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

ARCHIVE_VERSION = 1
GOOGLE_SOURCE = 'google_places'


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def serialize_review_row(row: dict[str, Any]) -> dict[str, Any]:
    """Baris reviews DB → dict aman JSON (tanpa embedding)."""
    out: dict[str, Any] = {}
    for key, val in (row or {}).items():
        if val is None:
            out[key] = None
        elif isinstance(val, (datetime, date, Decimal)):
            out[key] = _json_default(val)
        elif isinstance(val, (int, float, str, bool)):
            out[key] = val
        else:
            out[key] = str(val)
    return out


def write_trim_archive(
    path: str | Path,
    *,
    reviews: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> Path:
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'version': ARCHIVE_VERSION,
        'review_source': GOOGLE_SOURCE,
        'reviews': [serialize_review_row(r) for r in reviews],
        **metadata,
    }
    with dest.open('w', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, default=_json_default)
    return dest


def load_trim_archive(path: str | Path) -> dict[str, Any]:
    with Path(path).open('r', encoding='utf-8') as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError('Format arsip tidak valid')
    return data
