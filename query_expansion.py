"""
Query expansion BM25: sinonim, slang, singkatan, dan ejaan informal hasil LLM.

Sumber expansion:
  - Pill: data/lexicon/query_expansion.json (`expansion_groups` per pill: standard 1,
    typo 1-2, english 1-2, local 1 → max 5 frasa), offline + kurasi manual.
    Legacy `expansions` flat masih dibaca. Terpisah dari `review_keywords`.
  - Free text: field `keyword_expansions` pada respons intent LLM (free_text_intent.py),
    jadi tidak ada panggilan LLM tambahan per request.

Expansion masuk lane sparse: bobot lebih rendah di BM25 memory; di Postgres FTS
digabung OR pada tsquery (build_fts_tsquery). Dense tidak berubah.

Env:
  COFIND_QUERY_EXPANSION            aktifkan query expansion (default: false)
  COFIND_QUERY_EXPANSION_WEIGHT     bobot skor BM25 expansion vs query asli (default: 0.5)
  COFIND_QUERY_EXPANSION_MAX_TERMS   batas total token expansion per query (default: 25)
  COFIND_QUERY_EXPANSION_PER_PILL    maks frasa per pill (default: 5; slot: 1+1+2+1)
  COFIND_QUERY_EXPANSION_PATH        path JSON (default: data/lexicon/query_expansion.json)

Runtime: setelah baca JSON sekali, frasa per pill disimpan di `_PILL_EXPANSION_PHRASES_RAM`
(dict pill_id → tuple[str, …], ~5 string) untuk lookup O(1) sebelum RRF. Panggil
`warm_query_expansion_cache()` di startup.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

from logging_config import get_logger

logger = get_logger('recommend')

ROOT = Path(__file__).resolve().parent
DEFAULT_QUERY_EXPANSION_PATH = ROOT / 'data' / 'lexicon' / 'query_expansion.json'
_MIN_TOKEN_CHARS = 3
_EXPANSION_GROUP_ORDER = ('standard', 'typo', 'english', 'local')
_EXPANSION_GROUP_LIMITS: Dict[str, int] = {
    'standard': 1,
    'typo': 2,
    'english': 2,
    'local': 1,
}

# Hash map RAM: pill_id → tuple frasa pendek (rata-rata ≤5). Dibangun sekali dari JSON.
_PILL_EXPANSION_PHRASES_RAM: Dict[str, Tuple[str, ...]] = {}


def _env_flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or '').strip().lower()
    if not raw:
        return default
    return raw in ('1', 'true', 'yes', 'on')


def query_expansion_enabled() -> bool:
    return _env_flag('COFIND_QUERY_EXPANSION', False)


def query_expansion_weight() -> float:
    raw = (os.getenv('COFIND_QUERY_EXPANSION_WEIGHT') or '').strip()
    try:
        value = float(raw) if raw else 0.5
    except ValueError:
        value = 0.5
    return max(0.0, min(1.0, value))


def query_expansion_max_terms() -> int:
    raw = (os.getenv('COFIND_QUERY_EXPANSION_MAX_TERMS') or '').strip()
    try:
        value = int(raw) if raw else 25
    except ValueError:
        value = 25
    return max(1, min(40, value))


def query_expansion_per_pill() -> int:
    raw = (os.getenv('COFIND_QUERY_EXPANSION_PER_PILL') or '').strip()
    try:
        value = int(raw) if raw else 5
    except ValueError:
        value = 5
    return max(0, min(10, value))


def expansion_group_limits() -> Dict[str, int]:
    return dict(_EXPANSION_GROUP_LIMITS)


def _phrases_from_expansion_groups(groups: object) -> List[str]:
    """Urutan: standard → typo → english → local (batas per grup di _EXPANSION_GROUP_LIMITS)."""
    if not isinstance(groups, dict):
        return []
    phrases: List[str] = []
    for key in _EXPANSION_GROUP_ORDER:
        cap = _EXPANSION_GROUP_LIMITS.get(key, 2)
        items = groups.get(key) or []
        if not isinstance(items, list):
            continue
        added = 0
        for term in items:
            if added >= cap:
                break
            text = str(term or '').strip()
            if text:
                phrases.append(text)
                added += 1
    return phrases


def _phrases_for_pill_spec(spec: dict) -> List[str]:
    groups = spec.get('expansion_groups')
    if isinstance(groups, dict):
        return _phrases_from_expansion_groups(groups)
    return [
        str(t).strip() for t in (spec.get('expansions') or []) if str(t or '').strip()
    ]


def _rebuild_pill_phrases_ram(data: Dict[str, Any]) -> None:
    global _PILL_EXPANSION_PHRASES_RAM
    limit = query_expansion_per_pill()
    pills = data.get('pills') or {}
    ram: Dict[str, Tuple[str, ...]] = {}
    if isinstance(pills, dict):
        for pill_id, spec in pills.items():
            if not isinstance(spec, dict):
                continue
            key = str(pill_id or '').strip()
            if not key:
                continue
            phrases = _phrases_for_pill_spec(spec)
            if limit > 0:
                phrases = phrases[:limit]
            if phrases:
                ram[key] = tuple(phrases)
    _PILL_EXPANSION_PHRASES_RAM = ram


def query_expansion_path() -> Path:
    raw = (os.getenv('COFIND_QUERY_EXPANSION_PATH') or '').strip()
    return Path(raw) if raw else DEFAULT_QUERY_EXPANSION_PATH


@lru_cache(maxsize=1)
def _load_query_expansion_file(path_str: str) -> Dict[str, Any]:
    path = Path(path_str)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception as err:
        logger.warning(f"query_expansion.json tidak valid ({path}): {str(err)[:160]}")
        return {}
    data = data if isinstance(data, dict) else {}
    _rebuild_pill_phrases_ram(data)
    return data


def load_query_expansion() -> Dict[str, Any]:
    return _load_query_expansion_file(str(query_expansion_path()))


def reload_query_expansion_cache() -> None:
    _load_query_expansion_file.cache_clear()
    global _PILL_EXPANSION_PHRASES_RAM
    _PILL_EXPANSION_PHRASES_RAM = {}
    load_query_expansion()


def warm_query_expansion_cache() -> int:
    """Muat JSON (sekali) dan isi hash map sinonim per pill di RAM; aman dipanggil berulang."""
    if not _PILL_EXPANSION_PHRASES_RAM:
        load_query_expansion()
    return len(_PILL_EXPANSION_PHRASES_RAM)


def pill_expansion_phrases_ram() -> Dict[str, Tuple[str, ...]]:
    """Salinan read-only referensi map RAM (untuk inspeksi/tests)."""
    warm_query_expansion_cache()
    return dict(_PILL_EXPANSION_PHRASES_RAM)


def lookup_pill_expansion_phrases(pill_id: str) -> Tuple[str, ...]:
    """Lookup O(1) daftar frasa sinonim (~5 string) untuk satu pill."""
    key = str(pill_id or '').strip()
    if not key:
        return ()
    warm_query_expansion_cache()
    return _PILL_EXPANSION_PHRASES_RAM.get(key, ())


def expansion_stop_terms() -> FrozenSet[str]:
    """Stop term JSON + stop generik leksikon aktivitas (token terlalu umum untuk BM25)."""
    from activity_lexicon import generic_activity_stop

    g = load_query_expansion().get('global') or {}
    own = frozenset(str(t).strip().lower() for t in (g.get('stop_terms') or []) if str(t or '').strip())
    try:
        generic = generic_activity_stop()
    except Exception:
        generic = frozenset()
    return own | generic


def _tokenize(text: str) -> List[str]:
    from hybrid_retrieval import tokenize_for_match

    return tokenize_for_match(text)


def sanitize_expansion_terms(
    terms: Iterable[object],
    *,
    original_tokens: Sequence[str],
) -> List[str]:
    """
    Frasa expansion LLM → token BM25 bersih: dinormalisasi slang yang sama dengan korpus,
    tanpa stop term, token pendek, duplikat, atau token yang sudah ada di query asli.
    """
    stops = expansion_stop_terms()
    original = set()
    for tok in original_tokens or []:
        original.update(_tokenize(str(tok or '')) or [str(tok or '').lower()])
    limit = query_expansion_max_terms()
    out: List[str] = []
    seen = set()
    for term in terms or []:
        for tok in _tokenize(str(term or '')):
            if len(tok) < _MIN_TOKEN_CHARS or tok in stops or tok in original or tok in seen:
                continue
            seen.add(tok)
            out.append(tok)
            if len(out) >= limit:
                return out
    return out


def pill_expansion_phrases(pill: str) -> List[str]:
    return list(lookup_pill_expansion_phrases(pill))


def pill_query_expansion_tokens(
    pills: Sequence[str],
    *,
    original_tokens: Sequence[str],
) -> List[str]:
    if not query_expansion_enabled():
        return []
    phrases: List[str] = []
    for pill in pills or []:
        phrases.extend(pill_expansion_phrases(str(pill or '')))
    return sanitize_expansion_terms(phrases, original_tokens=original_tokens)


def free_text_expansion_tokens(
    intent_result: Optional[dict],
    *,
    original_tokens: Sequence[str],
) -> List[str]:
    if not query_expansion_enabled():
        return []
    terms = (intent_result or {}).get('keyword_expansions') or []
    return sanitize_expansion_terms(terms, original_tokens=original_tokens)
