"""Lookup verdict ABSA dari metadata DB — tanpa memuat model transformers."""

from __future__ import annotations

import os
from typing import Dict, List, Sequence, Tuple

from clause_aspect_sentiment_store import clause_text_hash, fetch_for_clauses
from pill_config import PILL_LABELS


def _env_flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or '').strip().lower()
    if not raw:
        return default
    return raw in ('1', 'true', 'yes', 'on')


def absa_runtime_enabled() -> bool:
    """True = boleh memuat model damasukma di proses ini (batch / warm script)."""
    return _env_flag('COFIND_ABSA_RUNTIME', False)


def absa_metadata_enabled() -> bool:
    """Gunakan tabel clause_aspect_sentiments di pipeline rekomendasi."""
    raw = (os.getenv('COFIND_ABSA_METADATA') or '').strip()
    if raw:
        return _env_flag('COFIND_ABSA_METADATA', True)
    from absa_sentiment import absa_enabled

    return absa_enabled() and not absa_runtime_enabled()


def aspect_keys_from_pills(pills: Sequence[str]) -> List[str]:
    out: List[str] = []
    for pill in pills or []:
        key = str(pill or '').strip()
        if key and key not in out:
            out.append(key)
    return out


def aspect_labels_for_keys(aspect_keys: Sequence[str]) -> List[str]:
    return [str(PILL_LABELS.get(k, k) or k).strip() for k in aspect_keys if k]


def aspect_keys_from_preference_line(preference_line: str) -> List[str]:
    """Cocokkan label preferensi user ke pill_id (fallback: semua pill jika kosong)."""
    line = str(preference_line or '').strip()
    if not line:
        return []
    parts = [p.strip().lower() for p in line.split(',') if p.strip()]
    label_to_key = {
        str(v or '').strip().lower(): k for k, v in PILL_LABELS.items()
    }
    keys: List[str] = []
    for part in parts:
        for label_lower, key in label_to_key.items():
            if not label_lower:
                continue
            if part == label_lower or part in label_lower or label_lower in part:
                if key not in keys:
                    keys.append(key)
    return keys


def _map_sentiment(value: str) -> str:
    text = str(value or '').strip().lower()
    if text.startswith('pos') or text == 'positive':
        return 'positif'
    if text.startswith('neg') or text == 'negative':
        return 'negatif'
    if text in ('positif', 'negatif', 'netral', 'neutral'):
        return 'netral' if text == 'neutral' else text
    return 'netral'


def _verdict_from_row(sentiment: str, confidence: float, *, min_conf: float) -> dict:
    sent = _map_sentiment(sentiment)
    if confidence < min_conf:
        return {'relevant': False, 'sentiment': 'netral', 'source': 'metadata'}
    if sent == 'negatif':
        return {'relevant': True, 'sentiment': 'negatif', 'source': 'metadata'}
    if sent == 'positif':
        return {'relevant': True, 'sentiment': 'positif', 'source': 'metadata'}
    return {'relevant': False, 'sentiment': 'netral', 'source': 'metadata'}


def classify_clauses_from_metadata(
    clauses: Sequence[str],
    *,
    aspect_keys: Sequence[str],
    min_confidence: float = 0.35,
) -> Tuple[Dict[str, dict], Dict[str, object]]:
    telemetry: Dict[str, object] = {
        'clauses': len(clauses),
        'from_metadata': 0,
        'metadata_miss': 0,
        'latency_ms': 0.0,
        'backend': 'absa_metadata',
    }
    verdicts: Dict[str, dict] = {}
    items = list(dict.fromkeys(str(c).strip() for c in clauses if str(c).strip()))
    keys = aspect_keys_from_pills(aspect_keys)
    if not items or not keys:
        return verdicts, telemetry

    import time

    started = time.perf_counter()
    rows = fetch_for_clauses(items, keys)
    for clause in items:
        ch = clause_text_hash(clause)
        best_neg = None
        best_pos = None
        hit = False
        for aspect_key in keys:
            row = rows.get((ch, aspect_key))
            if not row:
                continue
            hit = True
            verdict = _verdict_from_row(
                str(row.get('sentiment') or ''),
                float(row.get('confidence') or 0.0),
                min_conf=min_confidence,
            )
            if verdict.get('sentiment') == 'negatif':
                best_neg = verdict
                break
            if verdict.get('sentiment') == 'positif' and best_pos is None:
                best_pos = verdict
        if best_neg is not None:
            verdicts[clause] = best_neg
            telemetry['from_metadata'] = int(telemetry['from_metadata']) + 1
        elif best_pos is not None:
            verdicts[clause] = best_pos
            telemetry['from_metadata'] = int(telemetry['from_metadata']) + 1
        elif hit:
            verdicts[clause] = {'relevant': False, 'sentiment': 'netral', 'source': 'metadata'}
            telemetry['from_metadata'] = int(telemetry['from_metadata']) + 1
        else:
            telemetry['metadata_miss'] = int(telemetry['metadata_miss']) + 1

    telemetry['latency_ms'] = round((time.perf_counter() - started) * 1000, 1)
    return verdicts, telemetry