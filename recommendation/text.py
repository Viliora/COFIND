"""Utilitas teks: normalisasi spasi, pemotongan kutipan, pencocokan frasa kata kunci."""

from __future__ import annotations

import functools
import os
import re

from preprocessing.normalize import normalize_text_with_slang
from preprocessing.token_match import token_matches_keyword_token as _id_token_matches_keyword
from query.pills import FACILITY_ATTRIBUTE_PILLS, PILL_MAPPING


def _split_preference_pills(pills):
    """Kelompok UI/label: aktivitas vs fasilitas (skor retrieval unified)."""
    pills = list(pills or [])
    activity_pills = [p for p in pills if p not in FACILITY_ATTRIBUTE_PILLS]
    attribute_pills = [p for p in pills if p in FACILITY_ATTRIBUTE_PILLS]
    return activity_pills, attribute_pills


_TEXT_OVERLAP_STOP = frozenset(
    {
        'dan',
        'atau',
        'yang',
        'dengan',
        'untuk',
        'di',
        'ke',
        'dari',
        'pada',
        'ini',
        'itu',
        'ada',
        'tidak',
        'juga',
        'lebih',
        'sangat',
        'banget',
        'saja',
        'akan',
        'sudah',
        'bisa',
        'agar',
        'the',
        'a',
        'an',
        'is',
        'are',
        'was',
        'were',
        'to',
        'of',
        'in',
        'on',
        'for',
        'and',
        'or',
        'with',
        'as',
        'by',
    }
)

_MIN_QUOTE_CHARS = 6

# Kutipan bukti minimal sekian kata: potongan seperti "utk kerja" / "meeting room" tidak
# cukup jadi bukti dan membuat ringkasan fallback tidak bermakna.
_MIN_QUOTE_WORDS = max(1, int(os.getenv('COFIND_MIN_QUOTE_WORDS', '4') or 4))

_QUOTE_WORD_RE = re.compile(r'[0-9A-Za-zÀ-ɏ]+')


def _quote_word_count(text):
    return len(_QUOTE_WORD_RE.findall(str(text or '')))


def _quote_too_short(text):
    """True bila kutipan terlalu pendek untuk jadi bukti (< 6 karakter atau < 4 kata)."""
    stripped = str(text or '').strip()
    return len(stripped) < _MIN_QUOTE_CHARS or _quote_word_count(stripped) < _MIN_QUOTE_WORDS


_MEETING_OVERBROAD_TERMS = frozenset(
    {
        'kumpul',
        'ngumpul',
        'berkumpul',
        'grup',
        'group',
        'acara',
        'komunitas',
        'nongkrong',
        'nongki',
        'hangout',
    }
)

_MEETING_OVERBROAD_KEEP_TOKENS = frozenset(
    {
        'kerja',
        'kantor',
        'rapat',
        'meeting',
        'bisnis',
        'tim',
        'klien',
        'client',
        'diskusi',
        'profesional',
    }
)


def _normalize_whitespace(text):
    return re.sub(r'\s+', ' ', str(text or '')).strip()


def _truncate_evidence_text(text, limit=180):
    cleaned = _normalize_whitespace(text)
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(0, limit - 3)].rstrip() + '...'


def _compact_prompt_block(text, max_chars=0):
    """
    Sama seperti _compact_prompt_text tetapi struktur baris dipertahankan.
    Dipakai untuk blok data prompt (daftar kutipan, statistik) yang jadi sulit
    dibaca model kalau newline-nya ikut diratakan menjadi spasi.
    """
    lines = []
    for raw_line in str(text or '').splitlines():
        cleaned_line = re.sub(r'[ \t]+', ' ', raw_line).rstrip()
        if not cleaned_line.strip() and (not lines or not lines[-1].strip()):
            continue
        lines.append(cleaned_line)
    result = '\n'.join(lines).strip()
    if max_chars > 0 and len(result) > max_chars:
        result = result[:max_chars].rstrip() + '\n  ...(data dipotong)'
    return result


def _normalize_match_text(value):
    return str(value or '').strip().lower()


def _avg_or_none(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    return round(sum(float(v) for v in vals) / len(vals), 2)


def _normalize_keyword_phrase(value):
    """Normalisasi + slang map (bgt→banget, jgn→jangan, dll.) untuk matching."""
    return normalize_text_with_slang(value)


def _token_matches_keyword_token(token, keyword):
    """True jika token adalah kata kunci utuh, plus imbuhan wajar — bukan potongan di tengah kata lain."""
    return _id_token_matches_keyword(token, keyword)


def _find_keyword_token_spans(tokens, keyword_variant):
    """Span indeks token inklusif tempat frasa kunci cocok sebagai kata, bukan substring."""
    found = set()
    kw_tokens = [t for t in str(keyword_variant or '').split() if t]
    if not tokens or not kw_tokens:
        return found
    n = len(kw_tokens)
    for i in range(0, len(tokens) - n + 1):
        if all(_token_matches_keyword_token(tokens[i + j], kw_tokens[j]) for j in range(n)):
            found.add((i, i + n - 1))
    return found


def _matches_keyword_phrase_uncached(text, keyword):
    normalized_text = _normalize_keyword_phrase(text)
    variant = _normalize_keyword_phrase(keyword)
    if not normalized_text or not variant:
        return False
    return bool(_find_keyword_token_spans(normalized_text.split(), variant))


@functools.lru_cache(maxsize=200_000)
def _matches_keyword_phrase_cached(text, keyword):
    return _matches_keyword_phrase_uncached(text, keyword)


def _matches_keyword_phrase(text, keyword):
    """
    Cocokkan keyword sebagai kata/frasa bermakna, bukan substring di dalam kata lain.
    Contoh: 'anak' cocok di 'bawa anak', tidak cocok di 'Pontianak'.
    Imbuhan wajar (anaknya, ngegame) tetap lolos lewat _token_matches_keyword_token.
    Hasil di-cache: pasangan (teks ulasan, keyword) yang sama dihitung puluhan ribu kali
    per request oleh tahap evidence, kutipan, dan gerbang aktivitas.
    """
    try:
        return _matches_keyword_phrase_cached(text, keyword)
    except TypeError:  # argumen tidak hashable
        return _matches_keyword_phrase_uncached(text, keyword)


def _expand_pill_to_keywords(pill):
    """Gabungan keyword dari PILL_MAPPING + pill itu sendiri (lowercase)."""
    mapping = PILL_MAPPING.get(pill, {}) or {}
    out = [pill.lower()]
    out.extend([kw.lower() for kw in mapping.get('review_keywords', [])])
    return list(dict.fromkeys(out))


def _seed_search_keywords(pills):
    """Keyword retrieval awal dari daftar pill (smoke / tooling)."""
    expanded = []
    for pill in pills or []:
        expanded.extend(_expand_pill_to_keywords(pill))
    return _light_keyword_phrase_list(expanded)


def _light_keyword_phrase_list(keywords):
    """Normalisasi ringan untuk daftar frasa (tanpa banned_tokens ketat)."""
    cleaned = []
    seen = set()
    if isinstance(keywords, (list, tuple, set)):
        iterable = keywords
    else:
        iterable = re.split(r'[,;\n]+', str(keywords or ''))
    for k in iterable:
        n = _normalize_keyword_phrase(str(k or '').strip())
        if not n or len(n) < 2 or len(n) > 40:
            continue
        tokens = n.split()
        if len(tokens) > 4:
            continue
        if n in _TEXT_OVERLAP_STOP:
            continue
        if n in seen:
            continue
        seen.add(n)
        cleaned.append(n)
    return cleaned


def _is_overbroad_meeting_keyword(keyword):
    """True jika frasa terlalu umum untuk bukti meeting (mis. 'kumpul' saja)."""
    tokens = _normalize_keyword_phrase(keyword).split()
    if not tokens:
        return False
    if len(tokens) == 1:
        return tokens[0] in _MEETING_OVERBROAD_TERMS
    if tokens[0] not in _MEETING_OVERBROAD_TERMS:
        return False
    return not any(token in _MEETING_OVERBROAD_KEEP_TOKENS for token in tokens[1:])


def _filter_overbroad_meeting_keywords(keywords, pills):
    """Buang kata longgar meeting kecuali pill keluarga membutuhkannya."""
    pill_set = {str(p).strip().lower() for p in (pills or []) if str(p).strip()}
    cleaned = list(keywords or [])
    if 'meeting' not in pill_set:
        return cleaned
    if pill_set & {'keluarga'}:
        return cleaned
    return [kw for kw in cleaned if not _is_overbroad_meeting_keyword(kw)]


def _preference_keywords_for_evidence(pills, search_keywords=None):
    """Keyword preferensi (leksikon pill + search_keywords) untuk mendeteksi keluhan pada kutipan."""
    out = []
    for pill in pills or []:
        out.extend(_expand_pill_to_keywords(pill))
    out.extend(_light_keyword_phrase_list(search_keywords or []))
    return _filter_overbroad_meeting_keywords(list(dict.fromkeys(out)), pills)


def _safe_float(value):
    try:
        if value is None or value == '':
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _join_indonesian_topics(labels):
    """Gabung label topik untuk satu frasa (sudah huruf kecil / siap pakai)."""
    labels = [label for label in labels if label]
    if not labels:
        return ''
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f'{labels[0]} dan {labels[1]}'
    return ', '.join(labels[:-1]) + f', dan {labels[-1]}'


def _plain_pill_label(label):
    """Buang awalan label UI ("Ada musholla") agar enak dibaca dalam kalimat."""
    text = str(label or '').strip().lower()
    for prefix in ('ada ', 'banyak '):
        if text.startswith(prefix):
            return text[len(prefix) :]
    return text


def _normalize_place_id(value):
    return re.sub(r'\s+', '', str(value or '')).strip()


def _normalize_shop_name_key(value):
    text = _normalize_whitespace(value).lower()
    return re.sub(r'[^\w\s]+', '', text, flags=re.UNICODE).strip()
