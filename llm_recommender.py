"""
Lapisan LLM untuk rekomendasi Cofind (summary, grounding).

Fase 3 produksi: urutan RRF + Response Curation (`response_curation.py`), bukan modul ini.

Env:
  COFIND_LLM_GROUNDING_CHECK        grounding kutipan summary (default: true)
  COFIND_CLAIM_VERIFIER             buang kalimat summary tanpa bukti kutipan (default: true)
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional, Sequence

try:  # opsional, sama seperti pemakaian di app.py
    import importlib

    _repair_json = importlib.import_module('json_repair').repair_json
except Exception:  # pragma: no cover
    _repair_json = None


# --------------------------------------------------------------------------
# Konfigurasi
# --------------------------------------------------------------------------


def _env_flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or '').strip().lower()
    if not raw:
        return default
    return raw in ('1', 'true', 'yes', 'on')


def _env_int(name: str, default: int, *, min_value: int, max_value: int) -> int:
    raw = (os.getenv(name) or '').strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(min_value, min(max_value, value))


def _env_float(name: str, default: float, *, min_value: float, max_value: float) -> float:
    raw = (os.getenv(name) or '').strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(min_value, min(max_value, value))


def grounding_check_enabled() -> bool:
    return _env_flag('COFIND_LLM_GROUNDING_CHECK', True)


def pipeline_config() -> Dict[str, object]:
    """Ringkasan flag pipeline untuk telemetry / endpoint status."""
    from response_curation import curation_pool_size

    return {
        'grounding_check': grounding_check_enabled(),
        'claim_verifier': _env_flag('COFIND_CLAIM_VERIFIER', True),
        'curation_pool': curation_pool_size(),
    }


# --------------------------------------------------------------------------
# Tahap D: grounding — semua klaim tekstual harus bisa dilacak ke review asli
# --------------------------------------------------------------------------

_PUNCT_RE = re.compile(r'[^0-9a-z\u00c0-\u024f\s]')
_ELLIPSIS_RE = re.compile(r'\.\.\.|\u2026')
_QUOTED_SPAN_RE = re.compile(r'"([^"\n]{8,})"|\u201c([^\u201d\n]{8,})\u201d')
_MIN_FRAGMENT_TOKENS = 3


def normalize_for_grounding(text: object) -> str:
    """Lowercase + buang tanda baca supaya perbandingan kutipan tahan beda format."""
    lowered = str(text or '').lower().replace('-', ' ')
    cleaned = _PUNCT_RE.sub(' ', lowered)
    return re.sub(r'\s+', ' ', cleaned).strip()


def shop_corpus_text(reviews: Sequence[dict]) -> str:
    """Gabungan teks review satu toko sebagai basis pengecekan grounding."""
    parts = []
    for review in reviews or []:
        if isinstance(review, dict):
            text = str(review.get('text') or review.get('review_text') or '').strip()
        else:
            text = str(review or '').strip()
        if text:
            parts.append(text)
    return ' '.join(parts)


def text_is_grounded(
    candidate: object, corpus_text: object, *, min_overlap_ratio: float = 0.7
) -> bool:
    """
    True bila `candidate` benar-benar berasal dari `corpus_text`.
    Kutipan yang dipotong ellipsis diperiksa per fragmen; fragmen terlalu pendek
    jatuh ke pengecekan rasio token supaya tidak menolak kutipan pendek yang sah.
    """
    raw = str(candidate or '').strip()
    corpus = normalize_for_grounding(corpus_text)
    if not raw or not corpus:
        return False

    checked = 0
    for fragment in _ELLIPSIS_RE.split(raw):
        normalized = normalize_for_grounding(fragment)
        if len(normalized.split()) < _MIN_FRAGMENT_TOKENS:
            continue
        checked += 1
        if normalized not in corpus:
            return False
    if checked:
        return True

    candidate_tokens = [t for t in normalize_for_grounding(raw).split() if len(t) > 1]
    if not candidate_tokens:
        return False
    corpus_tokens = set(corpus.split())
    hits = sum(1 for token in candidate_tokens if token in corpus_tokens)
    return (hits / len(candidate_tokens)) >= min_overlap_ratio


def extract_quoted_spans(text: object) -> List[str]:
    """Semua potongan di dalam tanda kutip (lurus maupun typografis)."""
    spans = []
    for straight, curly in _QUOTED_SPAN_RE.findall(str(text or '')):
        span = (straight or curly or '').strip()
        if span:
            spans.append(span)
    return spans


def ungrounded_quotes(text: object, corpus_text: object) -> List[str]:
    """Kutipan pada `text` yang tidak bisa ditemukan di korpus review."""
    corpus = normalize_for_grounding(corpus_text)
    if not corpus:
        return extract_quoted_spans(text)
    return [span for span in extract_quoted_spans(text) if not text_is_grounded(span, corpus)]


# --------------------------------------------------------------------------
# Parsing JSON output LLM
# --------------------------------------------------------------------------


def _extract_json_fragment(raw_text: object, *, expected: str) -> str:
    text = str(raw_text or '').strip()
    text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s*```$', '', text).strip()
    pattern = r'\[[\s\S]*\]' if expected == 'array' else r'\{[\s\S]*\}'
    match = re.search(pattern, text)
    return match.group(0).strip() if match else text


def _loads_json(raw_text: object, *, expected: str):
    """Parse JSON output LLM tanpa panggilan LLM tambahan."""
    fragment = _extract_json_fragment(raw_text, expected=expected)
    if not fragment:
        return None
    try:
        return json.loads(fragment)
    except Exception:
        pass
    if _repair_json is not None:
        try:
            return json.loads(str(_repair_json(fragment, skip_json_loads=True)))
        except Exception:
            return None
    return None


# --------------------------------------------------------------------------
# Konteks aktivitas (prompt summary)
# --------------------------------------------------------------------------


def format_activity_context_block(
    activity_pills: Sequence[str],
    *,
    pill_mapping: Optional[Dict[str, dict]] = None,
    pill_labels: Optional[Dict[str, str]] = None,
) -> str:
    """Blok definisi + batasan aktivitas untuk prompt summary."""
    mapping = pill_mapping or {}
    labels = pill_labels or {}
    lines = ['Kebutuhan Aktivitas Pengguna:']
    added = False
    for pill in activity_pills or []:
        spec = mapping.get(pill) or {}
        label = str(spec.get('label') or labels.get(pill) or pill).strip()
        definition = re.sub(r'\s+', ' ', str(spec.get('definition') or '')).strip()
        negative = re.sub(r'\s+', ' ', str(spec.get('negative_scope') or '')).strip()
        if definition:
            lines.append(f'- {label}: {definition}')
            if negative:
                lines.append(f'  Batasan (bukan tujuan): {negative}')
            added = True
        elif label:
            lines.append(f'- {label}')
            added = True
    if not added:
        return ''
    return '\n'.join(lines)
