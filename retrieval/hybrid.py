"""
Fase 2 — Hybrid Retrieval untuk rekomendasi Cofind.

Pencarian kandidat: BM25 (sparse) + embedding/ANN (dense) → Reciprocal Rank
Fusion (RRF). Bobot kualitas toko opsional (env, default off). Jalur pill menambahkan
gerbang aktivitas setelah RRF.

PILL_MAPPING dipakai sebagai TEKS QUERY, bukan gerbang lolos/gugur:
  - BM25: review_keywords (jangkar leksikal); label UI hanya fallback
  - Dense: dense_query per pill (gaya bahasa ulasan); fallback definition, lalu label
Review yang memparafrase preferensi tetap bisa unggul lewat cosine similarity.
Env (RRF aktif):
  COFIND_RRF_K / COFIND_RRF_POOL_SIZE — konstanta RRF dan lebar pool per daftar
  COFIND_RRF_TIES                  average | order: peringkat skor seri dalam satu lajur (default: average)
  COFIND_RETRIEVAL_TOP_K           default 7 (pool Fase 2; output user tetap ≤3 MAX_REC)
  COFIND_BM25_BACKEND              memory | postgres (default: memory; lihat retrieval/fts.py)
  COFIND_BM25_UNIT                 review | shop (default: review). FTS Postgres (ts_rank_cd, bukan
                                   BM25) hanya dipakai bila unit=shop DAN backend=postgres (produksi)
  COFIND_BM25_REVIEW_AGGREGATE     max | sum_top (default: sum_top)
  COFIND_BM25_REVIEW_TOP_N         untuk sum_top (default: 3)
  COFIND_DENSE_MAX_REVIEWS         ulasan per toko untuk max-pool dense fallback (default: 20)
  COFIND_DENSE_USE_ANN             ANN pgvector scoped place_id (default: on if pgvector)
  COFIND_ANN_TOP_K                 review rows fetched by ANN bila agregasi max (default: 300)
  COFIND_DENSE_AGGREGATE           topk_mean | max | topk_decay (skor dense per toko, default: topk_mean;
                                   lihat aggregate_shop_similarities)
  COFIND_DENSE_TOP_K               k ulasan teratas per toko untuk topk_mean / topk_decay (default: 5)
  COFIND_RETRIEVAL_PARALLEL        jalankan lajur BM25 dan dense bersamaan pada hybrid (default: true)
  COFIND_DENSE_MIN_SIM             ambang skor dense per toko untuk daftar peringkat dense (default: 0 = mati)
  COFIND_DENSE_CHUNKS              lajur dense memakai vektor per kalimat (retrieval.embedding_store; default: true)
  COFIND_PROMPT_REVIEW_SCAN        ulasan yang di-scan saat pilih kutipan LLM (default: 60)
  COFIND_ACTIVITY_LEXICON_PATH     path JSON leksikon (default: data/lexicon/activity_lexicon.json)
  COFIND_RETRIEVAL_QUALITY_WEIGHT  blend RRF norm + quality (0..1, default: 0 = RRF murni)
"""

from __future__ import annotations

import contextvars
import os
import re
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union

from core.log import get_logger
from preprocessing.normalize import (
    NEGATOR_FORMS,
    normalize_text_with_slang,
    strip_negated_tokens,
    tokenize_normalized,
)
from preprocessing.review_text import review_match_text, tokenize_review_for_match
from query.activity_lexicon import (
    ACTIVITY_PILL_KEYS,
    activity_stop_tokens_by_pill,
    activity_terms,
    hidden_gem_typo_re,
    rejection_phrases,
)
from retrieval.bm25 import (
    build_query_tokens,
    score_shops_bm25_review_level,
)
from retrieval.dense import score_reviews_by_id
from retrieval.modes import (
    MODE_DENSE,
    MODE_HYBRID,
    MODE_SPARSE,
    intent_min_candidates,
    normalize_mode,
)

logger = get_logger('recommend')

_TOKEN_RE = re.compile(r'[a-z0-9]+', re.IGNORECASE)
# Cukup untuk bukti pendek yang informatif ("wifi ok"), bukan sampah 1-2 huruf.
_MIN_REVIEW_CHARS = 6
_MIN_ACTIVITY_QUOTE_CHARS = 8
_LEXICAL_WEIGHT = 0.3
_DENSE_WEIGHT = 0.7
# Leksikon aktivitas: data/lexicon/activity_lexicon.json (query/activity_lexicon.py).
_SENTENCE_SPLIT_RE = re.compile(r'(?<=[.!?])\s+|[\n;]+')
_CLAUSE_SPLIT_RE = re.compile(
    r'(?<=[.!?])\s+|'
    r'[\n;]+|'
    r'(?:,|\s+)\s*(?:jika|kalau|namun|sedangkan)\s+',
    re.IGNORECASE,
)


def _lexicon_terms(pill: str) -> Sequence[str]:
    return activity_terms(pill)


def _lexicon_stop_tokens(pill: str) -> frozenset:
    return activity_stop_tokens_by_pill().get(pill, frozenset())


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


def retrieval_top_k() -> int:
    return _env_int('COFIND_RETRIEVAL_TOP_K', 7, min_value=3, max_value=50)


def bm25_document_unit() -> str:
    raw = (os.getenv('COFIND_BM25_UNIT') or 'review').strip().lower()
    return 'shop' if raw == 'shop' else 'review'


def bm25_review_aggregate() -> str:
    raw = (os.getenv('COFIND_BM25_REVIEW_AGGREGATE') or 'sum_top').strip().lower()
    if raw in ('sum_top', 'sum', 'topn', 'top_n'):
        return 'sum_top'
    return 'max'


def bm25_review_top_n() -> int:
    return _env_int('COFIND_BM25_REVIEW_TOP_N', 3, min_value=1, max_value=10)


def retrieval_quality_blend_weight() -> float:
    """Bobot quality pada skor retrieval; 0 = RRF ternormalisasi saja (default)."""
    return _env_float(
        'COFIND_RETRIEVAL_QUALITY_WEIGHT',
        0.0,
        min_value=0.0,
        max_value=1.0,
    )


def dense_max_reviews() -> int:
    return _env_int('COFIND_DENSE_MAX_REVIEWS', 20, min_value=5, max_value=80)


def prompt_review_scan() -> int:
    return _env_int('COFIND_PROMPT_REVIEW_SCAN', 60, min_value=10, max_value=200)


def prompt_review_limit() -> int:
    return _env_int('COFIND_PROMPT_REVIEW_LIMIT', 8, min_value=3, max_value=20)


def _env_flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or '').strip().lower()
    if not raw:
        return default
    return raw in ('1', 'true', 'yes', 'on')


def dense_min_similarity() -> float:
    """
    Ambang skor dense per toko (0 = mati, default). Toko di bawah ambang keluar dari daftar
    peringkat dense saja. Kalibrasi khusus model embedding aktif; persentil E5 lama tidak berlaku.
    """
    return _env_float('COFIND_DENSE_MIN_SIM', 0.0, min_value=0.0, max_value=1.0)


def retrieval_parallel_enabled() -> bool:
    """Lajur BM25 dan dense dijalankan paralel pada strategi hybrid (default: true)."""
    return _env_flag('COFIND_RETRIEVAL_PARALLEL', True)


def dense_use_ann_enabled() -> bool:
    from retrieval.embedding_store import use_pgvector_store

    raw = (os.getenv('COFIND_DENSE_USE_ANN') or '').strip().lower()
    if raw in ('1', 'true', 'yes', 'on'):
        return True
    if raw in ('0', 'false', 'no', 'off'):
        return False
    return use_pgvector_store()


def ann_top_k() -> int:
    return _env_int('COFIND_ANN_TOP_K', 300, min_value=10, max_value=5000)


DENSE_AGGREGATE_MODES = ('topk_mean', 'max', 'topk_decay')
DEFAULT_DENSE_AGGREGATE = 'topk_mean'


def dense_aggregate_mode() -> str:
    raw = (os.getenv('COFIND_DENSE_AGGREGATE') or DEFAULT_DENSE_AGGREGATE).strip().lower()
    return raw if raw in DENSE_AGGREGATE_MODES else DEFAULT_DENSE_AGGREGATE


def dense_top_k() -> int:
    # Default 5: terbaik pada data/eval/dense_aggregate_ablation.json (macro nDCG@7).
    return _env_int('COFIND_DENSE_TOP_K', 5, min_value=1, max_value=10)


def aggregate_shop_similarities(
    sims_by_shop: Dict[str, Sequence[float]],
    *,
    mode: Optional[str] = None,
    k: Optional[int] = None,
) -> Dict[str, float]:
    """
    Skor dense per toko dari kemiripan ulasan-ulasannya.

    - ``topk_mean`` (default): k-max average pooling (Li dkk., 2023, PARADE §1 dan Gbr. 1a),
      yaitu rata-rata kemiripan m ulasan teratas dengan m = min(jumlah ulasan, k). Semua
      ulasan berbobot sama; bentuk khusus Pers. (1) Birch (Akkalyoncu Yilmaz dkk., 2019)
      dengan w_i seragam. Slot kosong tidak ikut dihitung (di-mask, seperti PARADE §4.3),
      jadi toko dengan ulasan < k dirata-rata atas ulasan yang ada.
    - ``max``: kemiripan tertinggi saja (satu ulasan kebetulan cocok bisa mengangkat toko).
    - ``topk_decay`` (ablasi): rata-rata berbobot k ulasan teratas, bobot 1/i, dibagi jumlah
      bobot k slot; slot kosong bernilai 0.
    """
    mode = mode or dense_aggregate_mode()
    k = max(1, int(k or dense_top_k()))
    out: Dict[str, float] = {}
    for pid, sims in (sims_by_shop or {}).items():
        values = sorted((float(s) for s in sims or () if s is not None), reverse=True)
        if not values:
            out[pid] = 0.0
            continue
        if mode == 'max':
            out[pid] = values[0]
            continue
        if mode == 'topk_mean':
            top = values[:k]  # m = min(n, k)
            out[pid] = sum(top) / len(top)
            continue
        weights = [1.0 / (i + 1) for i in range(k)]
        total = sum(w * v for w, v in zip(weights, values[:k]))
        out[pid] = total / sum(weights)
    return out


def tokenize_simple(value: str) -> List[str]:
    """Token alnum lowercase, tanpa kamus slang / stemming."""
    return [t.lower() for t in _TOKEN_RE.findall(str(value or '')) if len(t) > 1]


def tokenize_for_match(value: str) -> List[str]:
    """Token setelah normalisasi slang umum + domain kafe."""
    tokens = tokenize_normalized(value)
    if tokens:
        return tokens
    return tokenize_simple(value)


def review_row_id(review: object):
    if isinstance(review, dict):
        rid = review.get('id')
        return int(rid) if rid is not None else None
    return None


def review_text(review: object) -> str:
    if isinstance(review, dict):
        return str(review.get('text') or review.get('review_text') or '').strip()
    return str(review or '').strip()


def iter_review_clauses(text: str) -> List[str]:
    """Pecah ulasan ke klausa agar caveat keluarga tidak menelan bukti nge-game."""
    raw = re.sub(r'\s+', ' ', str(text or '')).strip()
    if not raw:
        return []
    parts = [p.strip(' ,') for p in _CLAUSE_SPLIT_RE.split(raw) if p and p.strip(' ,')]
    return parts or [raw]


def _sentence_has_rejection_phrase(sentence: str) -> bool:
    raw = str(sentence or '').lower()
    if any(phrase in raw for phrase in rejection_phrases()):
        return True
    norm = normalize_text_with_slang(sentence)
    if not norm:
        return False
    return any(normalize_text_with_slang(phrase) in norm for phrase in rejection_phrases())


def lexical_review_score(
    text: str,
    query_tokens: Sequence[str],
    *,
    review: object = None,
) -> float:
    """Porsi token query yang muncul di ulasan (0..1), termasuk imbuhan ringan."""
    q = [t for t in (query_tokens or []) if t]
    if not q:
        return 0.0
    if review is not None:
        tokens = set(tokenize_review_for_match(review))
    elif not str(text or '').strip():
        return 0.0
    else:
        tokens = set(tokenize_for_match(text))
    if not tokens:
        return 0.0
    unique_q = list(dict.fromkeys(q))

    def hit(query_tok: str) -> bool:
        if len(query_tok) < 3:
            return False
        if query_tok in tokens:
            return True
        if len(query_tok) < 4:
            return False
        for review_tok in tokens:
            if len(review_tok) < 4:
                continue
            if (
                review_tok.startswith(query_tok)
                or query_tok.startswith(review_tok)
                or review_tok.endswith(query_tok)
            ):
                return True
        return False

    hits = sum(1 for tok in unique_q if hit(tok))
    return hits / max(1, len(unique_q))


def _normalize_activity_text(text: str) -> str:
    """Lowercase + hyphen jadi spasi, tanpa kamus slang (mabar tidak boleh jadi 'main bareng')."""
    raw = str(text or '').lower().replace('-', ' ').replace('_', ' ')
    raw = hidden_gem_typo_re().sub('hidden gem', raw)
    return re.sub(r'\s+', ' ', raw).strip()


def compile_activity_matcher(
    activity_pills: Sequence[str],
    *,
    pill_labels: Optional[Dict[str, str]] = None,
    pill_mapping: Optional[Dict[str, dict]] = None,
) -> Dict[str, object]:
    """
    Kompilasi gerbang aktivitas dari terms leksikon (frasa + kata utuh).

    Token pendek hasil pecahan hyphen (nge dari nge-game) sengaja dibuang supaya
    'nge-charge laptop' tidak lolos sebagai bukti bermain game.
    """
    pills = [str(p or '').strip() for p in (activity_pills or []) if str(p or '').strip()]
    labels = pill_labels or {}
    mapping = pill_mapping or {}
    phrases: List[str] = []
    seen_phrases = set()

    def _add_phrase(raw: str):
        phrase = _normalize_activity_text(raw)
        if len(phrase) < 3:
            return
        if phrase in seen_phrases:
            return
        parts = phrase.split()
        if len(parts) == 1 and phrase in stops:
            return
        seen_phrases.add(phrase)
        phrases.append(phrase)

    stops = set()
    words: set = set()
    for pill in pills:
        stops |= _lexicon_stop_tokens(pill)
        for term in _lexicon_terms(pill):
            single = _normalize_activity_text(str(term))
            if single and ' ' not in single:
                words.add(single)

    for pill in pills:
        if pill in ACTIVITY_PILL_KEYS:
            term_sources = list(_lexicon_terms(pill))
        else:
            term_sources = [
                str(kw) for kw in ((mapping.get(pill) or {}).get('review_keywords') or [])
            ]
        if not term_sources:
            _add_phrase(labels.get(pill, pill))
        for raw in term_sources:
            _add_phrase(str(raw))

    bm25_tokens: List[str] = []
    seen_tok = set()
    for phrase in phrases:
        for tok in tokenize_simple(phrase):
            if tok in stops or tok in seen_tok:
                continue
            if len(tok) < 3 and tok not in words:
                continue
            seen_tok.add(tok)
            bm25_tokens.append(tok)
    for tok in sorted(words):
        if tok not in seen_tok and tok not in stops:
            seen_tok.add(tok)
            bm25_tokens.append(tok)

    return {
        'pills': pills,
        'phrases': phrases,
        'words': frozenset(words),
        'stop_tokens': frozenset(stops),
        'bm25_tokens': bm25_tokens,
    }


def activity_text_score(text: str, matcher: Optional[dict]) -> float:
    """
    Skor 0..1 seberapa jelas ulasan membahas aktivitas.
    1.0 = frasa khas atau kata jangkar utuh dari terms.
    """
    if not matcher or not text:
        return 0.0
    normalized = _normalize_activity_text(text)
    if not normalized:
        return 0.0
    tokens = tokenize_simple(normalized)
    token_set = set(tokens)

    best = 0.0
    for phrase in matcher.get('phrases') or []:
        if ' ' in phrase:
            if phrase in normalized:
                best = max(best, 1.0)
        elif phrase in token_set:
            best = max(best, 1.0)
        if best >= 1.0:
            return 1.0

    for tok in tokens:
        if tok in (matcher.get('words') or ()):
            best = max(best, 1.0)
            return 1.0

    return best


def text_has_activity_signal(text: str, matcher: Optional[dict]) -> bool:
    return activity_text_score(text, matcher) > 0


def extract_activity_support_text(
    text: str,
    matcher: Optional[dict] = None,
    activity_tokens: Optional[Sequence[str]] = None,
) -> str:
    """
    Ambil klausa yang mendukung aktivitas yang diminta. Caveat pill lain
    di kalimat terpisah tidak menenggelamkan bukti itu.
    """
    kept = []
    for clause in iter_review_clauses(text):
        if _sentence_has_rejection_phrase(clause):
            continue
        if matcher and matcher.get('pills'):
            if not text_has_activity_signal(clause, matcher):
                continue
        elif activity_tokens:
            if lexical_review_score(clause, activity_tokens) <= 0:
                continue
        else:
            continue
        kept.append(clause)
    return ' '.join(kept).strip()


def text_rejects_requested_activity(
    text: str,
    matcher: Optional[dict] = None,
    activity_tokens: Optional[Sequence[str]] = None,
) -> bool:
    """True hanya jika klausa yang sama menyebut aktivitas dan menolaknya."""
    for clause in iter_review_clauses(text):
        if not _sentence_has_rejection_phrase(clause):
            continue
        if matcher and matcher.get('pills'):
            if text_has_activity_signal(clause, matcher):
                return True
        elif activity_tokens and lexical_review_score(clause, activity_tokens) > 0:
            return True
    return False


def empty_activity_matcher() -> Dict[str, object]:
    return compile_activity_matcher([])


def _usable_reviews(
    reviews: Sequence[object], *, min_chars: int = _MIN_REVIEW_CHARS
) -> List[object]:
    out = []
    seen = set()
    for review in reviews or []:
        text = review_text(review)
        if len(text) < min_chars:
            continue
        key = re.sub(r'\s+', ' ', text).strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(review)
    return out


def _select_reviews_for_embedding(
    reviews: Sequence[object],
    query_tokens: Sequence[str],
    *,
    limit: int,
    primary_tokens: Optional[Sequence[str]] = None,
    activity_matcher: Optional[dict] = None,
) -> List[object]:
    """
    Pilih ulasan yang akan di-encode. Utamakan bukti aktivitas (frasa/kata khas),
    lalu overlap token query, lalu ulasan terbaru. Jangan berhenti saat overlap
    leksikal nol — ulasan bersinonim masih perlu sampai ke embedding.
    """
    usable = _usable_reviews(reviews)
    if len(usable) <= limit:
        return usable

    def rank_key(row: object) -> tuple:
        text = review_text(row)
        activity = activity_text_score(text, activity_matcher)
        primary = lexical_review_score(text, primary_tokens or [], review=row)
        full = lexical_review_score(text, query_tokens, review=row)
        return (activity, primary, full)

    ranked = sorted(usable, key=rank_key, reverse=True)
    return ranked[:limit]


def rank_reviews_for_query(
    reviews: Sequence[object],
    *,
    query_text: str,
    query_tokens: Sequence[str],
    limit: Optional[int] = None,
    scan_limit: Optional[int] = None,
    activity_tokens: Optional[Sequence[str]] = None,
    activity_query_text: str = '',
    attribute_tokens: Optional[Sequence[str]] = None,
    activity_matcher: Optional[dict] = None,
) -> List[object]:
    """
    Urutkan ulasan menurut relevansi. Ulasan yang benar-benar membahas aktivitas
    (nge-game, kerja, …) selalu di depan fasilitas tambahan, supaya kutipan
    'main ML' mengalahkan 'wifi lancar' / 'nge-charge laptop'.
    """
    take = limit if limit is not None else prompt_review_limit()
    scan = scan_limit if scan_limit is not None else prompt_review_scan()
    matcher = activity_matcher or empty_activity_matcher()
    activity_hits = [
        row
        for row in (reviews or [])
        if extract_activity_support_text(
            review_text(row),
            matcher,
            activity_tokens,
        )
        and len(review_text(row)) >= _MIN_ACTIVITY_QUOTE_CHARS
    ]
    usable = _usable_reviews(reviews)
    if not usable and not activity_hits:
        return []
    act_tokens = list(activity_tokens or matcher.get('bm25_tokens') or [])
    attr_tokens = list(attribute_tokens or [])
    pool = _select_reviews_for_embedding(
        usable or activity_hits,
        query_tokens,
        limit=scan,
        primary_tokens=act_tokens,
        activity_matcher=matcher if matcher.get('pills') else None,
    )
    # Jaminan: semua ulasan berbukti aktivitas ikut dinilai, tidak terpotong kuota scan.
    seen_ids = {id(row) for row in pool}
    for row in activity_hits:
        if id(row) not in seen_ids:
            pool.append(row)
            seen_ids.add(id(row))
    texts = [review_text(row) for row in pool]
    review_items = [(review_row_id(row), review_text(row)) for row in pool]
    full_cosines, telemetry = score_reviews_by_id(query_text, review_items)
    if telemetry.get('skipped'):
        logger.debug(f'rank_reviews_for_query dense dilewati: {telemetry.get("skipped")}')
        full_cosines = [0.0] * len(pool)
    act_cosines = full_cosines
    if activity_query_text and activity_query_text != query_text:
        act_cosines, act_tel = score_reviews_by_id(activity_query_text, review_items)
        if act_tel.get('skipped'):
            act_cosines = full_cosines

    scored = []
    for idx, row in enumerate(pool):
        text = texts[idx]
        act_hit = activity_text_score(text, matcher) if matcher.get('pills') else 0.0
        act_lex = (
            act_hit
            if act_hit
            else (lexical_review_score(text, act_tokens, review=row) if act_tokens else 0.0)
        )
        attr_lex = lexical_review_score(text, attr_tokens, review=row) if attr_tokens else 0.0
        full_lex = lexical_review_score(text, query_tokens, review=row)
        act_dense = max(0.0, float(act_cosines[idx]) if idx < len(act_cosines) else 0.0)
        full_dense = max(0.0, float(full_cosines[idx]) if idx < len(full_cosines) else 0.0)
        if matcher.get('pills'):
            combined = 0.45 * act_dense + 0.30 * act_lex + 0.15 * full_dense + 0.10 * attr_lex
            if act_hit > 0:
                combined += 0.45
        else:
            combined = _DENSE_WEIGHT * full_dense + _LEXICAL_WEIGHT * full_lex
        scored.append((combined, act_lex, act_dense, row))
    scored.sort(key=lambda item: (-item[0], -item[1], -item[2]))
    ordered = [row for _, _, _, row in scored]
    if activity_hits:
        hit_ids = {id(row) for row in activity_hits}
        guaranteed = [row for row in ordered if id(row) in hit_ids]
        filler = [row for row in ordered if id(row) not in hit_ids]
        return (guaranteed + filler)[: max(take, len(guaranteed))]
    return ordered[:take]


def sparse_tokens_from_keywords(keywords: Sequence[str]) -> List[str]:
    """
    Token sparse dari keyword free text (frasa LLM / mock eval).
    Pakai tokenize_for_match yang sama dengan korpus ulasan BM25 (slang, colokan→stopkontak, wfc→work from cafe).

    Kata dalam lingkup negasi dibuang per frasa ("tidak berisik" -> []): indeks FTS
    produksi tidak menyimpan negasi, jadi token "berisik" justru menarik toko yang
    ulasannya mengeluhkan bising. Makna negasinya tetap dibawa lajur dense dan needs.
    """
    phrases = [str(k).strip() for k in (keywords or []) if str(k or '').strip()]
    if not phrases:
        return []
    return build_query_tokens(
        [],
        lambda _pill: [],
        search_keywords=phrases,
        tokenize_fn=_tokenize_affirmed,
    )


def _tokenize_affirmed(value: str) -> List[str]:
    """tokenize_for_match tanpa kata yang dinegasi (beserta pemicunya)."""
    return strip_negated_tokens(tokenize_for_match(value))


def build_sparse_query_tokens(
    pills: Sequence[str],
    *,
    pill_labels: Dict[str, str],
    pill_mapping: Dict[str, dict],
) -> List[str]:
    """
    Token BM25 dari review_keywords (query, bukan filter).

    Key pill dan label UI tidak ikut: "Ada musholla" / "Menu Lengkap (Makanan & Minuman)"
    menghasilkan token umum (ada, menu) yang cocok ke hampir semua ulasan.
    Label hanya dipakai bila pill belum punya review_keywords.
    """
    phrases: List[str] = []
    for pill in pills or []:
        keywords = list((pill_mapping.get(pill) or {}).get('review_keywords') or [])
        phrases.extend(keywords or [pill_labels.get(pill, pill)])
    return build_query_tokens(
        [],
        lambda _pill: [],
        search_keywords=phrases,
        tokenize_fn=tokenize_for_match,
    )


_DENSE_DEFINITION_CHARS = 180


def _dense_definition_snippet(text: str, limit: int = _DENSE_DEFINITION_CHARS) -> str:
    """Ambil kalimat pertama definisi, dipotong agar embedding tidak stuffed."""
    cleaned = re.sub(r'\s+', ' ', str(text or '')).strip()
    if not cleaned:
        return ''
    sentence = re.split(r'(?<=[.!?])\s+', cleaned, maxsplit=1)[0].strip()
    if len(sentence) > limit:
        sentence = sentence[: max(0, limit - 1)].rstrip() + '…'
    return sentence


def build_dense_query_text(
    pills: Sequence[str],
    *,
    pill_labels: Dict[str, str],
    pill_mapping: Optional[Dict[str, dict]] = None,
) -> str:
    """
    Teks dense per pill: dense_query, fallback potongan definition, lalu label.

    Tanpa awalan bersama ("Cari coffee shop yang cocok untuk ..."): awalan itu
    mendominasi vektor sehingga query antar-atribut nyaris identik (cosine ~0.91).
    negative_scope tidak pernah masuk dense.
    """
    mapping = pill_mapping or {}
    chunks = []
    for pill in pills or []:
        if not pill:
            continue
        spec = mapping.get(pill) or {}
        text = str(spec.get('dense_query') or '').strip()
        if not text:
            text = _dense_definition_snippet(spec.get('definition') or '')
        if not text:
            text = str(pill_labels.get(pill, pill) or pill).strip()
        if text:
            chunks.append(text)
    return '. '.join(chunks)


def _score_shops_dense_maxpool(
    profiles: Sequence[dict],
    query_text: str,
    *,
    query_tokens: Optional[Sequence[str]] = None,
    primary_tokens: Optional[Sequence[str]] = None,
    activity_matcher: Optional[dict] = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """
    Skor dense per toko dari cosine ulasan-ulasannya (fallback non-ANN), diagregasi
    dengan aggregate_shop_similarities (rata-rata top-k, max, atau top-k berbobot).
    Paling banyak `dense_max_reviews` ulasan per toko yang di-encode.
    `primary_tokens` (biasanya token aktivitas) diutamakan saat memilih ulasan.
    """
    cap = dense_max_reviews()
    owners: List[str] = []
    documents: List[str] = []
    owner_review_ids: List[Optional[int]] = []
    reviews_per_shop: Dict[str, int] = {}
    primary = list(primary_tokens) if primary_tokens is not None else list(query_tokens or [])

    for profile in profiles or []:
        pid = str(profile.get('place_id') or '').strip()
        if not pid:
            continue
        selected = _select_reviews_for_embedding(
            profile.get('reviews') or [],
            query_tokens or [],
            limit=cap,
            primary_tokens=primary,
            activity_matcher=activity_matcher,
        )
        if not selected:
            reviews_per_shop[pid] = 0
            continue
        kept_docs = []
        kept_ids: List[Optional[int]] = []
        for row in selected:
            kept = review_text(row)
            if len(kept) < _MIN_REVIEW_CHARS:
                continue
            kept_docs.append(kept)
            kept_ids.append(review_row_id(row))
        if not kept_docs:
            reviews_per_shop[pid] = 0
            continue
        reviews_per_shop[pid] = len(kept_docs)
        for kept, rid in zip(kept_docs, kept_ids):
            owners.append(pid)
            documents.append(kept)
            owner_review_ids.append(rid)

    agg_mode = dense_aggregate_mode()
    agg_k = dense_top_k()
    telemetry: Dict[str, object] = {
        'shops': len(reviews_per_shop),
        'reviews_embedded': len(documents),
        'max_reviews_per_shop': cap,
        'pool': 'maxpool' if agg_mode == 'max' else 'maxpool_topk',
        'dense_aggregate': agg_mode,
        'dense_top_k': agg_k,
    }
    if not documents:
        telemetry['skipped'] = 'no_reviews'
        return {pid: 0.0 for pid in reviews_per_shop}, telemetry

    review_items = [(owner_review_ids[i], documents[i]) for i in range(len(documents))]
    raw_list, doc_telemetry = score_reviews_by_id(query_text, review_items)
    telemetry.update(doc_telemetry)

    sims_by_shop: Dict[str, List[float]] = {pid: [] for pid in reviews_per_shop}
    for idx, pid in enumerate(owners):
        score = float(raw_list[idx]) if idx < len(raw_list) else 0.0
        sims_by_shop.setdefault(pid, []).append(score)
    return aggregate_shop_similarities(sims_by_shop, mode=agg_mode, k=agg_k), telemetry


def _score_shops_dense_ann(
    profiles: Sequence[dict],
    query_text: str,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """
    Dense via pgvector: k ulasan terdekat PER TOKO (jarak eksak, bukan LIMIT global HNSW),
    sehingga setiap toko kandidat dinilai dari ulasannya sendiri.
    """
    from retrieval.dense import embed_query_vector
    from retrieval.embedding_store import ann_search_reviews

    place_ids: List[str] = []
    for profile in profiles or []:
        pid = str(profile.get('place_id') or '').strip()
        if pid:
            place_ids.append(pid)
    agg_mode = dense_aggregate_mode()
    agg_k = dense_top_k()
    best: Dict[str, float] = {pid: 0.0 for pid in place_ids}
    telemetry: Dict[str, object] = {
        'pool': 'pgvector_per_shop',
        'store': 'pgvector',
        'shops': len(best),
        'ann_top_k': ann_top_k(),
        'dense_aggregate': agg_mode,
        'dense_top_k': agg_k,
        'reviews_embedded': 0,
        'ann_reviews': 0,
    }
    if not place_ids or not (query_text or '').strip():
        telemetry['skipped'] = 'no_input'
        return best, telemetry
    q, _ = embed_query_vector(query_text)
    if q is None:
        telemetry['skipped'] = 'query_encode_failed'
        return best, telemetry
    # Peringkat eksak per toko untuk kedua mode (max = k 1): ANN HNSW + filter place_id bisa
    # melewatkan toko yang ulasannya tidak masuk ~ef_search tetangga global.
    rows, ann_tel = ann_search_reviews(
        q,
        place_ids,
        limit=ann_top_k(),
        per_place_k=1 if agg_mode == 'max' else agg_k,
    )
    telemetry['ann_ms'] = ann_tel.get('ann_ms')
    if ann_tel.get('error'):
        telemetry['ann_error'] = ann_tel.get('error')
    sims_by_shop: Dict[str, List[float]] = {pid: [] for pid in place_ids}
    for row in rows:
        pid = str(row.get('place_id') or '')
        if pid:
            sims_by_shop.setdefault(pid, []).append(float(row.get('similarity') or 0.0))
    best.update(aggregate_shop_similarities(sims_by_shop, mode=agg_mode, k=agg_k))
    n_rows = int(ann_tel.get('rows_returned') or len(rows))
    telemetry['reviews_embedded'] = n_rows
    telemetry['ann_reviews'] = n_rows
    telemetry['shops_without_reviews'] = sum(1 for v in sims_by_shop.values() if not v)
    return best, telemetry


def score_shops_dense(
    profiles: Sequence[dict],
    query_text: str,
    *,
    query_tokens: Optional[Sequence[str]] = None,
    primary_tokens: Optional[Sequence[str]] = None,
    activity_matcher: Optional[dict] = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Dense per toko: ANN pgvector (scoped) bila aktif, else encode ulasan (fallback); agregasi per env."""
    if dense_use_ann_enabled():
        ann_best, ann_telemetry = _score_shops_dense_ann(profiles, query_text)
        ann_error = ann_telemetry.get('ann_error')
        ann_reviews = int(ann_telemetry.get('ann_reviews') or 0)
        if not ann_error and ann_reviews > 0:
            return ann_best, ann_telemetry
        ann_telemetry['fallback'] = 'maxpool'
        logger.debug(
            'ANN dense fallback ke max-pool: error=%s ann_reviews=%s',
            ann_error,
            ann_reviews,
        )
    return _score_shops_dense_maxpool(
        profiles,
        query_text,
        query_tokens=query_tokens,
        primary_tokens=primary_tokens,
        activity_matcher=activity_matcher,
    )


def activity_signal_tokens(
    tokens: Sequence[str],
    activity_pills: Optional[Sequence[str]] = None,
) -> List[str]:
    """Buang token generik agar gerbang/kutipan aktivitas tidak tertipu 'nongkrong'/'nge'."""
    stops = set()
    words: set = set()
    for pill in activity_pills or []:
        stops |= _lexicon_stop_tokens(pill)
        for term in _lexicon_terms(pill):
            single = _normalize_activity_text(str(term))
            if single and ' ' not in single:
                words.add(single)
    out = []
    seen = set()
    for tok in tokens or []:
        if not tok or tok in stops or tok in seen:
            continue
        if len(tok) < 3 and tok not in words:
            continue
        seen.add(tok)
        out.append(tok)
    return out


def shop_has_activity_signal(
    reviews: Sequence[object],
    activity_tokens: Sequence[str],
    phrases: Optional[Sequence[str]] = None,
    activity_matcher: Optional[dict] = None,
    *,
    place_id: Optional[str] = None,
) -> bool:
    matcher = activity_matcher
    if matcher:
        for row in reviews or []:
            if extract_activity_support_text(review_text(row), matcher, activity_tokens):
                return True
        return False
    if shop_activity_lexical_max(reviews, activity_tokens, activity_matcher=None) > 0:
        return True
    needles = [p for p in (phrases or []) if p]
    if not needles:
        return False
    norm_needles = [normalize_text_with_slang(p) for p in needles]
    for row in reviews or []:
        raw = review_text(row)
        if not raw:
            continue
        lowered = raw.lower()
        if any(p in lowered for p in needles):
            return True
        norm = review_match_text(row)
        if any(np and np in norm for np in norm_needles):
            return True
    return False


def shop_activity_lexical_max(
    reviews: Sequence[object],
    activity_tokens: Sequence[str],
    activity_matcher: Optional[dict] = None,
) -> float:
    """Skor leksikal aktivitas tertinggi di seluruh ulasan toko (tanpa embedding)."""
    best = 0.0
    for row in reviews or []:
        text = review_text(row)
        if activity_matcher:
            best = max(best, activity_text_score(text, activity_matcher))
        else:
            best = max(best, lexical_review_score(text, activity_tokens, review=row))
        if best >= 1.0:
            break
    return best


def text_matches_tokens(text: str, tokens: Sequence[str], *, review: object = None) -> bool:
    return lexical_review_score(text, tokens, review=review) > 0


def compute_pill_coverage(
    texts: Sequence[str],
    pills: Sequence[str],
    *,
    pill_labels: Dict[str, str],
    pill_mapping: Dict[str, dict],
    activity_pills: Optional[Sequence[str]] = None,
) -> Tuple[List[str], List[str]]:
    """Pill yang disebut di kumpulan teks vs yang belum."""
    covered = []
    uncovered = []
    activity_set = set(activity_pills or [])
    for pill in pills or []:
        if pill in activity_set:
            matcher = compile_activity_matcher(
                [pill],
                pill_labels=pill_labels,
                pill_mapping=pill_mapping,
            )
            hit = any(text_has_activity_signal(str(text or ''), matcher) for text in texts)
        else:
            tokens = build_sparse_query_tokens(
                [pill],
                pill_labels=pill_labels,
                pill_mapping=pill_mapping,
            )
            hit = any(text_matches_tokens(str(text or ''), tokens) for text in texts)
        if hit:
            covered.append(pill)
        else:
            uncovered.append(pill)
    return covered, uncovered


def blend_rrf_norm_with_quality(
    rrf_score: float,
    max_rrf: float,
    quality_raw=None,
    *,
    quality_weight: Optional[float] = None,
) -> tuple:
    """
    Normalisasi skor RRF mentah; blend opsional dengan skor kualitas toko.
    Default: RRF murni (COFIND_RETRIEVAL_QUALITY_WEIGHT=0).
    """
    rrf_norm = (rrf_score / max_rrf) if max_rrf > 0 else 0.0
    weight = retrieval_quality_blend_weight() if quality_weight is None else float(quality_weight)
    weight = max(0.0, min(1.0, weight))
    try:
        quality_s = None if quality_raw is None else float(quality_raw)
    except (TypeError, ValueError):
        quality_s = None
    if quality_s is None or weight <= 0.0:
        return rrf_norm, rrf_norm, None
    total = (1.0 - weight) * rrf_norm + weight * quality_s
    return rrf_norm, total, quality_s


def rrf_k_constant() -> int:
    return _env_int('COFIND_RRF_K', 60, min_value=1, max_value=1000)


def rrf_pool_size() -> int:
    return _env_int('COFIND_RRF_POOL_SIZE', 50, min_value=5, max_value=500)


def rrf_tie_mode() -> str:
    """
    Peringkat untuk skor seri dalam satu lajur RRF.

    ``average`` (default): toko dengan skor sama mendapat rata-rata posisi yang mereka
    tempati (fractional ranking), jadi urutan muat profil tidak ikut menentukan skor RRF.
    ``order``: perilaku lama, rank = urutan masukan; hanya untuk ablasi.
    """
    raw = (os.getenv('COFIND_RRF_TIES') or 'average').strip().lower()
    return 'order' if raw == 'order' else 'average'


def score_bm25_for_hybrid_retrieval(
    profiles: Sequence[dict],
    query_tokens: Sequence[str],
    *,
    expansion_tokens: Optional[Sequence[str]] = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """
    Skor lajur sparse untuk Fase 2: default BM25 per-ulasan + agregasi ke toko.
    Postgres FTS (ts_rank_cd per toko, bukan BM25) hanya dipakai bila COFIND_BM25_UNIT=shop
    dan COFIND_BM25_BACKEND=postgres.

    `expansion_tokens`: BM25 memory (bobot rendah) atau Postgres FTS (OR pada tsquery).
    """
    meta: Dict[str, object] = {}
    clean_tokens = [str(t).strip() for t in (query_tokens or []) if str(t or '').strip()]
    clean_expansion = [str(t).strip() for t in (expansion_tokens or []) if str(t or '').strip()]
    place_ids = [
        str(p.get('place_id') or '').strip()
        for p in (profiles or [])
        if str(p.get('place_id') or '').strip()
    ]
    meta['bm25_shops'] = len(place_ids)
    meta['bm25_unit'] = bm25_document_unit()
    if not clean_tokens:
        return {pid: 0.0 for pid in place_ids}, meta

    unit = bm25_document_unit()
    from retrieval.fts import postgres_fts_enabled, score_shops_fts

    if unit == 'review' or not postgres_fts_enabled():
        if unit == 'review' and postgres_fts_enabled():
            meta['bm25_postgres_skipped'] = 'postgres FTS shop-level; pakai memory per-ulasan'
        from query.expansion import query_expansion_weight

        bm25_raw, bm25_meta = score_shops_bm25_review_level(
            profiles,
            clean_tokens,
            tokenize_for_match,
            aggregate=bm25_review_aggregate(),
            top_n=bm25_review_top_n(),
            expansion_tokens=clean_expansion,
            expansion_weight=query_expansion_weight(),
        )
        meta['bm25_backend'] = 'memory_review'
        meta['bm25_review'] = bm25_meta
        return bm25_raw, meta

    meta['bm25_backend'] = 'postgres'
    meta['bm25_query_expansion_terms'] = len(clean_expansion)
    return score_shops_fts(
        place_ids,
        clean_tokens,
        expansion_tokens=clean_expansion,
    ), meta


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Union[Sequence[str], Mapping]],
    *,
    k: Optional[int] = None,
) -> Dict[str, float]:
    """
    RRF (Cormack, Clarke & Büttcher 2009): RRFscore(d) = sum_r 1/(k + rank_r(d)).

    Tiap lajur berupa daftar place_id terurut (rank = posisi, mulai 1) atau mapping
    place_id -> rank. Mapping dipakai untuk skor seri: semua anggota kelompok seri
    mendapat rank yang sama, bisa pecahan (mis. 2.5; lihat ``_tie_aware_ranks``).
    """
    k_value = k if k is not None else rrf_k_constant()
    scores: Dict[str, float] = {}
    for ranked in ranked_lists or []:
        if isinstance(ranked, Mapping):
            pairs = ranked.items()
        else:
            pairs = ((doc_id, rank) for rank, doc_id in enumerate(ranked or [], start=1))
        for doc_id, rank in pairs:
            key = str(doc_id or '').strip()
            if not key:
                continue
            scores[key] = scores.get(key, 0.0) + 1.0 / (k_value + float(rank))
    return dict(sorted(scores.items(), key=lambda kv: -kv[1]))


def _score_key(value: object) -> float:
    """Kunci pembanding skor; pembulatan mencegah galat floating point memecah skor seri."""
    return round(float(value or 0.0), 9)


def _tie_aware_ranks(
    ordered: Sequence[str],
    key_of: Callable[[str], object],
    pool_size: int,
) -> Dict[str, float]:
    """
    place_id -> rank (mulai 1) untuk daftar yang sudah terurut menurun menurut ``key_of``.

    Mode ``average``: anggota kelompok seri mendapat rata-rata posisi yang mereka tempati,
    mis. tiga toko seri di posisi 1-3 semuanya rank 2. Kelompok seri yang dimulai di dalam
    pool diikutkan utuh, jadi batas pool tidak memotong seri secara sembarang.
    Mode ``order``: rank = posisi (perilaku lama).
    """
    if pool_size <= 0:
        return {}
    if rrf_tie_mode() == 'order':
        return {pid: float(pos) for pos, pid in enumerate(ordered[:pool_size], start=1)}
    ranks: Dict[str, float] = {}
    total = len(ordered)
    start = 0
    while start < total and start < pool_size:
        key = key_of(ordered[start])
        end = start
        while end + 1 < total and key_of(ordered[end + 1]) == key:
            end += 1
        shared_rank = (start + end) / 2.0 + 1.0
        for pid in ordered[start : end + 1]:
            ranks[pid] = shared_rank
        start = end + 1
    return ranks


def _lane_ranks(
    raw_scores: Dict[str, float],
    profiles_by_pid: Dict[str, dict],
    pool_size: int,
) -> Dict[str, float]:
    """Peringkat satu lajur dari skor mentah; toko dengan skor ≈ 0 tidak masuk lajur."""

    def key_of(pid: str) -> float:
        return _score_key(raw_scores.get(pid))

    ordered = sorted(
        (pid for pid in profiles_by_pid if float(raw_scores.get(pid) or 0.0) > 1e-9),
        key=key_of,
        reverse=True,
    )
    return _tie_aware_ranks(ordered, key_of, pool_size)


def _resolve_retrieval_mode(
    retrieval_mode: Optional[str],
    clean_tokens: Sequence[str],
    dense_text: str,
    telemetry: Dict[str, object],
) -> str:
    """Strategi yang diminta; lajur tanpa input tidak bisa dipakai sendirian → hybrid."""
    mode = normalize_mode(retrieval_mode)
    if mode == MODE_SPARSE and not clean_tokens:
        mode = MODE_HYBRID
        telemetry['strategy_override'] = 'sparse_without_tokens'
    if mode == MODE_DENSE and not dense_text:
        mode = MODE_HYBRID
        telemetry['strategy_override'] = 'dense_without_query'
    return mode


def _run_bm25_lane(
    profiles: Sequence[dict],
    clean_tokens: Sequence[str],
    expansion_tokens: Optional[Sequence[str]],
    telemetry: Dict[str, object],
) -> Dict[str, float]:
    """Lajur sparse: skor BM25 per toko (expansion berbobot lebih rendah)."""
    raw: Dict[str, float] = {}
    started = time.perf_counter()
    try:
        expansion = list(expansion_tokens or [])
        telemetry['bm25_query_expansion'] = expansion
        if expansion:
            raw, bm25_meta = score_bm25_for_hybrid_retrieval(
                profiles,
                clean_tokens,
                expansion_tokens=expansion,
            )
        else:
            raw, bm25_meta = score_bm25_for_hybrid_retrieval(profiles, clean_tokens)
        telemetry.update(bm25_meta)
    except Exception as err:
        logger.warning(f'BM25 retrieval gagal: {err}')
        telemetry['bm25_error'] = str(err)[:200]
    telemetry['bm25_ms'] = round((time.perf_counter() - started) * 1000.0, 1)
    return raw


def _run_dense_lane(
    profiles: Sequence[dict],
    dense_text: str,
    query_tokens: Sequence[str],
    primary_tokens: Sequence[str],
    activity_matcher: Optional[dict],
    telemetry: Dict[str, object],
) -> Dict[str, float]:
    """Lajur dense: kemiripan embedding kueri dengan ulasan, diagregasi per toko."""
    started = time.perf_counter()
    raw, dense_telemetry = score_shops_dense(
        profiles,
        dense_text,
        query_tokens=query_tokens,
        primary_tokens=primary_tokens,
        activity_matcher=activity_matcher,
    )
    telemetry['dense'] = dense_telemetry
    telemetry['dense_ms'] = round((time.perf_counter() - started) * 1000.0, 1)
    return raw


def _run_lanes(
    mode: str,
    run_bm25: Callable[[], Dict[str, float]],
    run_dense: Callable[[], Dict[str, float]],
    telemetry: Dict[str, object],
) -> Tuple[Dict[str, float], Dict[str, float], List[str]]:
    """Jalankan lajur sesuai strategi; pada hybrid keduanya bisa paralel."""
    bm25_raw: Dict[str, float] = {}
    dense_raw: Dict[str, float] = {}
    lanes_run: List[str] = []
    lanes_started = time.perf_counter()
    if mode == MODE_HYBRID and retrieval_parallel_enabled():
        # Kedua lajur hampir seluruhnya menunggu jaringan (DB / API embedding) dan tidak
        # saling bergantung, jadi dijalankan bersamaan. Konteks disalin per tugas supaya
        # budget encode per request (contextvar) tetap berlaku di thread pekerja.
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix='retrieval-lane') as pool:
            bm25_future = pool.submit(contextvars.copy_context().run, run_bm25)
            dense_future = pool.submit(contextvars.copy_context().run, run_dense)
            bm25_raw = bm25_future.result()
            dense_raw = dense_future.result()
        lanes_run.extend(('bm25', 'dense'))
        telemetry['lanes_parallel'] = True
    else:
        if mode in (MODE_SPARSE, MODE_HYBRID):
            bm25_raw = run_bm25()
            lanes_run.append('bm25')
        if mode in (MODE_DENSE, MODE_HYBRID):
            dense_raw = run_dense()
            lanes_run.append('dense')
        telemetry['lanes_parallel'] = False
    telemetry['lanes_wall_ms'] = round((time.perf_counter() - lanes_started) * 1000.0, 1)
    return bm25_raw, dense_raw, lanes_run


def _dense_lane_ranks(
    raw: Dict[str, float],
    profiles_by_pid: Dict[str, dict],
    pool_size: int,
    telemetry: Dict[str, object],
) -> Dict[str, float]:
    """Peringkat lajur dense setelah ambang kemiripan minimum (bila diaktifkan)."""
    # Ambang hanya menyaring daftar peringkat dense; skor mentah tetap dilaporkan di
    # score_detail, dan lajur BM25/aktivitas/atribut tidak tersentuh.
    floor = dense_min_similarity()
    if floor > 0:
        kept = {pid: s for pid, s in raw.items() if float(s or 0.0) >= floor}
        telemetry['dense_min_sim'] = floor
        telemetry['dense_below_floor'] = sum(
            1 for s in raw.values() if 1e-9 < float(s or 0.0) < floor
        )
        raw = kept
    return _lane_ranks(raw, profiles_by_pid, pool_size)


def _record_strategy(
    mode: str,
    fallback: bool,
    lanes_run: List[str],
    min_candidates: int,
    telemetry: Dict[str, object],
) -> str:
    """Catat strategi efektif di telemetri; fallback berarti hybrid."""
    effective_mode = MODE_HYBRID if fallback else mode
    telemetry['retrieval_strategy'] = effective_mode
    telemetry['strategy_fallback'] = fallback
    telemetry['lanes_run'] = lanes_run
    telemetry['strategy_min_candidates'] = min_candidates
    if effective_mode == MODE_SPARSE:
        telemetry['mode'] = 'sparse_only'
    elif effective_mode == MODE_DENSE:
        telemetry['mode'] = 'dense_only'
    return effective_mode


def _activity_lane_ranks(
    profiles_by_pid: Dict[str, dict],
    activity_tokens: Sequence[str],
    activity_phrases: Sequence[str],
    activity_matcher: dict,
    pool_size: int,
    telemetry: Dict[str, object],
) -> Dict[str, float]:
    """Lajur aktivitas: toko dengan bukti aktivitas di ulasan, diurutkan skor leksikal."""
    lex_scores: Dict[str, float] = {}
    for pid, profile in profiles_by_pid.items():
        reviews = profile.get('reviews') or []
        if not shop_has_activity_signal(
            reviews,
            activity_tokens,
            activity_phrases,
            activity_matcher=activity_matcher,
            place_id=pid,
        ):
            continue
        lex_scores[pid] = shop_activity_lexical_max(
            reviews,
            activity_tokens,
            activity_matcher=activity_matcher,
        )

    def key_of(pid: str) -> float:
        return _score_key(lex_scores[pid])

    ranks = _tie_aware_ranks(sorted(lex_scores, key=key_of, reverse=True), key_of, pool_size)
    telemetry['activity_lex_matched'] = len(ranks)
    return ranks


def _attribute_lane_ranks(
    profiles_by_pid: Dict[str, dict],
    attribute_pills: Sequence[str],
    pill_mapping: Optional[Dict[str, dict]],
    pool_size: int,
    telemetry: Dict[str, object],
) -> Dict[str, float]:
    """Lajur atribut: toko dengan bukti fasilitas yang diminta, setara lajur aktivitas."""
    # Bukti dari ulasan; untuk 24 jam juga dari jam buka profil.
    attr_scores, attr_hits = attribute_evidence_scores(
        profiles_by_pid,
        attribute_pills,
        pill_mapping or {},
    )

    # Cakupan sama dipecah jumlah ulasan berbukti; seri hanya bila keduanya sama.
    def key_of(pid: str) -> Tuple[float, int]:
        return (_score_key(attr_scores[pid]), int(attr_hits.get(pid, 0)))

    ranks = _tie_aware_ranks(sorted(attr_scores, key=key_of, reverse=True), key_of, pool_size)
    telemetry['attribute_lane_matched'] = len(ranks)
    return ranks


def _build_scored_candidates(
    rrf_scores: Dict[str, float],
    profiles_by_pid: Dict[str, dict],
    bm25_raw: Dict[str, float],
    dense_raw: Dict[str, float],
    quality_by_place: Dict[str, Optional[float]],
    *,
    pills: Optional[Sequence[str]],
    activity_pills: Optional[Sequence[str]],
    attribute_pills: Optional[Sequence[str]],
) -> List[dict]:
    """Kandidat berperingkat dari skor RRF, dengan rincian skor tiap lajur."""
    pill_list = list(pills or [])
    attr_list = list(attribute_pills or [])

    # RRF mentah ~1/(k+rank) ≈ 0.016–0.033; dinormalisasi ke rrf_norm. Blend quality
    # hanya jika COFIND_RETRIEVAL_QUALITY_WEIGHT > 0 (default: RRF murni).
    max_rrf = max(rrf_scores.values(), default=0.0)

    scored = []
    for pid, rrf_score in rrf_scores.items():
        profile = profiles_by_pid.get(pid)
        if not profile:
            continue
        rrf_norm, total, quality_s = blend_rrf_norm_with_quality(
            rrf_score,
            max_rrf,
            quality_by_place.get(pid),
        )

        scored.append(
            {
                'place_id': pid,
                'name': profile.get('name') or '',
                'score': round(total, 6),
                'profile': profile,
                'score_detail': {
                    'bm25_raw': round(float(bm25_raw.get(pid) or 0.0), 4),
                    'bm25_score': round(float(bm25_raw.get(pid) or 0.0), 4),
                    'dense_raw': round(float(dense_raw.get(pid) or 0.0), 4),
                    'dense_score': round(float(dense_raw.get(pid) or 0.0), 4),
                    'rrf_score': round(rrf_score, 6),
                    'rrf_norm': round(rrf_norm, 4),
                    'activity_combo': round(rrf_norm, 4),
                    'attribute_bm25': 0.0,
                    'quality_score': None if quality_s is None else round(quality_s, 4),
                    'retrieval_score': round(total, 4),
                    'total_score': round(total, 4),
                    'covered_pills': [],
                    'uncovered_pills': list(pill_list),
                    'activity_pills': list(activity_pills or []),
                    'attribute_pills': list(attr_list),
                },
            }
        )

    scored.sort(
        key=lambda item: (
            -item['score'],
            -float((item.get('score_detail') or {}).get('rrf_score') or 0.0),
        )
    )
    return scored


def _hybrid_retrieve_rrf_core(
    profiles: Sequence[dict],
    *,
    bm25_tokens: Sequence[str],
    dense_query_text: str,
    quality_by_place: Optional[Dict[str, Optional[float]]] = None,
    top_k: Optional[int] = None,
    dense_query_tokens: Optional[Sequence[str]] = None,
    dense_primary_tokens: Optional[Sequence[str]] = None,
    activity_matcher: Optional[dict] = None,
    query_tokens_out: Sequence[str],
    query_text_out: str,
    activity_tokens_out: Sequence[str],
    attribute_tokens_out: Sequence[str],
    activity_query_text_out: str,
    activity_matcher_out: dict,
    telemetry: Dict[str, object],
    pills: Optional[Sequence[str]] = None,
    pill_labels: Optional[Dict[str, str]] = None,
    pill_mapping: Optional[Dict[str, dict]] = None,
    attribute_pills: Optional[Sequence[str]] = None,
    activity_pills: Optional[Sequence[str]] = None,
    activity_tokens_for_gate: Optional[Sequence[str]] = None,
    activity_phrase_list: Optional[Sequence[str]] = None,
    bm25_expansion_tokens: Optional[Sequence[str]] = None,
    retrieval_mode: Optional[str] = None,
) -> Dict[str, object]:
    """
    Retrieval berbasis RRF. Pipeline selalu memakai ``hybrid`` (BM25 + dense/ANN → RRF);
    mode ``sparse`` dan ``dense`` hanya dipakai untuk ablation (lihat retrieval/modes.py).

    Mode satu lajur yang menghasilkan kandidat < ``intent_min_candidates()``
    otomatis dilengkapi lajur lain (fallback ke hybrid).

    Bila query punya pill aktivitas: toko dengan bukti aktivitas di ulasan menjadi
    daftar peringkat tambahan (leksikal) yang ikut digabung di RRF (sparse/hybrid).
    `bm25_expansion_tokens` = query expansion (bobot lebih rendah, BM25 saja).
    """
    limit = top_k if top_k is not None else retrieval_top_k()
    quality_by_place = quality_by_place or {}
    clean_tokens = [str(t).strip() for t in (bm25_tokens or []) if str(t or '').strip()]
    dense_text = str(dense_query_text or '').strip()
    pool_size = rrf_pool_size()
    use_activity_rrf = bool(list(activity_pills or [])) and bool(activity_matcher)
    act_matcher = activity_matcher if use_activity_rrf else None

    # 1. Strategi retrieval + telemetri dasar.
    mode = _resolve_retrieval_mode(retrieval_mode, clean_tokens, dense_text, telemetry)
    telemetry.setdefault('mode', 'hybrid_rrf')
    telemetry.setdefault('rrf_k', rrf_k_constant())
    telemetry.setdefault('rrf_pool_size', pool_size)
    telemetry.setdefault('rrf_ties', rrf_tie_mode())
    telemetry['activity_rrf'] = use_activity_rrf and mode != MODE_DENSE
    telemetry['retrieval_strategy_requested'] = normalize_mode(retrieval_mode)

    profiles_by_pid: Dict[str, dict] = {}
    for profile in profiles or []:
        pid = str(profile.get('place_id') or '').strip()
        if pid:
            profiles_by_pid[pid] = profile

    # 2. Lajur BM25 (sparse) dan dense.
    dense_q_tokens = list(dense_query_tokens or clean_tokens)
    dense_primary = list(dense_primary_tokens or dense_q_tokens)

    def run_bm25() -> Dict[str, float]:
        return _run_bm25_lane(profiles, clean_tokens, bm25_expansion_tokens, telemetry)

    def run_dense() -> Dict[str, float]:
        return _run_dense_lane(
            profiles, dense_text, dense_q_tokens, dense_primary, act_matcher, telemetry
        )

    bm25_raw, dense_raw, lanes_run = _run_lanes(mode, run_bm25, run_dense, telemetry)
    bm25_ranks = _lane_ranks(bm25_raw, profiles_by_pid, pool_size)
    dense_ranks = _dense_lane_ranks(dense_raw, profiles_by_pid, pool_size, telemetry)

    # 3. Pengaman akurasi: lajur tunggal yang terlalu sedikit kandidat → lengkapi lajur lain.
    min_candidates = min(intent_min_candidates(limit), len(profiles_by_pid) or 0)
    fallback = False
    if mode == MODE_SPARSE and len(bm25_ranks) < min_candidates:
        dense_raw = run_dense()
        dense_ranks = _dense_lane_ranks(dense_raw, profiles_by_pid, pool_size, telemetry)
        lanes_run.append('dense')
        fallback = True
    elif mode == MODE_DENSE and len(dense_ranks) < min_candidates:
        bm25_raw = run_bm25()
        bm25_ranks = _lane_ranks(bm25_raw, profiles_by_pid, pool_size)
        lanes_run.append('bm25')
        fallback = True
    effective_mode = _record_strategy(mode, fallback, lanes_run, min_candidates, telemetry)
    telemetry['bm25_matched'] = len(bm25_ranks)
    telemetry['dense_matched'] = len(dense_ranks)

    # 4. Lajur tambahan: aktivitas (leksikal) dan atribut (fasilitas).
    lane_ranks: List[Dict[str, float]] = [r for r in (bm25_ranks, dense_ranks) if r]
    if use_activity_rrf and act_matcher and effective_mode != MODE_DENSE:
        activity_ranks = _activity_lane_ranks(
            profiles_by_pid,
            list(activity_tokens_for_gate or []),
            list(activity_phrase_list or []),
            act_matcher,
            pool_size,
            telemetry,
        )
        if activity_ranks:
            lane_ranks.append(activity_ranks)
    if attribute_pills:
        attribute_ranks = _attribute_lane_ranks(
            profiles_by_pid, attribute_pills, pill_mapping, pool_size, telemetry
        )
        if attribute_ranks:
            lane_ranks.append(attribute_ranks)

    # 5. Fusi RRF lalu rakit kandidat.
    rrf_scores = reciprocal_rank_fusion(lane_ranks)
    telemetry['rrf_candidates'] = len(rrf_scores)
    scored = _build_scored_candidates(
        rrf_scores,
        profiles_by_pid,
        bm25_raw,
        dense_raw,
        quality_by_place,
        pills=pills,
        activity_pills=activity_pills,
        attribute_pills=attribute_pills,
    )
    telemetry['kept_with_signal'] = len(scored)

    return {
        'candidates': scored[:limit],
        'query_tokens': list(query_tokens_out),
        'query_text': query_text_out,
        'activity_tokens': list(activity_tokens_out),
        'attribute_tokens': list(attribute_tokens_out),
        'activity_query_text': activity_query_text_out,
        'activity_matcher': activity_matcher_out,
        'telemetry': telemetry,
    }


# --------------------------------------------------------------------------
# Lajur atribut (pill fasilitas)
# --------------------------------------------------------------------------

ATTRIBUTE_HIT_CAP = 3  # 3 ulasan berbukti = cakupan penuh satu atribut
_ATTR_NEGATORS = NEGATOR_FORMS | frozenset('kurang belum tanpa bukan no not'.split())
_ATTR_NEG_WINDOW = 3


def attribute_phrases(pill: str, pill_mapping: Dict[str, dict]) -> List[str]:
    """Frasa bukti satu pill fasilitas: review_keywords + ekspansi kueri kurasi."""
    from query.expansion import pill_expansion_phrases

    phrases = list((pill_mapping.get(pill) or {}).get('review_keywords') or [])
    try:
        phrases.extend(pill_expansion_phrases(pill))
    except Exception:  # leksikon opsional
        pass
    out = []
    for phrase in phrases:
        cleaned = re.sub(r'\s+', ' ', str(phrase or '').strip().lower())
        if cleaned and '_' not in cleaned:
            out.append(cleaned)
    return list(dict.fromkeys(out))


def _phrase_regex(phrases: Sequence[str]) -> Optional['re.Pattern[str]']:
    if not phrases:
        return None
    alts = sorted({re.escape(p) for p in phrases}, key=len, reverse=True)
    return re.compile(r'(?<![0-9a-z])(?:' + '|'.join(alts) + r')(?![0-9a-z])', re.IGNORECASE)


def review_supports_attribute(text: str, pattern: 're.Pattern[str]') -> bool:
    """True bila frasa atribut muncul tanpa negasi dekat ("tidak ada musholla" bukan bukti)."""
    lowered = str(text or '').lower()
    for match in pattern.finditer(lowered):
        # Negasi hanya dihitung di klausa yang sama ("tidak ramai, musholla bersih" tetap bukti).
        clause_start = max(lowered.rfind(ch, 0, match.start()) for ch in ',.;!?\n') + 1
        before = re.findall(r'[0-9a-z]+', lowered[clause_start : match.start()])[-_ATTR_NEG_WINDOW:]
        if not any(tok in _ATTR_NEGATORS for tok in before):
            return True
    return False


def attribute_pills_in_text(
    texts: Sequence[str],
    pill_mapping: Dict[str, dict],
    candidate_pills: Sequence[str],
) -> List[str]:
    """
    Pill fasilitas yang disebut di kueri teks bebas (kueri mentah + kata kunci intent).

    Memakai frasa dan pengecek negasi yang sama dengan lajur atribut, jadi
    "tidak banyak anak kecil" tidak dibaca sebagai permintaan `ramah_anak`.
    """
    joined = ' . '.join(str(t or '') for t in texts or [] if str(t or '').strip())
    if not joined:
        return []
    found = []
    for pill in candidate_pills or []:
        pattern = _phrase_regex(attribute_phrases(pill, pill_mapping))
        if pattern is not None and review_supports_attribute(joined, pattern):
            found.append(pill)
    return found


def attribute_evidence_scores(
    profiles_by_pid: Dict[str, dict],
    attribute_pills: Sequence[str],
    pill_mapping: Dict[str, dict],
) -> Tuple[Dict[str, float], Dict[str, int]]:
    """
    Skor bukti atribut per toko = jumlah cakupan tiap pill fasilitas (0..1 per pill).

    Cakupan pill = min(ulasan berbukti, ATTRIBUTE_HIT_CAP) / ATTRIBUTE_HIT_CAP. Untuk
    `buka_24_jam`, jam buka 24 jam di profil toko dihitung cakupan penuh.
    Toko tanpa bukti atribut apa pun tidak masuk daftar.
    """
    from generation.coverage import hours_indicate_24_7

    patterns = {
        pill: _phrase_regex(attribute_phrases(pill, pill_mapping)) for pill in attribute_pills or []
    }
    scores: Dict[str, float] = {}
    hits_total: Dict[str, int] = {}
    for pid, profile in profiles_by_pid.items():
        texts = [review_text(r) for r in profile.get('reviews') or []]
        score = 0.0
        total = 0
        for pill, pattern in patterns.items():
            hits = sum(
                1 for t in texts if pattern is not None and review_supports_attribute(t, pattern)
            )
            coverage = min(hits, ATTRIBUTE_HIT_CAP) / ATTRIBUTE_HIT_CAP
            if pill == 'buka_24_jam' and hours_indicate_24_7(
                profile.get('opening_hours_display') or ''
            ):
                coverage = 1.0
            score += coverage
            total += hits
        if score > 0:
            scores[pid] = round(score, 4)
            hits_total[pid] = total
    return scores, hits_total


def retrieve_top_k(
    profiles: Sequence[dict],
    pills: Sequence[str],
    *,
    pill_labels: Dict[str, str],
    pill_mapping: Dict[str, dict],
    quality_by_place: Optional[Dict[str, Optional[float]]] = None,
    top_k: Optional[int] = None,
    activity_pills: Optional[Sequence[str]] = None,
    attribute_pills: Optional[Sequence[str]] = None,
    retrieval_mode: Optional[str] = None,
) -> Dict[str, object]:
    """
    Hybrid retrieval pill: BM25 + dense/ANN → RRF pada semua preferensi (aktivitas +
    fasilitas) dengan query unified. Pill aktivitas menambah satu daftar peringkat
    leksikal ke RRF (boost, bukan filter).

    Return: candidates, query tokens/teks, telemetry.
    """
    limit = top_k if top_k is not None else retrieval_top_k()
    quality_by_place = quality_by_place or {}
    if activity_pills is None:
        activity_list = list(pills or [])
        attribute_list = list(attribute_pills or [])
    else:
        activity_list = list(activity_pills or [])
        attribute_list = list(attribute_pills or [])

    telemetry: Dict[str, object] = {
        'profiles': len(profiles or []),
        'top_k': limit,
        'bm25_shops': 0,
        'dense': {},
        'kept_with_signal': 0,
        'pill_retrieval_unified': True,
    }

    from query.pill_lexicon import lookup_pill_retrieval

    lex = lookup_pill_retrieval(
        list(pills or []),
        pill_labels=pill_labels,
        pill_mapping=pill_mapping,
        activity_pills=activity_list,
        attribute_pills=attribute_list,
    )
    query_tokens = lex.sparse_tokens
    activity_matcher = lex.activity_matcher
    activity_tokens = lex.activity_tokens
    activity_phrase_list = lex.activity_phrases
    attribute_tokens = lex.attribute_tokens
    query_text = lex.dense_query_text
    activity_query_text = query_text
    bm25_tokens = lex.bm25_tokens
    bm25_expansion = lex.expansion_tokens
    telemetry['query_tokens'] = len(query_tokens)
    telemetry['activity_tokens'] = len(activity_tokens)
    telemetry['attribute_tokens'] = len(attribute_tokens)
    telemetry['dense_query'] = query_text
    telemetry['query_expansion_tokens'] = len(bm25_expansion)
    return _hybrid_retrieve_rrf_core(
        profiles,
        bm25_tokens=bm25_tokens,
        dense_query_text=query_text,
        quality_by_place=quality_by_place,
        top_k=limit,
        dense_query_tokens=query_tokens,
        dense_primary_tokens=query_tokens,
        activity_matcher=activity_matcher,
        query_tokens_out=query_tokens,
        query_text_out=query_text,
        activity_tokens_out=activity_tokens,
        attribute_tokens_out=attribute_tokens,
        activity_query_text_out=activity_query_text,
        activity_matcher_out=activity_matcher,
        telemetry=telemetry,
        pills=list(pills or []),
        pill_labels=pill_labels,
        pill_mapping=pill_mapping,
        attribute_pills=attribute_list,
        activity_pills=activity_list,
        activity_tokens_for_gate=activity_tokens,
        activity_phrase_list=activity_phrase_list,
        bm25_expansion_tokens=bm25_expansion,
        retrieval_mode=retrieval_mode,
    )


# --------------------------------------------------------------------------
# Retrieval free text (keyword hasil ekstraksi LLM) — RRF, tanpa pill
# --------------------------------------------------------------------------
#
# Dipakai saat user mengisi kotak kata kunci bebas (bukan memilih pill).
# Tidak ada gerbang aktivitas / metadata-prior berbasis pill di sini —
# BM25 dan dense search dijalankan independen atas seluruh korpus review,
# masing-masing menghasilkan daftar peringkat (top-N place_id), lalu
# digabung dengan Reciprocal Rank Fusion (RRF) jadi satu ranking akhir.
#
# Kontrak return SENGAJA identik dengan retrieve_top_k() (key: candidates,
# query_tokens, query_text, activity_tokens, attribute_tokens,
# activity_query_text, activity_matcher, telemetry) supaya pemanggil
# (app.py) bisa memperlakukan hasil jalur ini sama seperti jalur pill —
# evidence building, grounding, dan summary tidak perlu cabang
# kode baru.


def retrieve_top_k_by_text(
    profiles: Sequence[dict],
    *,
    query_tokens: Sequence[str],
    dense_query_text: str,
    quality_by_place: Optional[Dict[str, Optional[float]]] = None,
    top_k: Optional[int] = None,
    expansion_tokens: Optional[Sequence[str]] = None,
    retrieval_mode: Optional[str] = None,
    attribute_pills: Optional[Sequence[str]] = None,
    pill_mapping: Optional[Dict[str, dict]] = None,
) -> Dict[str, object]:
    """
    Free text (setelah intent LLM): BM25 + dense/ANN → RRF.
    Tanpa gerbang aktivitas/metadata pill — Response Curation yang memilih toko berbukti.
    `expansion_tokens` = sinonim/slang hasil intent LLM (sudah disanitasi).
    `attribute_pills` = petunjuk fasilitas dari orkestrator (mis. "ada mushola" → musholla);
    bila ada, ikut lajur atribut RRF seperti jalur pill.
    """
    limit = top_k if top_k is not None else retrieval_top_k()
    quality_by_place = quality_by_place or {}
    raw_keywords = [str(t).strip() for t in (query_tokens or []) if str(t or '').strip()]
    clean_tokens = sparse_tokens_from_keywords(raw_keywords)
    dense_text = str(dense_query_text or '').strip()
    empty_matcher = empty_activity_matcher()

    telemetry: Dict[str, object] = {
        'mode': 'free_text_rrf',
        'profiles': len(profiles or []),
        'top_k': limit,
        'bm25_shops': 0,
        'dense': {},
        'query_keywords_raw': raw_keywords,
        'query_tokens': len(clean_tokens),
    }

    return _hybrid_retrieve_rrf_core(
        profiles,
        bm25_tokens=clean_tokens,
        dense_query_text=dense_text,
        quality_by_place=quality_by_place,
        top_k=limit,
        dense_query_tokens=clean_tokens,
        dense_primary_tokens=clean_tokens,
        activity_matcher=None,
        query_tokens_out=clean_tokens,
        query_text_out=dense_text,
        activity_tokens_out=clean_tokens,
        attribute_tokens_out=[],
        activity_query_text_out=dense_text,
        activity_matcher_out=empty_matcher,
        telemetry=telemetry,
        pill_mapping=pill_mapping,
        attribute_pills=list(attribute_pills or []),
        bm25_expansion_tokens=expansion_tokens,
        retrieval_mode=retrieval_mode,
    )
