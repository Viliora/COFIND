"""Petakan potongan ringkasan modal ke kutipan ulasan (untuk tautan bukti di UI)."""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from generation.grounding import extract_quoted_spans, normalize_for_grounding, text_is_grounded
from retrieval.dense import split_clauses

_MIN_PHRASE_CHARS = 12
_MIN_PHRASE_WORDS = 3
_MIN_CONTENT_WORDS = 2
_MAX_CHAIN_GAP = 1

# Penanda kontras di ulasan; boleh didahului tanda baca/kurung ("wangi (tapi sayang ...").
_CONTRAST_MARKER_RE = re.compile(
    r'(?:^|(?<=[\s(\[,;:\-]))(?:tapi|tetapi|tp|namun|walaupun|walau|meskipun|meski|'
    r'sedangkan|sayangnya|sayang|padahal|cuma|kecuali|hanya saja)\b',
    flags=re.IGNORECASE,
)
# Kata yang menandai catatan/keluhan di ringkasan; frasa sesudahnya bukan bukti pendukung.
_CAVEAT_CUE_RE = re.compile(
    r'\b(?:catatan|keluhan|dikeluhkan|mengeluhkan|mengeluh|kekurangan|sayangnya|minus|kritik)\b',
    flags=re.IGNORECASE,
)
_SEGMENT_BOUNDARIES = '.!?;,'

# Kata fungsi: jangan jadi awal/akhir frasa bergaris bawah, dan tidak dihitung sebagai isi.
_FUNCTION_WORDS = frozenset(
    {
        'yang',
        'dan',
        'atau',
        'di',
        'ke',
        'dari',
        'untuk',
        'dengan',
        'pada',
        'ini',
        'itu',
        'adalah',
        'juga',
        'karena',
        'sehingga',
        'serta',
        'sangat',
        'cukup',
        'lebih',
        'bisa',
        'ada',
        'dalam',
        'saat',
        'tapi',
        'namun',
        'the',
        'and',
        'a',
        'of',
        'to',
        'is',
        'in',
        'menurut',
        'ulasan',
        'pengunjung',
        'relevan',
        'terkait',
    }
)


def _content_word_count(phrase: str) -> int:
    tokens = re.findall(r'[\w]+', str(phrase or '').lower(), flags=re.UNICODE)
    return sum(1 for t in tokens if len(t) > 2 and t not in _FUNCTION_WORDS)


def _trim_function_word_edges(text: str, start: int, end: int) -> Tuple[int, int]:
    """Rapikan batas span: buang kata fungsi di ujung agar frasa terbaca utuh."""
    segment = text[start:end]
    words = list(re.finditer(r'[\w]+(?:[\'\u2019][\w]+)?', segment, flags=re.UNICODE))
    if not words:
        return start, end
    lo, hi = 0, len(words) - 1
    while lo < hi and words[lo].group(0).lower() in _FUNCTION_WORDS:
        lo += 1
    while hi > lo and words[hi].group(0).lower() in _FUNCTION_WORDS:
        hi -= 1
    return start + words[lo].start(), start + words[hi].end()


def _span_is_meaningful(text: str, start: int, end: int) -> bool:
    phrase = text[start:end]
    return _content_word_count(phrase) >= _MIN_CONTENT_WORDS


def _flex_whitespace_pattern(phrase: str) -> str:
    parts = [re.escape(p) for p in re.split(r'\s+', phrase.strip()) if p]
    if not parts:
        return ''
    return r'\s+'.join(parts)


def _iter_ci_matches(text: str, phrase: str):
    pattern = _flex_whitespace_pattern(phrase)
    if len(pattern) < 4:
        return
    try:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            yield match.start(), match.end()
    except re.error:
        return


def _phrase_candidates(full_text: str, snippet: str) -> List[str]:
    seen = set()
    out: List[str] = []

    def add(raw: str):
        cleaned = re.sub(r'\s+', ' ', str(raw or '')).strip()
        if len(cleaned) < 6:
            return
        key = cleaned.lower()
        if key in seen:
            return
        seen.add(key)
        out.append(cleaned)

    for source in (full_text, snippet):
        if not source:
            continue
        add(source)
        for clause in split_clauses(source) or []:
            add(clause)
    out.sort(key=len, reverse=True)
    return out


def _quote_corpus(row: dict) -> str:
    return str(row.get('quote_full') or row.get('quote') or '').strip()


def _best_quote_for_phrase(phrase: str, quotes: Sequence[dict]) -> Optional[dict]:
    best: Optional[dict] = None
    best_len = 0
    for row in quotes or []:
        if not isinstance(row, dict):
            continue
        corpus = _quote_corpus(row)
        if not corpus:
            continue
        if text_is_grounded(phrase, corpus):
            length = len(corpus)
            if length > best_len:
                best = row
                best_len = length
    return best


def _evidence_payload(row: dict) -> Dict[str, Any]:
    if not isinstance(row, dict):
        return {}
    payload: Dict[str, Any] = {
        'quote': str(row.get('quote') or '').strip(),
        'quote_full': str(row.get('quote_full') or row.get('quote') or '').strip(),
        'review_id': row.get('review_id'),
        'author_name': str(row.get('author_name') or '').strip() or None,
        'reason': row.get('reason'),
        'pill': row.get('pill'),
    }
    for key in ('rating', 'rating_makanan', 'rating_layanan', 'rating_suasana', 'has_photos'):
        if row.get(key) is not None and row.get(key) != '':
            payload[key] = row.get(key)
    return payload


def _summary_word_positions(text: str) -> List[Tuple[int, int, str]]:
    positions: List[Tuple[int, int, str]] = []
    for match in re.finditer(r'[\w]+(?:[\'\u2019][\w]+)?', text, flags=re.UNICODE):
        token = match.group(0).lower()
        if len(token) > 1:
            positions.append((match.start(), match.end(), token))
    return positions


def _slice_is_quote_subsequence(slice_tokens: Sequence[str], quote_tokens: Sequence[str]) -> bool:
    """Token ringkasan harus muncul berurutan di kutipan, jeda maks. _MAX_CHAIN_GAP kata."""
    if len(slice_tokens) < _MIN_PHRASE_WORDS:
        return False
    pos = 0
    first = True
    for token in slice_tokens:
        found = False
        limit = len(quote_tokens) if first else min(len(quote_tokens), pos + _MAX_CHAIN_GAP + 1)
        for idx in range(pos, limit):
            if quote_tokens[idx] == token:
                pos = idx + 1
                found = True
                break
        if not found:
            return False
        first = False
    return True


def _word_chain_span_candidates(text: str, row: dict) -> List[Tuple[int, int]]:
    corpus = normalize_for_grounding(_quote_corpus(row))
    if not corpus:
        return []
    quote_tokens = [t for t in corpus.split() if len(t) > 1]
    if len(quote_tokens) < _MIN_PHRASE_WORDS:
        return []

    words = _summary_word_positions(text)
    if len(words) < _MIN_PHRASE_WORDS:
        return []

    spans: List[Tuple[int, int]] = []
    for i in range(len(words)):
        for j in range(i + _MIN_PHRASE_WORDS - 1, len(words)):
            slice_tokens = [w[2] for w in words[i : j + 1]]
            if not _slice_is_quote_subsequence(slice_tokens, quote_tokens):
                continue
            start = words[i][0]
            end = words[j][1]
            if (end - start) < _MIN_PHRASE_CHARS and len(slice_tokens) < (_MIN_PHRASE_WORDS + 1):
                continue
            start, end = _trim_function_word_edges(text, start, end)
            if not _span_is_meaningful(text, start, end):
                continue
            spans.append((start, end))
    spans.sort(key=lambda item: item[1] - item[0], reverse=True)
    pruned: List[Tuple[int, int]] = []
    for start, end in spans:
        if any(a <= start and end <= b for a, b in pruned):
            continue
        pruned.append((start, end))
    return pruned


def _overlaps(occupied: List[Tuple[int, int]], start: int, end: int) -> bool:
    for a, b in occupied:
        if not (end <= a or start >= b):
            return True
    return False


def _best_overlap(span_tokens: set, pieces: Sequence[str]) -> str:
    best, best_hits = '', 0
    for piece in pieces:
        hits = len(span_tokens & set(normalize_for_grounding(piece).split()))
        if hits > best_hits:
            best, best_hits = piece, hits
    return best


def _source_clause(span_text: str, row: dict) -> str:
    """
    Bagian ulasan yang paling mirip dengan potongan ringkasan (untuk uji dukungan kueri).

    Klausa dari `split_clauses` dipersempit lagi ke segmen kontras yang memuat potongan itu.
    `split_clauses` tidak memecah "(tapi ..." atau "sayang ...", sehingga pujian dan keluhan
    bisa jadi satu klausa ("adem dan wangi (tapi sayang ... dekat toilet)"); tanpa
    penyempitan ini keluhan ikut lolos sebagai bukti pendukung karena menumpang pujiannya.
    """
    span_tokens = set(normalize_for_grounding(span_text).split())
    if not span_tokens:
        return ''
    clause = _best_overlap(span_tokens, split_clauses(_quote_corpus(row)) or [])
    segments = [s.strip(' ()[],;:-') for s in _CONTRAST_MARKER_RE.split(clause)]
    segments = [s for s in segments if s]
    if len(segments) <= 1:
        return clause
    return _best_overlap(span_tokens, segments) or clause


def _span_in_caveat(text: str, start: int) -> bool:
    """True bila potongan ringkasan berada di segmen catatan/keluhan ("meski ada catatan ...")."""
    left = max(text.rfind(ch, 0, start) for ch in _SEGMENT_BOUNDARIES)
    segment_head = text[left + 1 : start]
    return bool(_CAVEAT_CUE_RE.search(segment_head))


def build_summary_evidence_spans(
    summary: object,
    quotes: object,
    supports_query: Optional[Callable[[str], bool]] = None,
) -> List[Dict[str, Any]]:
    """
    Kembalikan span ber-offset pada `summary` yang bisa diklik di UI.
    Tiap item: {start, end, text, evidence}.

    Span hanya dibuat bila (1) potongan itu tertelusur ke kutipan ulasan (grounded) dan
    (2) klausa ulasan sumbernya mendukung kueri pengguna (`supports_query`). Tanpa
    `supports_query`, syarat (2) dilewati.
    """
    text = str(summary or '')
    rows = [dict(r) for r in (quotes or []) if isinstance(r, dict)]
    if not text or not rows:
        return []

    def _query_supported(start: int, end: int, row: dict) -> bool:
        if supports_query is None:
            return True
        if _span_in_caveat(text, start):
            return False
        phrase = text[start:end]
        try:
            return bool(supports_query(phrase)) or bool(supports_query(_source_clause(phrase, row)))
        except Exception:
            return False

    candidates: List[Tuple[str, dict, int]] = []

    for quoted in extract_quoted_spans(text):
        row = _best_quote_for_phrase(quoted, rows)
        if row:
            candidates.append((quoted, row, len(quoted) + 10_000))

    for row in rows:
        full = str(row.get('quote_full') or row.get('quote') or '').strip()
        snippet = str(row.get('quote') or '').strip()
        for phrase in _phrase_candidates(full, snippet):
            word_count = len(phrase.split())
            if len(phrase) < _MIN_PHRASE_CHARS and word_count < _MIN_PHRASE_WORDS:
                continue
            candidates.append((phrase, row, len(phrase)))

    candidates.sort(key=lambda item: item[2], reverse=True)

    occupied: List[Tuple[int, int]] = []
    spans: List[Dict[str, Any]] = []

    for phrase, row, _prio in candidates:
        for start, end in _iter_ci_matches(text, phrase):
            start, end = _trim_function_word_edges(text, start, end)
            if not _span_is_meaningful(text, start, end):
                continue
            if _overlaps(occupied, start, end):
                continue
            if not _query_supported(start, end, row):
                continue
            occupied.append((start, end))
            spans.append(
                {
                    'start': start,
                    'end': end,
                    'text': text[start:end],
                    'evidence': _evidence_payload(row),
                }
            )

    for row in rows:
        for start, end in _word_chain_span_candidates(text, row):
            if _overlaps(occupied, start, end):
                continue
            if not _query_supported(start, end, row):
                continue
            occupied.append((start, end))
            spans.append(
                {
                    'start': start,
                    'end': end,
                    'text': text[start:end],
                    'evidence': _evidence_payload(row),
                }
            )

    spans.sort(key=lambda item: item['start'])
    return spans
