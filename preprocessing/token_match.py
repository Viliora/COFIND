"""Token matching & affix variants (Bahasa Indonesia) — dipakai bersama helpers & generation.weakness."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import FrozenSet, List, Tuple

ID_AFFIX_SUFFIXES = ('nya', 'lah', 'kah', 'pun', 'ku', 'mu', 'kan', 'an', 'i')
ID_AFFIX_PREFIXES = ('ber', 'me', 'di', 'ter', 'se', 'pe', 'per', 'ke', 'nge', 'ng')

BASE_NEGATIVE_KEYWORD_FRAGMENTS = frozenset(
    {
        'buruk',
        'jelek',
        'kotor',
        'jorok',
        'berisik',
        'bising',
        'mahal',
        'pelit',
        'lambat',
        'lemot',
        'kecewa',
        'zonk',
        'parah',
        'sampah',
        'ga enak',
        'nggak enak',
        'tidak enak',
        'gak enak',
        'bau',
        'sumpek',
    }
)


_STRIP_RE = re.compile(r'^[^\w]+|[^\w]+$', flags=re.UNICODE)


@lru_cache(maxsize=65536)
def strip_match_token(token: str) -> str:
    return _STRIP_RE.sub('', str(token or '').lower())


@lru_cache(maxsize=8192)
def _keyword_forms(kw: str) -> FrozenSet[str]:
    """Semua bentuk token yang dianggap cocok dengan kata kunci `kw` (utuh + imbuhan wajar)."""
    forms = {kw}
    if len(kw) <= 3:
        return frozenset(forms)
    for suf in ID_AFFIX_SUFFIXES:
        forms.add(kw + suf)
    for pre in ID_AFFIX_PREFIXES:
        forms.add(pre + kw)
        for suf in ID_AFFIX_SUFFIXES:
            forms.add(pre + kw + suf)
    return frozenset(forms)


def token_matches_keyword_token(token: str, keyword: str) -> bool:
    tok = strip_match_token(token)
    kw = str(keyword or '').strip().lower()
    if not tok or not kw:
        return False
    if tok in _keyword_forms(kw):
        return True
    if '-' in tok:
        return any(token_matches_keyword_token(part, kw) for part in tok.split('-') if part)
    return False


def split_tokens_with_spans(line: str) -> Tuple[List[str], List[Tuple[int, int]]]:
    if not line:
        return [], []
    tokens: List[str] = []
    spans: List[Tuple[int, int]] = []
    offset = 0
    for chunk in line.split(' '):
        if not chunk:
            offset += 1
            continue
        start = line.find(chunk, offset)
        if start < 0:
            start = offset
        end = start + len(chunk)
        tokens.append(chunk)
        spans.append((start, end))
        offset = end + 1
    return tokens, spans
