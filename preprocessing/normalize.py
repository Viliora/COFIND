"""
Normalisasi slang Indonesia untuk matching review / BM25.

Memuat data/indonesia_slang_map.json, data/pontianak_melayu_map.json (CC BY-SA),
dan canonical replacements domain coffee shop.
Domain replacements selalu menang; lalu Pontianak; lalu kamus slang umum.
Parafrase panjang tetap mengandalkan embedding; kamus Pontianak untuk leksikon lokal.
"""

from __future__ import annotations

import html
import json
import os
import re
import unicodedata
from functools import lru_cache
from typing import Dict, FrozenSet

from core.log import get_logger

logger = get_logger('slang')

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # root repo
_SLANG_JSON_PATH = os.path.join(_ROOT, 'data', 'indonesia_slang_map.json')
_PONTIANAK_MELAYU_JSON_PATH = os.path.join(_ROOT, 'data', 'pontianak_melayu_map.json')

# Domain coffee shop / fasilitas — prioritas tertinggi.
DOMAIN_CANONICAL_REPLACEMENTS: Dict[str, str] = {
    'wi fi': 'wifi',
    'wi-fi': 'wifi',
    'wifi': 'wifi',
    'shalat': 'salat',
    'sholat': 'salat',
    'solat': 'salat',
    'mushola': 'musholla',
    'musola': 'musholla',
    'musolla': 'musholla',
    'musala': 'musholla',
    'mushala': 'musholla',
    'musholah': 'musholla',
    'musolah': 'musholla',
    'colokan': 'stopkontak',
    'stop kontak listrik': 'stopkontak',
    'stop kontak': 'stopkontak',
    'stopkontak listrik': 'stopkontak',
    'cas': 'charge',
    'ngecas': 'charge',
    'parkiran': 'parkir',
    'wfc': 'work from cafe',
    'nongki': 'nongkrong',
    'nongky': 'nongkrong',
    'mabar': 'main bareng',
    'ngegame': 'main game',
    'ngopi': 'minum kopi',
    'hidden game': 'hidden gem',
    'hidden games': 'hidden gem',
}

# Bentuk mentah penanda negasi (slang/dialek) -> satu bentuk kanonik. Daftar ini juga
# dipakai modul lain (retrieval.hybrid, generation.need_evidence) supaya definisi negasi hanya satu.
CANONICAL_NEGATOR = 'tidak'
NEGATOR_FORMS: FrozenSet[str] = frozenset(
    {
        'tidak',
        'tdk',
        'tak',
        'ga',
        'gak',
        'gk',
        'ngga',
        'nggak',
        'enggak',
        'engga',
        'ndak',
        'nda',
        'endak',
        'kagak',
        'kaga',
    }
)
# Penguat -> "sangat". Posisi kata tidak diubah: "berisik banget" -> "berisik sangat".
INTENSIFIER_FORMS: FrozenSet[str] = frozenset({'banget', 'bgt', 'bngt', 'bgd', 'amat', 'nian'})
# Konjungsi kontras -> "tapi" (selaras dengan pemecah klausa di retrieval.dense).
CONTRAST_FORMS: FrozenSet[str] = frozenset({'tp', 'tpi', 'tetapi', 'namun'})

for _form in NEGATOR_FORMS:
    DOMAIN_CANONICAL_REPLACEMENTS[_form] = CANONICAL_NEGATOR
for _form in INTENSIFIER_FORMS:
    DOMAIN_CANONICAL_REPLACEMENTS[_form] = 'sangat'
for _form in CONTRAST_FORMS:
    DOMAIN_CANONICAL_REPLACEMENTS[_form] = 'tapi'
DOMAIN_CANONICAL_REPLACEMENTS.update(
    {
        'namun demikian': 'tapi',
        'hanya saja': 'tapi',
        'gada': 'tidak ada',
        'gaada': 'tidak ada',
        'gabisa': 'tidak bisa',
        'gaenak': 'tidak enak',
    }
)


def _basic_clean(text: str) -> str:
    text = str(text or '').strip().lower()
    if not text:
        return ''
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace('-', ' ')
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def _pairs_from_mapping(raw: object, *, allow_multiword: bool = False) -> Dict[str, str]:
    if isinstance(raw, dict) and isinstance(raw.get('map'), dict):
        raw = raw.get('map')
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, str] = {}
    for src, dest in raw.items():
        s = _basic_clean(src)
        d = _basic_clean(dest)
        if not s or not d or s == d:
            continue
        if ' ' in s and not allow_multiword:
            continue
        out[s] = d
    return out


def _merge_mapping_file(path: str, *, allow_phrases: bool = False) -> Dict[str, str]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            payload = json.load(handle)
    except Exception as err:
        logger.warning(f'Gagal load mapping {path}: {err}')
        return {}
    out: Dict[str, str] = {}
    out.update(_pairs_from_mapping(payload))
    if allow_phrases:
        phrases = payload.get('phrases')
        if isinstance(phrases, dict):
            out.update(_pairs_from_mapping(phrases, allow_multiword=True))
    return out


@lru_cache(maxsize=1)
def load_pontianak_melayu_map() -> Dict[str, str]:
    """Kamus dialek Melayu Pontianak → Indonesia baku (unigram + frasa)."""
    return _merge_mapping_file(_PONTIANAK_MELAYU_JSON_PATH, allow_phrases=True)


@lru_cache(maxsize=1)
def _pontianak_dialect_markers() -> FrozenSet[str]:
    markers: set[str] = set(load_pontianak_melayu_map().keys())
    if os.path.exists(_PONTIANAK_MELAYU_JSON_PATH):
        try:
            with open(_PONTIANAK_MELAYU_JSON_PATH, 'r', encoding='utf-8') as handle:
                payload = json.load(handle)
            for item in payload.get('markers') or []:
                token = _basic_clean(str(item or ''))
                if token and ' ' not in token:
                    markers.add(token)
        except Exception:
            pass
    return frozenset(markers)


def pontianak_dialect_hits(text: str) -> int:
    """Jumlah token khas Pontianak pada teks mentah (sebelum substitusi)."""
    cleaned = _basic_clean(text)
    if not cleaned:
        return 0
    tokens = set(cleaned.split())
    return len(tokens & _pontianak_dialect_markers())


@lru_cache(maxsize=1)
def load_slang_map() -> Dict[str, str]:
    """Load slang map dari JSON; kosong jika file belum ada."""
    if not os.path.exists(_SLANG_JSON_PATH):
        logger.warning(f'Slang map tidak ditemukan: {_SLANG_JSON_PATH}')
        return {}
    try:
        with open(_SLANG_JSON_PATH, 'r', encoding='utf-8') as handle:
            payload = json.load(handle)
        return _pairs_from_mapping(payload)
    except Exception as err:
        logger.warning(f'Gagal load slang map: {err}')
        return {}


@lru_cache(maxsize=1)
def get_replacement_pairs() -> tuple:
    """
    Daftar (src, dest) untuk normalisasi, diurutkan panjang src menurun.
    Domain canonical menang atas Pontianak dan slang umum.
    """
    merged: Dict[str, str] = {}
    merged.update(load_slang_map())
    merged.update(load_pontianak_melayu_map())
    for src, dest in DOMAIN_CANONICAL_REPLACEMENTS.items():
        merged[_basic_clean(src)] = _basic_clean(dest)

    pairs = [(s, d) for s, d in merged.items() if s and d and s != d]
    pairs.sort(key=lambda item: len(item[0]), reverse=True)
    return tuple(pairs)


@lru_cache(maxsize=1)
def _compiled_replacements() -> tuple:
    """
    Pisah aturan jadi dua bentuk agar normalisasi tidak perlu ribuan regex:
      - token_map: src satu kata -> lookup dict O(1) per token
      - multiword: src berisi spasi (jumlahnya sedikit) -> satu regex gabungan
    """
    token_map: Dict[str, str] = {}
    multiword = []
    for src, dest in get_replacement_pairs():
        if ' ' in src:
            multiword.append((src, dest))
        else:
            token_map[src] = dest

    multiword_re = None
    if multiword:
        pattern = '|'.join(re.escape(src) for src, _ in multiword)
        multiword_re = re.compile(rf'\b(?:{pattern})\b')
    return token_map, dict(multiword), multiword_re


_MAX_TOKEN_PASSES = 2


def _apply_token_map(text: str, token_map: Dict[str, str]) -> str:
    for _ in range(_MAX_TOKEN_PASSES):
        tokens = text.split()
        if not tokens:
            return ''
        changed = False
        out = []
        for token in tokens:
            replacement = token_map.get(token)
            if replacement is None:
                out.append(token)
                continue
            out.append(replacement)
            changed = True
        text = ' '.join(out)
        if not changed:
            break
    return text


# --------------------------------------------------------------------------
# Tahap 1-4: normalisasi teks bersama (dense dan sparse)
# --------------------------------------------------------------------------

_ZERO_WIDTH_RE = re.compile('[​-‏‪-‮⁠﻿­]')
_URL_RE = re.compile(r'(?:https?://|www\.)\S+', re.IGNORECASE)
_HTML_BR_RE = re.compile(r'<\s*br\s*/?\s*>', re.IGNORECASE)
_HTML_TAG_RE = re.compile(r'</?[A-Za-z][^>]*>')
_EMOJI_RE = re.compile('[\U0001f000-\U0001faff←-⇿⌀-⏿☀-➿⬀-⯿️‍]+')
_DECOR_RE = re.compile('[•·※■-◿~^*_=+#|\\\\<>{}\\[\\]]')

_NUM_SEP_RE = re.compile(r'(?<=\d)([.,])(?=\d)')
_SEP_TO_PLACEHOLDER = {'.': '', ',': ''}
_PLACEHOLDER_TO_SEP = {v: k for k, v in _SEP_TO_PLACEHOLDER.items()}
_NEWLINE_RUN_RE = re.compile(r'\s*[\r\n]+\s*')
_NEWLINE_AFTER_PUNCT_RE = re.compile(r'(?<=[.!?;,])\n')
_SPACE_BEFORE_PUNCT_RE = re.compile(r'\s+([.,!?;])')
_REPEATED_PUNCT_RE = re.compile(r'([.,!?;])(?:\s*\1)+')
_NO_SPACE_AFTER_PUNCT_RE = re.compile(r'([.,!?;])(?=[a-z0-9])', re.IGNORECASE)
_ELONGATION_RE = re.compile(r'([a-z])\1{2,}')
_WORD_RE = re.compile(r'[a-z0-9]+')
_STREAM_RE = re.compile(r'[a-z0-9]+(?:[.,][0-9]+)*|[.,!?;]')
_BOUNDARY_TOKENS = frozenset({'.', ',', '!', '?', ';'})
_ROUND_THE_CLOCK_RE = re.compile(r'\b24\s*/\s*7\b')
_VOCAB_PATH = os.path.join(_ROOT, 'data', 'review_vocab.txt')


def clean_format(text: object) -> str:
    """Tahap 1: buang format non-teks (HTML, URL, emoji, simbol dekoratif) -> spasi."""
    # NFKC lebih dulu: karakter kompatibilitas ("‼", "！", "…") menjadi bentuk ASCII sebelum
    # tahap tanda baca; kalau tidak, hasilnya baru muncul sesudah tahap itu dan tidak idempoten.
    text = unicodedata.normalize('NFKC', html.unescape(str(text or '')))
    text = _ZERO_WIDTH_RE.sub('', text)
    text = _HTML_BR_RE.sub('\n', text)
    text = _HTML_TAG_RE.sub(' ', text)
    text = _URL_RE.sub(' ', text)
    text = _EMOJI_RE.sub(' ', text)
    return _DECOR_RE.sub(' ', text)


def tidy_whitespace_punct(text: object) -> str:
    """
    Tahap 2: rapikan whitespace dan tanda baca. Newline menjadi pemisah kalimat, spasi
    ganda menjadi satu, ulangan tanda baca ("!!!") menjadi satu. Titik dan koma tetap
    ada sebagai batas klausa; titik/koma di dalam angka ("15.000", "4,5") dilindungi.
    """
    text = _NUM_SEP_RE.sub(lambda m: _SEP_TO_PLACEHOLDER[m.group(1)], str(text or ''))
    text = text.replace('…', '.')
    text = _NEWLINE_RUN_RE.sub('\n', text)
    text = _NEWLINE_AFTER_PUNCT_RE.sub(' ', text)
    text = text.replace('\n', ' . ')
    text = re.sub(r'[ \t\f\v]+', ' ', text)
    text = _SPACE_BEFORE_PUNCT_RE.sub(r'\1', text)
    text = _REPEATED_PUNCT_RE.sub(r'\1', text)
    text = _NO_SPACE_AFTER_PUNCT_RE.sub(r'\1 ', text)
    for placeholder, sep in _PLACEHOLDER_TO_SEP.items():
        text = text.replace(placeholder, sep)
    return re.sub(r'\s+', ' ', text).strip()


def casefold_text(text: object) -> str:
    """Tahap 3: huruf kecil dan buang aksen."""
    text = unicodedata.normalize('NFKD', str(text or '').lower())
    return ''.join(ch for ch in text if not unicodedata.combining(ch))


_CANONICAL_FORM_BONUS = 5


@lru_cache(maxsize=1)
def _word_frequency() -> Dict[str, int]:
    """
    Frekuensi kata dikenal: bentuk kanonik kamus (nilai tujuan, bonus tetap) + korpus ulasan
    (data/review_vocab.txt, format "kata<TAB>jumlah"; dibuat scripts/ops/build_review_vocab.py).
    Kunci kamus (varian slang/typo) sengaja tidak dihitung sebagai kata baku.
    """
    freq: Dict[str, int] = {}
    for _src, dest in get_replacement_pairs():
        for word in dest.split():
            freq[word] = freq.get(word, 0) + _CANONICAL_FORM_BONUS
    if os.path.exists(_VOCAB_PATH):
        try:
            with open(_VOCAB_PATH, 'r', encoding='utf-8') as handle:
                for line in handle:
                    word, _, count = line.strip().partition('\t')
                    if word:
                        freq[word] = freq.get(word, 0) + (int(count) if count.isdigit() else 1)
        except OSError as err:
            logger.warning(f'Gagal load kosakata {_VOCAB_PATH}: {err}')
    return freq


def _fix_elongated_word(word: str) -> str:
    if not _ELONGATION_RE.search(word):
        return word
    two = _ELONGATION_RE.sub(r'\1\1', word)  # batas maksimal 2 huruf berulang
    one = _ELONGATION_RE.sub(r'\1', word)
    freq = _word_frequency()
    # Pilih bentuk yang lebih sering dikenal ("banyak" > "banyakk", "saat" > "sat");
    # seri atau keduanya tak dikenal -> bentuk 2 huruf.
    return one if freq.get(one, 0) > freq.get(two, 0) else two


def normalize_elongation(text: object) -> str:
    """Tahap 4: "banyakkkk" -> "banyak" bila dikenal kamus; selain itu maksimal 2 huruf."""
    return _WORD_RE.sub(lambda m: _fix_elongated_word(m.group(0)), str(text or ''))


@lru_cache(maxsize=20000)
def _embedding_cached(value: str) -> str:
    text = casefold_text(tidy_whitespace_punct(clean_format(value)))
    return re.sub(r'\s+', ' ', normalize_elongation(text)).strip()


def normalize_for_embedding(value: object) -> str:
    """
    Normalisasi ringan untuk lajur dense (tahap 1-4): format, whitespace/tanda baca,
    huruf kecil, huruf berulang. TANPA kamus, TANPA hapus stopword, angka dipertahankan,
    supaya kalimat tetap alami bagi model embedding.
    """
    return _embedding_cached(value if isinstance(value, str) else str(value or ''))


# --------------------------------------------------------------------------
# Tahap 5-6: normalisasi penuh untuk lajur sparse
# --------------------------------------------------------------------------


@lru_cache(maxsize=20000)
def _sparse_cached(value: str) -> str:
    text = _ROUND_THE_CLOCK_RE.sub('24 jam', normalize_for_embedding(value))
    tokens = _STREAM_RE.findall(text)
    if not tokens:
        return ''
    text = ' '.join(tokens)
    token_map, multiword_map, multiword_re = _compiled_replacements()
    if multiword_re is not None:
        text = multiword_re.sub(lambda m: multiword_map[m.group(0)], text)
    text = _apply_token_map(text, token_map)
    return re.sub(r'\s+', ' ', text).strip()


def normalize_for_sparse(value: object) -> str:
    """
    Normalisasi penuh untuk BM25 (tahap 1-6). Tanda baca . , ! ? ; dipertahankan sebagai
    token terpisah (batas klausa); kata dinormalkan lewat kamus domain > Melayu > slang,
    termasuk negasi -> "tidak", penguat -> "sangat", kontras -> "tapi".
    """
    return _sparse_cached(value if isinstance(value, str) else str(value or ''))


def _strip_boundaries(text: str) -> str:
    return ' '.join(t for t in text.split() if t not in _BOUNDARY_TOKENS)


def normalize_text_with_slang(value: str) -> str:
    """
    Normalisasi sparse TANPA token tanda baca; cocok untuk pencocokan frasa/kata kunci.
    (Teks ulasan tersimpan memakai normalize_for_sparse yang menjaga batas klausa.)
    """
    return _strip_boundaries(normalize_for_sparse(value))


def _keep_token(token: str) -> bool:
    return token not in _BOUNDARY_TOKENS and (len(token) > 1 or token.isdigit())


def tokenize_normalized(value: str) -> list:
    """Token setelah normalisasi sparse; buang tanda baca dan token 1 huruf (angka tetap)."""
    return [t for t in normalize_for_sparse(value).split() if _keep_token(t)]


# --------------------------------------------------------------------------
# Negasi untuk BM25
# --------------------------------------------------------------------------

_NEGATION_TRIGGERS = frozenset({CANONICAL_NEGATOR, 'bukan', 'tanpa', 'belum'})
_NEGATION_SKIP = frozenset({'ada', 'terlalu', 'begitu', 'pernah', 'sangat', 'gitu'})
_SCOPE_BREAKS = _BOUNDARY_TOKENS | {'tapi'}
_NEGATION_PREFIX = 'tidak_'


def add_negation_tokens(tokens) -> list:
    """
    Tambahkan token gabungan "tidak_<kata>" untuk kata isi pertama setelah penanda negasi
    (tidak/bukan/tanpa/belum), sehingga "ga berisik" -> tidak berisik tidak_berisik,
    sedangkan "berisik banget" -> berisik sangat. Lingkup berhenti di tanda baca dan
    "tapi". Token tanda baca dibuang dari hasil; idempoten untuk token yang sudah gabungan.
    """
    out: list = []
    pending = False
    for tok in tokens or []:
        tok = str(tok or '').strip()
        if not tok or tok.startswith(_NEGATION_PREFIX):
            continue
        if tok in _SCOPE_BREAKS:
            pending = False
            if tok not in _BOUNDARY_TOKENS:
                out.append(tok)
            continue
        if not _keep_token(tok):
            continue
        out.append(tok)
        if tok in _NEGATION_TRIGGERS:
            pending = True
        elif pending and tok not in _NEGATION_SKIP:
            out.append(_NEGATION_PREFIX + tok)
            pending = False
    return out


# --------------------------------------------------------------------------
# Lingkup negasi pada kueri pengguna
# --------------------------------------------------------------------------
# Gaya NegEx (Chapman dkk., 2001): pemicu negasi membuka lingkup ke kanan yang berhenti
# di tanda baca/konjungsi atau setelah beberapa kata isi. Dipakai agar "ga mau yang ada
# asap rokok" tidak dibaca sebagai permintaan smoking area, dan "tidak berisik" tidak
# menjadi kata kunci sparse "berisik".

QUERY_NEGATION_TRIGGERS = frozenset(
    {
        CANONICAL_NEGATOR,
        'bukan',
        'tanpa',
        'jangan',
        'anti',
        'non',
        'bebas',
        'hindari',
        'ogah',
        'malas',
        'dilarang',
    }
)
# Tambahan untuk kalimat ULASAN ("jarang ada anak kecil", "minim asap"); tidak dipakai
# untuk kueri agar "minim gula" tidak dibuang dari kata kunci.
REVIEW_NEGATION_TRIGGERS = frozenset({'belum', 'jarang', 'minim'})
# Dilewati di dalam lingkup tanpa menghabiskan jatah kata isi.
_QUERY_NEGATION_PASS = frozenset(
    {
        'mau',
        'ingin',
        'suka',
        'ada',
        'yang',
        'terlalu',
        'begitu',
        'banyak',
        'pakai',
        'perlu',
        'butuh',
        'usah',
        'sangat',
        'sama',
        'dari',
        'kena',
        'atau',
    }
)
_QUERY_NEGATION_STOP = _BOUNDARY_TOKENS | {'tapi', 'tetapi', 'namun', 'dan', 'serta', 'plus'}
# Penanda tujuan menutup lingkup bila sudah ada kata isi ("tidak berisik buat nugas").
_QUERY_NEGATION_PURPOSE = frozenset({'buat', 'untuk', 'biar', 'supaya', 'agar', 'sambil'})
_QUERY_NEGATION_MAX_CONTENT = 2


def negation_scopes(tokens, *, extra_triggers: frozenset = frozenset()) -> list:
    """
    Lingkup negasi pada token kueri ternormalisasi (tanda baca boleh ikut sebagai token).
    Return [(indeks_pemicu, (indeks token dalam lingkup, ...)), ...]. Contoh:
    "tidak mau yang ada asap rokok , tapi ada wifi" -> pemicu "tidak", lingkup
    "mau yang ada asap rokok"; "wifi" di luar lingkup.
    """
    toks = [str(t or '').strip() for t in tokens or []]
    triggers = QUERY_NEGATION_TRIGGERS | extra_triggers
    scopes: list = []
    i = 0
    while i < len(toks):
        if toks[i] not in triggers:
            i += 1
            continue
        scope: list = []
        content = 0
        j = i + 1
        while j < len(toks) and content < _QUERY_NEGATION_MAX_CONTENT:
            tok = toks[j]
            if tok in _QUERY_NEGATION_STOP or tok in triggers:
                break
            if tok in _QUERY_NEGATION_PURPOSE and content:
                break
            scope.append(j)
            if tok not in _QUERY_NEGATION_PASS and tok not in _QUERY_NEGATION_PURPOSE:
                content += 1
            j += 1
        scopes.append((i, tuple(scope)))
        i = j
    return scopes


def strip_negated_tokens(tokens) -> list:
    """Buang token dalam lingkup negasi beserta pemicunya; sisanya tetap berurutan."""
    toks = list(tokens or [])
    drop: set = set()
    for trigger, scope in negation_scopes(toks):
        if scope:
            drop.add(trigger)
            drop.update(scope)
    return [t for idx, t in enumerate(toks) if idx not in drop]


def query_words_with_negation(value: object, *, extra_triggers: frozenset = frozenset()) -> list:
    """
    Kata kueri ternormalisasi (tanpa tanda baca) dengan penanda dinegasi:
    "ga mau asap rokok, ada wifi" -> [(tidak, False), (mau, True), (asap, True),
    (rokok, True), (ada, False), (wifi, False)]. Pemicu sendiri tidak ditandai.
    """
    tokens = normalize_for_sparse(value if isinstance(value, str) else str(value or '')).split()
    negated: set = set()
    for _trigger, scope in negation_scopes(tokens, extra_triggers=extra_triggers):
        negated.update(scope)
    return [(tok, idx in negated) for idx, tok in enumerate(tokens) if tok not in _BOUNDARY_TOKENS]


def negated_content_words(value: object) -> list:
    """Kata isi yang dinegasi: "bebas asap rokok" -> [asap, rokok]; kata lewat (mau, ada) tidak."""
    skip = _QUERY_NEGATION_PASS | _QUERY_NEGATION_PURPOSE
    return [
        word for word, negated in query_words_with_negation(value) if negated and word not in skip
    ]
