"""
Orchestrator NLU kueri free-text non-harfiah.

Lapisan deterministik sebelum/sesudah extract_search_intent:
  - vibe / suasana subjektif
  - persona → fasilitas penunjang
  - hiperbola kualitas → fokus menu + bias rating
  - dialek hiper-lokal (Pontianak) via pontianak_dialect_hits

Tidak pernah raise; output selalu aman untuk hybrid retrieval.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

from core.config import env_flag as _env_flag
from core.log import get_logger
from preprocessing.normalize import (
    normalize_text_with_slang,
    pontianak_dialect_hits,
    query_words_with_negation,
    tokenize_normalized,
)

logger = get_logger('query_orchestrator')

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # root repo
_RULES_PATH = os.path.join(_ROOT, 'data', 'query_interpretation_rules.json')

PATTERN_VIBE = 'vibe_subjective'
PATTERN_PERSONA = 'persona_activity'
PATTERN_HYPERBOLE = 'hyperbole_quality'
PATTERN_DIALECT = 'hyperlocal_dialect'


@dataclass(frozen=True)
class QueryInterpretation:
    patterns: Tuple[str, ...] = ()
    keywords: Tuple[str, ...] = ()
    keyword_expansions: Tuple[str, ...] = ()
    dense_query: str = ''
    suppress_literal_tokens: frozenset[str] = frozenset()
    attribute_pill_hints: Tuple[str, ...] = ()
    activity_pill_hints: Tuple[str, ...] = ()
    min_google_rating: Optional[float] = None


@dataclass(frozen=True)
class OrchestratedFreeText:
    keywords: List[str]
    keyword_expansions: List[str]
    dense_query: str
    patterns: Tuple[str, ...]
    attribute_pill_hints: Tuple[str, ...]
    activity_pill_hints: Tuple[str, ...]
    min_google_rating: Optional[float]
    suppress_literal_tokens: frozenset[str]
    telemetry: Dict[str, object] = field(default_factory=dict)
    intent: Dict[str, object] = field(default_factory=dict)


def query_orchestrator_enabled() -> bool:
    return _env_flag('COFIND_QUERY_ORCHESTRATOR', True)


@lru_cache(maxsize=1)
def _load_rules() -> dict:
    if not os.path.exists(_RULES_PATH):
        logger.warning(f'Rules orchestrator tidak ditemukan: {_RULES_PATH}')
        return {}
    try:
        with open(_RULES_PATH, 'r', encoding='utf-8') as handle:
            payload = json.load(handle)
        return payload if isinstance(payload, dict) else {}
    except Exception as err:
        logger.warning(f'Gagal load rules orchestrator: {err}')
        return {}


def _norm_query(text: str) -> str:
    return normalize_text_with_slang(str(text or '').strip())


@dataclass(frozen=True)
class _QueryView:
    """Kueri ternormalisasi + offset awal kata yang berada dalam lingkup negasi."""

    text: str
    negated_starts: frozenset = frozenset()


def _query_view(raw: str) -> _QueryView:
    words = query_words_with_negation(str(raw or '').strip())
    starts = set()
    offset = 0
    for word, negated in words:
        if negated:
            starts.add(offset)
        offset += len(word) + 1
    return _QueryView(text=' '.join(w for w, _ in words), negated_starts=frozenset(starts))


@lru_cache(maxsize=1024)
def _needle_forms(needle: str) -> Tuple[str, ...]:
    """Pemicu aturan dinormalisasi seperti kueri ("enak banget" -> "enak sangat")."""
    raw = str(needle or '').strip().lower()
    if not raw:
        return ()
    return tuple(dict.fromkeys(n for n in (raw, _norm_query(raw).lower()) if n))


def _contains_any(query: _QueryView, needles: Sequence[str]) -> bool:
    """Ada pemicu yang muncul TANPA dinegasi ("ga mau asap rokok" tidak memicu perokok)."""
    for needle in needles or []:
        for form in _needle_forms(str(needle or '')):
            for match in re.finditer(rf'(?<![0-9a-z]){re.escape(form)}(?![0-9a-z])', query.text):
                if match.start() not in query.negated_starts:
                    return True
    return False


def _dedupe_preserve(items: Sequence[str], *, limit: int = 12) -> Tuple[str, ...]:
    out: List[str] = []
    seen = set()
    for item in items or []:
        token = str(item or '').strip()
        if not token:
            continue
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(token)
        if len(out) >= limit:
            break
    return tuple(out)


def interpret_nonliteral_query(raw: str) -> QueryInterpretation:
    rules = _load_rules()
    query = _query_view(raw)
    normalized = query.text
    patterns: List[str] = []
    keywords: List[str] = []
    expansions: List[str] = []
    suppress: set[str] = set()
    attr_hints: List[str] = []
    act_hints: List[str] = []
    dense_parts: List[str] = []
    min_rating: Optional[float] = None

    dialect_hits = pontianak_dialect_hits(raw)
    if dialect_hits >= 1:
        patterns.append(PATTERN_DIALECT)

    vibe = rules.get('vibe_subjective') or {}
    if isinstance(vibe, dict) and _contains_any(query, vibe.get('trigger_any') or []):
        patterns.append(PATTERN_VIBE)
        keywords.extend(vibe.get('keywords') or [])
        expansions.extend(vibe.get('expansions') or [])
        suppress.update(str(t).lower() for t in (vibe.get('suppress_tokens') or []))
        attr_hints.extend(vibe.get('attribute_pill_hints') or [])
        act_hints.extend(vibe.get('activity_pill_hints') or [])
        dense_parts.append(str(vibe.get('dense_query') or '').strip())

    personas = rules.get('persona_activity') or []
    if isinstance(personas, list):
        for row in personas:
            if not isinstance(row, dict):
                continue
            if not _contains_any(query, row.get('match_any') or []):
                continue
            patterns.append(PATTERN_PERSONA)
            keywords.extend(row.get('keywords') or [])
            expansions.extend(row.get('expansions') or [])
            attr_hints.extend(row.get('attribute_pill_hints') or [])
            act_hints.extend(row.get('activity_pill_hints') or [])
            dq = str(row.get('dense_query') or '').strip()
            if dq:
                dense_parts.append(dq)

    hyper = rules.get('hyperbole_quality') or {}
    if isinstance(hyper, dict) and _contains_any(query, hyper.get('trigger_any') or []):
        patterns.append(PATTERN_HYPERBOLE)
        suppress.update(str(t).lower() for t in (hyper.get('suppress_tokens') or []))
        try:
            mr = hyper.get('min_google_rating')
            if mr is not None:
                min_rating = float(mr)
        except (TypeError, ValueError):
            pass
        menu_matched = False
        for menu_row in hyper.get('menu_focus') or []:
            if not isinstance(menu_row, dict):
                continue
            if not _contains_any(query, menu_row.get('match_any') or []):
                continue
            menu_matched = True
            keywords.extend(menu_row.get('keywords') or [])
            expansions.extend(menu_row.get('expansions') or [])
            dense_parts.append(str(menu_row.get('dense_query') or '').strip())
        if not menu_matched:
            keywords.extend(hyper.get('default_keywords') or [])
            expansions.extend(hyper.get('default_expansions') or [])
            dense_parts.append(str(hyper.get('default_dense_query') or '').strip())

    dense_query = ' '.join(p for p in dense_parts if p).strip()
    if not dense_query and patterns:
        dense_query = normalized

    return QueryInterpretation(
        patterns=tuple(dict.fromkeys(patterns)),
        keywords=_dedupe_preserve(keywords, limit=8),
        keyword_expansions=_dedupe_preserve(expansions, limit=10),
        dense_query=dense_query,
        suppress_literal_tokens=frozenset(suppress),
        attribute_pill_hints=_dedupe_preserve(attr_hints, limit=8),
        activity_pill_hints=_dedupe_preserve(act_hints, limit=6),
        min_google_rating=min_rating,
    )


def merge_intent_with_interpretation(
    intent: Dict[str, object],
    interpretation: QueryInterpretation,
    *,
    raw_query: str = '',
) -> Dict[str, object]:
    intent = dict(intent or {})
    if not interpretation.patterns:
        return intent

    sup = interpretation.suppress_literal_tokens
    llm_kw = [
        str(k).strip()
        for k in (intent.get('keywords') or [])
        if str(k or '').strip() and str(k).lower() not in sup
    ]
    llm_exp = [
        str(k).strip() for k in (intent.get('keyword_expansions') or []) if str(k or '').strip()
    ]
    rule_kw = list(interpretation.keywords)
    rule_exp = list(interpretation.keyword_expansions)
    # Intent LLM sukses = kata kunci sudah parafrase niat user (typo, slang, dialek, negasi).
    # Kata kunci aturan hanya inferensi (mis. nugas -> wifi, colokan): bila dijadikan inti
    # (AND di lajur sparse) ia menambah syarat yang tidak diucapkan user, jadi turun ke
    # ekspansi (OR). Tanpa LLM (fallback), aturan tetap memimpin seperti semula.
    llm_trusted = str((intent.get('telemetry') or {}).get('backend') or '') == 'llm'
    if llm_trusted and llm_kw:
        merged_kw = _dedupe_preserve(llm_kw, limit=8)
        exp_sources = rule_kw + llm_exp + rule_exp
    else:
        merged_kw = _dedupe_preserve(rule_kw + llm_kw, limit=8)
        exp_sources = rule_exp + llm_exp
    if not merged_kw and raw_query:
        merged_kw = _dedupe_preserve(tokenize_normalized(raw_query), limit=8)
    core_keys = {k.lower() for k in merged_kw}
    merged_exp = _dedupe_preserve(
        [e for e in exp_sources if str(e or '').strip().lower() not in core_keys],
        limit=12,
    )

    dense = str(intent.get('dense_query') or '').strip()
    normalized_raw = _norm_query(raw_query) if raw_query else ''
    rule_dense = interpretation.dense_query
    if rule_dense and dense and rule_dense == normalized_raw:
        # Fallback "teks ternormalisasi" (mis. pola dialek saja) tidak menambah makna saat
        # LLM sudah memparafrasekan, dan kamus slang bisa salah ("ade" -> "adik").
        rule_dense = ''
    if rule_dense:
        if not dense or dense.lower() == normalized_raw:
            dense = rule_dense
        elif llm_trusted:
            dense = f'{dense} {rule_dense}'.strip()[:240]
        else:
            dense = f'{rule_dense} {dense}'.strip()[:240]

    out = dict(intent)
    out['keywords'] = list(merged_kw)
    out['keyword_expansions'] = list(merged_exp)
    out['dense_query'] = dense or interpretation.dense_query or raw_query
    hints = list(interpretation.attribute_pill_hints)
    existing = out.get('matched_attribute_pills') or []
    if isinstance(existing, list):
        for pid in existing:
            s = str(pid or '').strip()
            if s and s not in hints:
                hints.append(s)
    out['matched_attribute_pills'] = hints[:8]
    if interpretation.activity_pill_hints and not out.get('matched_pill'):
        out['matched_pill'] = interpretation.activity_pill_hints[0]
    telem = dict(intent.get('telemetry') or {})
    telem['query_orchestrator_patterns'] = list(interpretation.patterns)
    telem['query_orchestrator_suppress'] = sorted(sup)
    if interpretation.min_google_rating is not None:
        telem['min_google_rating_hint'] = interpretation.min_google_rating
    out['telemetry'] = telem
    return out


def orchestrate_free_text_search(
    raw: str,
    intent: Optional[Dict[str, object]],
) -> OrchestratedFreeText:
    raw = str(raw or '').strip()
    if not query_orchestrator_enabled():
        base = dict(intent or {})
        return OrchestratedFreeText(
            keywords=list(base.get('keywords') or []),
            keyword_expansions=list(base.get('keyword_expansions') or []),
            dense_query=str(base.get('dense_query') or raw),
            patterns=(),
            attribute_pill_hints=(),
            activity_pill_hints=(),
            min_google_rating=None,
            suppress_literal_tokens=frozenset(),
            telemetry=dict(base.get('telemetry') or {}),
            intent=base,
        )

    interpretation = interpret_nonliteral_query(raw)
    if intent is None:
        intent = {
            'keywords': tokenize_normalized(raw)[:8],
            'keyword_expansions': [],
            'dense_query': raw,
            'telemetry': {'backend': 'orchestrator_only'},
        }
    merged = merge_intent_with_interpretation(intent, interpretation, raw_query=raw)

    return OrchestratedFreeText(
        keywords=list(merged.get('keywords') or []),
        keyword_expansions=list(merged.get('keyword_expansions') or []),
        dense_query=str(merged.get('dense_query') or raw),
        patterns=interpretation.patterns,
        attribute_pill_hints=interpretation.attribute_pill_hints,
        activity_pill_hints=interpretation.activity_pill_hints,
        min_google_rating=interpretation.min_google_rating,
        suppress_literal_tokens=interpretation.suppress_literal_tokens,
        telemetry=dict(merged.get('telemetry') or {}),
        intent=merged,
    )


def quality_by_place_for_orchestration(
    profiles: Sequence[dict],
    orchestrated: OrchestratedFreeText,
) -> Dict[str, Optional[float]]:
    """
    Bias kualitas RRF bila hiperbola meminta rating tinggi.
    Return kosong jika tidak ada constraint rating.
    """
    min_r = orchestrated.min_google_rating
    if min_r is None:
        return {}
    out: Dict[str, Optional[float]] = {}
    for profile in profiles or []:
        pid = str((profile or {}).get('place_id') or '').strip()
        if not pid:
            continue
        try:
            rating = float((profile or {}).get('google_rating') or 0)
        except (TypeError, ValueError):
            rating = 0.0
        if rating >= min_r:
            out[pid] = 1.0
        elif rating >= min_r - 0.3:
            out[pid] = 0.65
        elif rating > 0:
            out[pid] = 0.35
        else:
            out[pid] = 0.5
    return out
