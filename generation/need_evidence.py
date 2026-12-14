"""
Need Evidence: bukti ulasan per kebutuhan pengguna (need), dicari secara semantik.

Masalah yang diselesaikan: cakupan kebutuhan sebelumnya murni leksikal, jadi kebutuhan
"musala" dianggap tidak dibahas padahal ulasan menulis "mushollanya bagus", dan "ngga
terlalu ribut" berubah menjadi token "ribut". Modul ini memahami kebutuhan lewat makna:

  1. Kebutuhan (need) = {label bahasa pengguna, query deskripsi makna, terms leksikal}.
     Jalur free text: diekstrak intent LLM (`query.intent`), jalur pill: dari
     `PILL_MAPPING[p]['dense_query']`.
  2. Saring ulasan per need dengan vektor ulasan pgvector (`score_reviews_by_id`),
     lalu lokalisasi klausa paling mirip (`match_reviews`, embedding per klausa).
  3. Union dengan pencocokan leksikal (jaring pengaman, bukan syarat).
  4. Polaritas per klausa secara bertingkat (cascade): aturan leksikal dulu (keluhan /
     ketiadaan); klausa tampil yang menurut aturan positif diperiksa ulang LLM
     (`refine_need_polarity`, `generation.polarity_judge`). LLM hanya boleh menurunkan
     (positif → keluhan / dibuang), tidak pernah menaikkan keluhan menjadi dukungan.
  5. Verdict data per need: didukung / dikeluhkan / campuran / tidak_dibahas.

Verdict akhir dinilai LLM ringkasan (satu panggilan yang sama), lalu divalidasi
`validate_need_verdicts` dan dijaga `ensure_need_coverage` supaya setiap need selalu
dibahas jujur di paragraf.

Aturan pemisahan (penting):
  Token retrieval (`query_tokens`, ekspansi kueri, token hint pill) HANYA dipakai untuk
  menjaring kandidat toko (BM25 / dense / RRF). Semua yang dilihat LLM ringkasan atau
  pengguna berasal dari `needs`: blok prompt (`need_prompt_block`), kutipan modal
  (`need_modal_quotes`), penanda bukti di paragraf (`need_support_predicate`), fallback
  tanpa LLM (`deterministic_need_paragraph`), dan cek sitasi kalimat
  (`check_sentence_citations`). Dengan begitu token bocor seperti "wifi" dari hint pill
  atau "stop"/"kontak" yang terpecah tidak pernah muncul sebagai topik di jawaban.

Env:
  COFIND_NEED_TOPK             ulasan teratas per need yang dipecah per klausa (default 8)
  COFIND_NEED_CLAUSE_MIN_SIM   ambang klausa kandidat bukti (default 0.85)
  COFIND_NEED_STRONG_SIM       ambang bukti kuat: verdict "tidak_dibahas" dari LLM ditolak bila ada
                               klausa semantik >= ambang ini atau frasa leksikal (default 0.92;
                               klausa generik seperti "tempatnya nyaman" mencapai ~0.90)
  COFIND_NEED_MAX              maksimal need per query (default 6)
  COFIND_CITATION_MIN_SIM      kemiripan embedding minimal kalimat vs klausa yang dirujuk
                               bila tidak ada kata isi bersama (default 0.72)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from core.config import env_float as _env_float
from core.config import env_int as _env_int
from core.log import get_logger
from preprocessing.normalize import NEGATOR_FORMS

logger = get_logger('need_evidence')

# Satu sumber daftar penanda negasi (preprocessing.normalize.NEGATOR_FORMS) + kata ketiadaan lain.
_NEGATOR_ALT = '|'.join(sorted(NEGATOR_FORMS, key=len, reverse=True))

VERDICT_SUPPORTED = 'didukung'
VERDICT_COMPLAINED = 'dikeluhkan'
VERDICT_MIXED = 'campuran'
VERDICT_ABSENT = 'tidak_dibahas'
VERDICTS = (VERDICT_SUPPORTED, VERDICT_COMPLAINED, VERDICT_MIXED, VERDICT_ABSENT)

MAX_CANDIDATES_PER_NEED = 3

_ABSENCE_RE = re.compile(
    r'\b(?:' + _NEGATOR_ALT + r'|belum|tanpa|kurang|minim)\s+'
    r'(?:ada|tersedia|punya|nemu|menemukan|disediakan)\b',
)
_EXTRA_WEAKNESS = frozenset({'sedikit', 'terbatas', 'jarang', 'rusak', 'mati'})
# Frasa yang memuat kata "keluhan" tetapi bernada positif (betah berlama-lama, dsb.).
_POSITIVE_IDIOM_RE = re.compile(
    r'\b(?:duduk|nongkrong|betah|nugas|kerja|ngobrol|jam|stay)\s+(?:\w+\s+)?lama\b'
    r'|\bber ?lama[ -]?lama\b|\blama[ -]lama\b'
    # "jarang ribut" / "bebas asap" = pujian (negasi ganda), bukan keluhan.
    r'|\b(?:jarang|minim|bebas)\s+(?:\w+\s+)?(?:ribut|berisik|bising|rame|ramai|penuh|antri|antre'
    r'|kotor|bau|asap|lemot|lambat|anak kecil|bocil)\b'
)
_GENERIC_NEED_WORDS = frozenset(
    {
        'coffee',
        'shop',
        'kafe',
        'cafe',
        'tempat',
        'kedai',
        'terbaik',
        'bagus',
        'enak',
        'ada',
        'yang',
        'untuk',
        'buat',
        'dan',
        'atau',
        'dengan',
    }
)


def need_topk() -> int:
    return max(2, min(20, _env_int('COFIND_NEED_TOPK', 8)))


def clause_min_sim() -> float:
    return _env_float('COFIND_NEED_CLAUSE_MIN_SIM', 0.85)


def strong_sim() -> float:
    return _env_float('COFIND_NEED_STRONG_SIM', 0.92)


def max_needs() -> int:
    return max(1, min(10, _env_int('COFIND_NEED_MAX', 6)))


def need_config() -> Dict[str, object]:
    return {
        'topk': need_topk(),
        'clause_min_sim': clause_min_sim(),
        'strong_sim': strong_sim(),
        'max_needs': max_needs(),
    }


# --------------------------------------------------------------------------
# Membangun daftar need
# --------------------------------------------------------------------------


def _clean(value: object) -> str:
    return re.sub(r'\s+', ' ', str(value or '')).strip()


def _make_need(idx: int, label: str, query: str, terms: Iterable[str] = ()) -> Dict[str, object]:
    label = _clean(label)
    query = _clean(query) or label
    term_list = [label, *(_clean(t) for t in terms or ())]
    return {
        'id': f'n{idx}',
        'label': label,
        'query': query,
        'terms': list(dict.fromkeys(t for t in term_list if t)),
    }


def needs_from_intent(
    raw_needs: Optional[Sequence[object]],
    *,
    fallback_keywords: Sequence[str] = (),
) -> List[Dict[str, object]]:
    """Needs dari JSON intent LLM; fallback satu need per keyword bila LLM tidak mengisi."""
    out: List[Dict[str, object]] = []
    seen = set()
    for item in raw_needs or ():
        if isinstance(item, dict):
            label = _clean(item.get('label') or item.get('need'))
            query = _clean(item.get('query') or item.get('description') or label)
            terms = item.get('terms') or item.get('keywords') or ()
            if isinstance(terms, str):
                terms = [terms]
        else:
            label = query = _clean(item)
            terms = ()
        if not label or label.lower() in seen:
            continue
        seen.add(label.lower())
        out.append(_make_need(len(out) + 1, label, query, terms))
        if len(out) >= max_needs():
            return out
    if out:
        return out
    for kw in fallback_keywords or ():
        label = _clean(kw)
        if not label or label.lower() in seen or label.lower() in _GENERIC_NEED_WORDS:
            continue
        seen.add(label.lower())
        out.append(_make_need(len(out) + 1, label, label))
        if len(out) >= max_needs():
            break
    return out


def needs_from_pills(
    pills: Sequence[str],
    *,
    pill_labels: Dict[str, str],
    pill_mapping: Dict[str, dict],
) -> List[Dict[str, object]]:
    """Need dari pill: label pill + dense_query pill sebagai deskripsi makna."""
    out: List[Dict[str, object]] = []
    for pill in pills or ():
        spec = (pill_mapping or {}).get(pill) or {}
        label = _clean((pill_labels or {}).get(pill) or pill)
        query = _clean(spec.get('dense_query') or label)
        terms = [
            *(spec.get('review_keywords') or spec.get('keywords') or ()),
            pill.replace('_', ' '),
        ]
        need = _make_need(len(out) + 1, label, query, terms)
        need['pill'] = pill
        out.append(need)
        if len(out) >= max_needs():
            break
    return out


# --------------------------------------------------------------------------
# Polaritas klausa
# --------------------------------------------------------------------------


def clause_polarity(text: str) -> str:
    """'negative' bila klausa (yang sudah membahas need) berisi keluhan/ketiadaan."""
    from generation.weakness import clause_has_weakness
    from preprocessing.normalize import normalize_text_with_slang

    normalized = normalize_text_with_slang(text)
    if not normalized:
        return 'neutral'
    normalized = _POSITIVE_IDIOM_RE.sub(' ', normalized)
    if _ABSENCE_RE.search(normalized):
        return 'negative'
    tokens = normalized.split()
    if any(tok in _EXTRA_WEAKNESS for tok in tokens):
        return 'negative'
    if clause_has_weakness(normalized):
        return 'negative'
    return 'positive'


# --------------------------------------------------------------------------
# Bukti per need
# --------------------------------------------------------------------------


def _review_text(review: object) -> str:
    from preprocessing.review_text import review_display_text

    if isinstance(review, dict):
        return _clean(review_display_text(review))
    return _clean(review)


def _embedding_source_text(review: object) -> str:
    """Teks ulasan apa adanya (tanpa meratakan spasi) untuk lookup vektor tersimpan.

    Harus sama dengan teks yang di-hash saat backfill (`reviews.review_text`) dan yang
    dikirim lajur dense `retrieval.hybrid`; bila berbeda, hash tidak cocok dan setiap
    request memicu embed ulang + upsert vektor.
    """
    from preprocessing.review_text import review_display_text

    return review_display_text(review)


def _review_author(review: object) -> Optional[str]:
    if not isinstance(review, dict):
        return None
    for key in ('author_display_name', 'full_name', 'author_name', 'username'):
        value = _clean(review.get(key))
        if value:
            return value
    return None


_SUFFIX = r'(?:nya|ny|lah|kah)?'
_LONG_CLAUSE_WORDS = 14


def _term_patterns(terms: Sequence[str]) -> List['re.Pattern[str]']:
    """
    Pola FRASA per term (bukan kantong kata): token berurutan, boleh berakhiran -nya,
    dan boleh disela satu kata ("tempat duduk yang nyaman"). "tidak banyak anak kecil"
    tidak lagi cocok dengan ulasan yang kebetulan memuat keempat kata itu terpisah.
    """
    from preprocessing.normalize import normalize_text_with_slang

    patterns = []
    seen = set()
    for term in terms or ():
        tokens = normalize_text_with_slang(str(term or '')).split()
        if not tokens or (len(tokens) == 1 and len(tokens[0]) < 3):
            continue
        key = ' '.join(tokens)
        if key in seen:
            continue
        seen.add(key)
        body = r'(?:\s+\S+)?\s+'.join(re.escape(tok) + _SUFFIX for tok in tokens)
        patterns.append(re.compile(rf'\b{body}\b'))
    return patterns


def _phrase_hit(text: str, patterns: Sequence['re.Pattern[str]']) -> bool:
    from preprocessing.normalize import normalize_text_with_slang

    if not patterns:
        return False
    normalized = normalize_text_with_slang(text)
    return any(p.search(normalized) for p in patterns)


def _lexical_hits(reviews: Sequence[dict], terms: Sequence[str]) -> List[int]:
    from preprocessing.review_text import review_match_text

    patterns = _term_patterns(terms)
    if not patterns:
        return []
    hits = []
    for idx, review in enumerate(reviews):
        corpus = review_match_text(review)
        if corpus and _phrase_hit(corpus, patterns):
            hits.append(idx)
    return hits


def _best_lexical_clause(text: str, terms: Sequence[str]) -> str:
    from retrieval.dense import split_clauses

    patterns = _term_patterns(terms)
    for clause in split_clauses(text):
        if _phrase_hit(clause, patterns):
            if len(clause.split()) > _LONG_CLAUSE_WORDS:
                return _term_window(clause, terms) or clause
            return clause
    return _term_window(text, terms)


def _term_window(
    text: str, terms: Sequence[str], *, min_words: int = 4, max_words: int = 14
) -> str:
    """
    Potongan pendek di sekitar frasa yang cocok, untuk ulasan yang klausanya terlalu pendek
    untuk `split_clauses` (mis. "RAPI, ADEM, SOFANYA WANGI") atau terlalu panjang. Polaritas
    dihitung pada potongan ini, bukan seluruh ulasan, supaya keluhan soal hal lain tidak
    ikut terhitung.
    """
    patterns = _term_patterns(terms)
    parts = [p.strip() for p in re.split(r'[,.;!?\n]+', text or '') if p.strip()]
    for idx, part in enumerate(parts):
        if not _phrase_hit(part, patterns):
            continue
        words = part.split()
        if len(words) > max_words:
            # Bagian panjang tanpa tanda baca: ambil jendela kata di sekitar frasa.
            from preprocessing.normalize import normalize_text_with_slang

            norm_words = [normalize_text_with_slang(w) for w in words]
            for w_idx in range(len(words)):
                window = ' '.join(norm_words[w_idx : w_idx + 3])
                if any(p.search(window) for p in patterns):
                    lo = max(0, w_idx - 5)
                    return ' '.join(words[lo : lo + max_words])
            return ' '.join(words[:max_words])
        lo, hi = idx, idx + 1
        while len(' '.join(parts[lo:hi]).split()) < min_words and (lo > 0 or hi < len(parts)):
            if hi < len(parts):
                hi += 1
            if len(' '.join(parts[lo:hi]).split()) < min_words and lo > 0:
                lo -= 1
        return ', '.join(parts[lo:hi])
    return ''


def _semantic_need_hits(
    need: Dict[str, object],
    texts: List[str],
    embedding_items: List[Tuple[object, str]],
    clause_threshold: Optional[float],
) -> Tuple[Dict[int, Dict[str, object]], float]:
    """Hit semantik: top-k ulasan termirip need, lalu klausa di atas ambang kemiripan."""
    from retrieval.dense import match_reviews, score_reviews_by_id

    hits: Dict[int, Dict[str, object]] = {}
    best_sim = 0.0
    try:
        scores, _tel = score_reviews_by_id(str(need['query']), embedding_items)
        ranked = sorted(range(len(texts)), key=lambda i: -scores[i])[: need_topk()]
        matches, _mtel = match_reviews(
            [{'text': texts[i]} for i in ranked],
            [str(need['query'])],
            threshold=clause_min_sim() if clause_threshold is None else clause_threshold,
            max_clauses=need_topk() * 8,
        )
        for local_idx, hit in matches.items():
            owner = ranked[local_idx]
            sim = float(hit.get('score') or 0.0)
            best_sim = max(best_sim, sim)
            hits[owner] = {
                'clause': _clean(hit.get('clause')),
                'sim': round(sim, 4),
                'source': 'semantic',
            }
    except Exception as err:  # embedding opsional; jangan gagalkan ringkasan
        logger.warning('Need evidence semantik gagal (%s): %s', need.get('label'), str(err)[:160])
    return hits, best_sim


def _add_lexical_need_hits(
    hits: Dict[int, Dict[str, object]],
    need: Dict[str, object],
    reviews: List[dict],
    texts: List[str],
) -> None:
    """Hit leksikal (term sebagai frasa); ulasan yang juga hit semantik ditandai ganda."""
    for idx in _lexical_hits(reviews, need.get('terms') or ()):
        if idx in hits:
            hits[idx]['source'] = 'semantic+lexical'
            continue
        clause = _best_lexical_clause(texts[idx], need.get('terms') or ()) or texts[idx][:200]
        hits[idx] = {'clause': _clean(clause), 'sim': None, 'source': 'lexical'}


def _need_candidates(
    hits: Dict[int, Dict[str, object]],
    need: Dict[str, object],
    reviews: List[dict],
    texts: List[str],
) -> Tuple[List[Dict[str, object]], int, int]:
    """Kandidat bukti per hit dengan polaritas klausa; juga jumlah positif/negatif."""
    candidates = []
    n_pos = n_neg = 0
    negated = is_negated_need(need)
    unwanted = _unwanted_need_stems(need) if negated else frozenset()
    for idx, hit in hits.items():
        polarity = None
        if negated:
            # Hit semantik juga: embedding menyamakan "ada smoking" dengan "bebas rokok",
            # dan sentimen klausa ("Tersedia ruangan smoking") bukan polaritas terhadap need.
            polarity = _negated_need_clause_polarity(hit['clause'], unwanted)
            if polarity is None and hit['source'] == 'lexical':
                polarity = _negated_need_lexical_polarity(hit['clause'])
        if polarity is None:
            polarity = clause_polarity(hit['clause'])
        if polarity == 'negative':
            n_neg += 1
        else:
            n_pos += 1
        review = reviews[idx]
        candidates.append(
            {
                'review_id': review.get('id') if isinstance(review, dict) else None,
                'clause': hit['clause'],
                'quote_full': texts[idx][:1200],
                'author_name': _review_author(review),
                'rating': review.get('rating') if isinstance(review, dict) else None,
                'sim': hit['sim'],
                'source': hit['source'],
                'polarity': polarity,
            }
        )
    return candidates, n_pos, n_neg


def _shown_candidates(candidates: List[Dict[str, object]], n_neg: int) -> List[Dict[str, object]]:
    """Kandidat yang ditampilkan; mengurutkan `candidates` di tempat."""
    # Urutan: kemiripan tertinggi dulu; keluhan selalu ikut terlihat bila ada.
    candidates.sort(key=lambda c: -(c['sim'] if c['sim'] is not None else 0.86))
    shown = candidates[:MAX_CANDIDATES_PER_NEED]
    if n_neg and not any(c['polarity'] == 'negative' for c in shown):
        neg = next(c for c in candidates if c['polarity'] == 'negative')
        shown = shown[: MAX_CANDIDATES_PER_NEED - 1] + [neg]
    return shown


def collect_need_evidence(
    reviews: Sequence[dict],
    needs: Sequence[Dict[str, object]],
    *,
    clause_threshold: Optional[float] = None,
    keep_all: bool = False,
) -> List[Dict[str, object]]:
    """
    Bukti per need untuk SATU toko. Selalu mengembalikan satu entri per need
    (need tanpa bukti tetap ada dengan verdict tidak_dibahas).

    `clause_threshold` / `keep_all` untuk evaluasi: kumpulkan sekali pada ambang rendah
    dengan semua hit (`all_hits`), lalu verdict dihitung ulang per ambang secara offline.
    """
    from retrieval.dense import model_available

    reviews = [r for r in (reviews or []) if _review_text(r)]
    texts = [_review_text(r) for r in reviews]
    embedding_items = [
        (r.get('id') if isinstance(r, dict) else None, _embedding_source_text(r)) for r in reviews
    ]
    semantic_ok = bool(reviews) and model_available()
    out: List[Dict[str, object]] = []
    cand_seq = 0
    for need in needs or ():
        hits: Dict[int, Dict[str, object]] = {}
        best_sim = 0.0
        if semantic_ok:
            hits, best_sim = _semantic_need_hits(need, texts, embedding_items, clause_threshold)
        _add_lexical_need_hits(hits, need, reviews, texts)
        candidates, n_pos, n_neg = _need_candidates(hits, need, reviews, texts)
        shown = _shown_candidates(candidates, n_neg)
        for cand in shown:
            cand_seq += 1
            cand['id'] = f'c{cand_seq}'
        entry = {
            'need_id': need['id'],
            'label': need['label'],
            'query': need['query'],
            'terms': list(need.get('terms') or ()),
            'n_reviews': len(candidates),
            'n_pos': n_pos,
            'n_neg': n_neg,
            'best_sim': round(best_sim, 4),
            'candidates': shown,
        }
        if keep_all:
            entry['all_hits'] = [
                {k: c.get(k) for k in ('review_id', 'clause', 'sim', 'source', 'polarity')}
                for c in candidates
            ]
        entry['data_verdict'] = data_verdict(entry)
        out.append(entry)
    return out


def data_verdict(entry: Dict[str, object]) -> str:
    n_pos = int(entry.get('n_pos') or 0)
    n_neg = int(entry.get('n_neg') or 0)
    if not n_pos and not n_neg:
        return VERDICT_ABSENT
    if n_neg and not n_pos:
        return VERDICT_COMPLAINED
    if n_pos and not n_neg:
        return VERDICT_SUPPORTED
    return VERDICT_MIXED if n_neg * 3 >= n_pos else VERDICT_SUPPORTED


def refine_need_polarity(
    need_evidence_per_shop: Sequence[Sequence[Dict[str, object]]],
) -> Dict[str, object]:
    """
    Tahap kedua cascade polaritas untuk beberapa toko sekaligus (satu panggilan LLM).

    Hanya kandidat TAMPIL yang menurut aturan leksikal bukan keluhan yang dikirim ke
    `polarity_judge`. Jawaban "keluhan" → polaritas negatif; "tidak_membahas" → kandidat
    dibuang. Hitungan n_pos/n_neg/n_reviews dan `data_verdict` disesuaikan di tempat.
    Kandidat negatif tidak pernah dikirim dan tidak pernah berubah. Entri yang sudah
    diperiksa ditandai `polarity_refined` supaya batch curation berikutnya tidak mengulang.
    """
    from generation.polarity_judge import (
        ACTION_DROP,
        ACTION_NEGATIVE,
        downgrade_action,
        judge_clauses,
    )

    items = []
    entries_by_key: Dict[Tuple[int, int, str], Dict[str, object]] = {}
    for shop_idx, need_evidence in enumerate(need_evidence_per_shop or ()):
        for entry_idx, entry in enumerate(need_evidence or ()):
            if entry.get('polarity_refined'):
                continue
            entry['polarity_refined'] = True
            need = f'{entry.get("label")} (maksud: {entry.get("query")})'
            for cand in entry.get('candidates') or []:
                if cand.get('polarity') == 'negative':
                    continue
                key = (shop_idx, entry_idx, str(cand.get('id')))
                entries_by_key[key] = entry
                items.append({'key': key, 'need': need, 'clause': cand.get('clause') or ''})

    labels, telemetry = judge_clauses(items)
    touched = []
    for key, label in labels.items():
        action = downgrade_action(label)
        entry = entries_by_key.get(key)
        if action is None or entry is None:
            continue
        cand = next((c for c in entry.get('candidates') or [] if str(c.get('id')) == key[2]), None)
        if cand is None:
            continue
        entry['n_pos'] = max(0, int(entry.get('n_pos') or 0) - 1)
        if action == ACTION_NEGATIVE:
            cand['polarity'] = 'negative'
            cand['polarity_source'] = 'llm'
            entry['n_neg'] = int(entry.get('n_neg') or 0) + 1
        elif action == ACTION_DROP:
            entry['candidates'] = [c for c in entry['candidates'] if c is not cand]
            entry['n_reviews'] = max(0, int(entry.get('n_reviews') or 0) - 1)
        touched.append(entry)
    for entry in touched:
        entry['data_verdict'] = data_verdict(entry)
    return telemetry


def has_strong_evidence(entry: Dict[str, object]) -> bool:
    if is_negated_need(entry):
        # Need ternegasi ("tidak banyak anak kecil", "tanpa live music"): embedding tidak
        # membedakan "ada X" dan "tidak ada X", dan deskripsinya sering melebur ke suasana umum
        # ("suasana tenang tanpa anak-anak" ~ "suasana tenang" 0.96). Terms-nya pun menamai hal
        # yang TIDAK diinginkan. Jadi tidak ada bukti yang cukup kuat untuk membatalkan verdict
        # "tidak_dibahas" dari LLM; penilaian makna diserahkan ke LLM.
        return False
    if float(entry.get('best_sim') or 0.0) >= strong_sim():
        return True
    return any(c.get('source') != 'semantic' for c in entry.get('candidates') or [])


_NEGATED_NEED_RE = re.compile(
    r'^(?:' + _NEGATOR_ALT + r'|bukan|tanpa|jangan|bebas|anti|non|no|not|without)\b'
)
_NEGATION_WORD_RE = re.compile(
    r'\b(?:' + _NEGATOR_ALT + r'|bukan|tanpa|jarang|minim|bebas|no|not|without)\b'
)
_NEGATION_TOKENS = NEGATOR_FORMS | frozenset(
    {
        'bukan',
        'tanpa',
        'jangan',
        'bebas',
        'banyak',
        'sedikit',
        'kurang',
        'terlalu',
        'jarang',
        'minim',
        'not',
        'without',
    }
)


def is_negated_need(entry: Dict[str, object]) -> bool:
    """Kebutuhan berbentuk larangan/ketiadaan: "tidak banyak anak kecil", "tanpa live music"."""
    label = str(entry.get('label') or '').strip().lower()
    return bool(_NEGATED_NEED_RE.match(label))


def _negated_need_lexical_polarity(clause: str) -> str:
    """
    Untuk need ternegasi, klausa leksikal yang menyebut hal yang tidak diinginkan TANPA
    negasi ("banyak anak kecil berlarian") adalah keluhan; dengan negasi ("tidak ada anak
    kecil", "bebas asap rokok") adalah dukungan.
    """
    from preprocessing.normalize import normalize_text_with_slang

    return 'positive' if _NEGATION_WORD_RE.search(normalize_text_with_slang(clause)) else 'negative'


def _unwanted_need_stems(entry: Dict[str, object]) -> frozenset:
    """
    Hal yang TIDAK diinginkan need ternegasi: kata dalam lingkup negasi pada label, deskripsi,
    dan terms ("bebas asap rokok" -> asap, rokok; "area non smoking" -> smoking).
    """
    from preprocessing.normalize import negated_content_words

    out = set()
    for phrase in (entry.get('label'), entry.get('query'), *(entry.get('terms') or ())):
        for word in negated_content_words(str(phrase or '')):
            if len(word) > 2 and word not in _GENERIC_NEED_WORDS:
                out.add(_stem(word))
    return frozenset(out)


def _negated_need_clause_polarity(clause: str, unwanted: frozenset) -> Optional[str]:
    """
    Polaritas klausa terhadap need ternegasi: keluhan bila hal yang tidak diinginkan disebut
    di luar lingkup negasi ("tersedia ruangan smoking"), dukungan bila setiap sebutannya
    dinegasi ("area bebas smoking"). None bila klausa tidak menyebutnya ("suasana tenang").
    """
    if not unwanted:
        return None
    from preprocessing.normalize import REVIEW_NEGATION_TRIGGERS, query_words_with_negation

    mentions = [
        negated
        for word, negated in query_words_with_negation(
            clause, extra_triggers=REVIEW_NEGATION_TRIGGERS
        )
        if _stem(word) in unwanted
    ]
    if not mentions:
        return None
    return 'positive' if all(mentions) else 'negative'


# --------------------------------------------------------------------------
# Prompt + validasi verdict LLM
# --------------------------------------------------------------------------


def need_prompt_block(need_evidence: Sequence[Dict[str, object]]) -> str:
    """Blok data per need untuk prompt ringkasan (klausa ber-ID, termasuk keluhan)."""
    lines = []
    for entry in need_evidence or ():
        head = f'[{entry["need_id"]}] {entry["label"]} (maksud: {entry["query"]})'
        if not entry.get('candidates'):
            lines.append(f'{head}\n  - tidak ada ulasan yang membahas')
            continue
        lines.append(
            f'{head} — setidaknya {entry["n_reviews"]} ulasan membahas '
            f'({entry["n_pos"]} positif, {entry["n_neg"]} keluhan)'
        )
        for cand in entry['candidates']:
            tone = 'KELUHAN' if cand['polarity'] == 'negative' else 'positif'
            rating = cand.get('rating')
            rating_txt = f'rating {rating}, ' if rating not in (None, '') else ''
            lines.append(f'  - {cand["id"]} ({rating_txt}{tone}): "{cand["clause"][:220]}"')
    return '\n'.join(lines)


def validate_need_verdicts(
    llm_needs: Optional[Sequence[object]],
    need_evidence: Sequence[Dict[str, object]],
) -> Tuple[List[Dict[str, object]], Dict[str, int]]:
    """
    Verdict final per need. Verdict LLM dipakai bila konsisten dengan data:
      - "tidak_dibahas" ditolak bila ada bukti kuat;
      - verdict selain "tidak_dibahas" ditolak bila tidak ada kandidat bukti sama sekali;
      - ID bukti yang tidak ada di kandidat dibuang;
      - need tanpa verdict LLM diisi dari data.
    """
    by_id: Dict[str, Dict[str, object]] = {}
    for item in llm_needs or ():
        if isinstance(item, dict) and item.get('id'):
            by_id[str(item['id']).strip()] = item
    stats = {'llm': 0, 'overridden': 0, 'filled': 0}
    final = []
    for entry in need_evidence or ():
        cand_ids = {c['id'] for c in entry.get('candidates') or []}
        raw = by_id.get(entry['need_id'])
        verdict = str((raw or {}).get('verdict') or '').strip().lower().replace(' ', '_')
        evidence_ids = [
            str(e).strip()
            for e in ((raw or {}).get('evidence') or [])
            if str(e).strip() in cand_ids
        ]
        source = 'llm'
        if verdict not in VERDICTS:
            verdict, source = entry['data_verdict'], 'data'
            stats['filled'] += 1
        elif verdict == VERDICT_ABSENT and has_strong_evidence(entry):
            verdict, source = entry['data_verdict'], 'override'
            stats['overridden'] += 1
        elif verdict != VERDICT_ABSENT and not cand_ids:
            verdict, source = VERDICT_ABSENT, 'override'
            stats['overridden'] += 1
        else:
            stats['llm'] += 1
        if verdict != VERDICT_ABSENT and not evidence_ids:
            wanted = 'negative' if verdict == VERDICT_COMPLAINED else 'positive'
            evidence_ids = [
                c['id'] for c in entry.get('candidates') or [] if c['polarity'] == wanted
            ][:1] or [c['id'] for c in entry.get('candidates') or []][:1]
        final.append(
            {
                'need_id': entry['need_id'],
                'label': entry['label'],
                'verdict': verdict,
                'evidence': evidence_ids,
                'source': source,
            }
        )
    return final, stats


# --------------------------------------------------------------------------
# Guard: setiap need wajib dibahas di paragraf
# --------------------------------------------------------------------------


def _stem(token: str) -> str:
    """Samakan variasi ulasan: 'mushollanya' -> 'musholla', 'colokannya' -> 'colokan'."""
    if token.endswith('nya') and len(token) > 5:
        token = token[:-3]
    return token


def _content_tokens(text: str) -> set:
    from preprocessing.normalize import tokenize_normalized

    return {
        _stem(t) for t in tokenize_normalized(text) if len(t) > 2 and t not in _GENERIC_NEED_WORDS
    }


def paragraph_mentions_need(paragraph: str, entry: Dict[str, object]) -> bool:
    """
    Need dianggap tersirat bila label atau salah satu sinonimnya (terms) muncul utuh, atau
    klausa buktinya diparafrasekan (setidaknya separuh token isi klausa ada di paragraf).
    """
    para_tokens = _content_tokens(paragraph)
    if not para_tokens:
        return False
    for phrase in [entry.get('label'), *(entry.get('terms') or ())]:
        phrase_tokens = _content_tokens(str(phrase or ''))
        if phrase_tokens and phrase_tokens <= para_tokens:
            return True
    for cand in entry.get('candidates') or []:
        clause_tokens = _content_tokens(cand.get('clause') or '')
        if not clause_tokens:
            continue
        needed = max(1, (len(clause_tokens) + 1) // 2)
        if len(clause_tokens & para_tokens) >= min(needed, 3):
            return True
    return False


def _short_clause(text: str, limit: int = 90) -> str:
    text = _clean(text).rstrip(' .,!?')
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(' ', 1)[0]
    return cut + '…'


def coverage_sentence(entry: Dict[str, object], verdict: Dict[str, object]) -> str:
    label = mid_sentence_label(entry['label'])
    cands = {c['id']: c for c in entry.get('candidates') or []}
    picked = [cands[e] for e in verdict.get('evidence') or [] if e in cands]
    pos = next((c for c in picked if c['polarity'] != 'negative'), None) or next(
        (c for c in entry.get('candidates') or [] if c['polarity'] != 'negative'), None
    )
    neg = next((c for c in picked if c['polarity'] == 'negative'), None) or next(
        (c for c in entry.get('candidates') or [] if c['polarity'] == 'negative'), None
    )
    v = verdict['verdict']
    n_pos = int(entry.get('n_pos') or 0)
    n_neg = int(entry.get('n_neg') or 0)
    if v == VERDICT_SUPPORTED and pos:
        if n_pos >= 2:
            return (
                f'Soal {label}, setidaknya {n_pos} ulasan menyebutnya, misalnya '
                f'"{_short_clause(pos["clause"])}".'
            )
        return f'Soal {label}, baru satu ulasan yang menyebut "{_short_clause(pos["clause"])}".'
    if v == VERDICT_COMPLAINED and neg:
        if n_neg >= 2:
            return (
                f'Soal {label}, setidaknya {n_neg} ulasan mengeluhkannya, misalnya '
                f'"{_short_clause(neg["clause"])}".'
            )
        return f'Soal {label}, ada satu ulasan yang mengeluhkan: "{_short_clause(neg["clause"])}".'
    if v == VERDICT_MIXED and pos and neg:
        return (
            f'Soal {label}, pendapat pengunjung terbelah: ada yang menyebut '
            f'"{_short_clause(pos["clause"], 60)}", ada juga yang mengeluhkan '
            f'"{_short_clause(neg["clause"], 60)}".'
        )
    return ''


def mid_sentence_label(label: object) -> str:
    """Label need di tengah kalimat: "Kursi empuk" -> "kursi empuk"; akronim ("AC") tetap."""
    text = str(label or '').strip()
    if len(text) >= 2 and text[0].isupper() and text[1].islower():
        return text[0].lower() + text[1:]
    return text


def join_labels(labels: Sequence[str]) -> str:
    """'a', 'a dan b', 'a, b dan c'."""
    labels = [mid_sentence_label(x) for x in labels if str(x or '').strip()]
    if len(labels) <= 1:
        return labels[0] if labels else ''
    return ', '.join(labels[:-1]) + f' dan {labels[-1]}'


def ensure_need_coverage(
    paragraph: str,
    need_evidence: Sequence[Dict[str, object]],
    verdicts: Sequence[Dict[str, object]],
) -> Tuple[str, List[str]]:
    """
    Tambahkan kalimat deterministik (dari data) untuk need yang tidak tersirat di paragraf.
    Return (paragraf, kalimat guard yang ditambahkan).
    """
    by_id = {v['need_id']: v for v in verdicts or ()}
    added: List[str] = []
    absent_labels: List[str] = []
    text = _clean(paragraph)
    for entry in need_evidence or ():
        verdict = by_id.get(entry['need_id'])
        if not verdict:
            continue
        if verdict['verdict'] == VERDICT_ABSENT:
            if not _mentions_absence(text, entry):
                absent_labels.append(entry['label'])
            continue
        if paragraph_mentions_need(text, entry):
            continue
        sentence = coverage_sentence(entry, verdict)
        if sentence:
            added.append(sentence)
    if absent_labels:
        added.append(
            f'Belum ada ulasan yang membahas {join_labels(absent_labels)}, '
            'jadi hal itu belum bisa dipastikan.'
        )
    if not added:
        return text, []
    if text and text[-1] not in '.!?"”':
        text += '.'
    return _clean(' '.join([text, *added])), added


def _mentions_absence(paragraph: str, entry: Dict[str, object]) -> bool:
    low = paragraph.lower()
    if not _ABSENCE_SENTENCE_RE.search(low):
        return False
    para_tokens = _content_tokens(paragraph)
    return any(
        _content_tokens(str(phrase or '')) & para_tokens
        for phrase in [entry.get('label'), *(entry.get('terms') or ())]
    )


def need_coverage_for_api(
    need_evidence: Sequence[Dict[str, object]],
    verdicts: Sequence[Dict[str, object]],
    guard_sentences: Sequence[str] = (),
) -> Dict[str, Any]:
    by_id = {v['need_id']: v for v in verdicts or ()}
    return {
        'needs': [
            {
                'need_id': e['need_id'],
                'label': e['label'],
                'query': e['query'],
                'verdict': (by_id.get(e['need_id']) or {}).get('verdict', e['data_verdict']),
                'verdict_source': (by_id.get(e['need_id']) or {}).get('source', 'data'),
                'data_verdict': e['data_verdict'],
                'n_reviews': e['n_reviews'],
                'n_pos': e['n_pos'],
                'n_neg': e['n_neg'],
                'best_sim': e['best_sim'],
                'evidence': [
                    {
                        k: c.get(k)
                        for k in (
                            'id',
                            'review_id',
                            'clause',
                            'rating',
                            'sim',
                            'polarity',
                            'source',
                        )
                    }
                    for c in e.get('candidates') or []
                    if c['id'] in set((by_id.get(e['need_id']) or {}).get('evidence') or [])
                ],
            }
            for e in need_evidence or ()
        ],
        'guard_sentences': list(guard_sentences or ()),
    }


def _join_labels(labels: Sequence[str]) -> str:
    labels = [mid_sentence_label(label) for label in labels if str(label or '').strip()]
    if not labels:
        return ''
    if len(labels) == 1:
        return labels[0]
    return ', '.join(labels[:-1]) + f' dan {labels[-1]}'


# --------------------------------------------------------------------------
# Presentasi: kutipan modal, penanda bukti, fallback tanpa LLM
# --------------------------------------------------------------------------


def need_snippet_keywords(need_evidence: Sequence[Dict[str, object]]) -> List[str]:
    """Kata kunci pemotongan snippet kutipan: label + terms need (bukan token retrieval)."""
    out: List[str] = []
    for entry in need_evidence or ():
        for phrase in [entry.get('label'), *(entry.get('terms') or ())]:
            phrase = _clean(phrase)
            if phrase and phrase.lower() not in {p.lower() for p in out}:
                out.append(phrase)
    return out


def _quote_row(entry: Dict[str, object], cand: Dict[str, object]) -> Dict[str, object]:
    return {
        'quote': cand.get('clause') or '',
        'quote_full': cand.get('quote_full') or cand.get('clause') or '',
        'rating': cand.get('rating'),
        'review_id': cand.get('review_id'),
        'author_name': cand.get('author_name'),
        'need_id': entry.get('need_id'),
        'need_label': entry.get('label'),
        'evidence_id': cand.get('id'),
        'sim': cand.get('sim'),
        'match_source': 'need',
        'reason': f'Membahas {entry.get("label")}',
    }


def need_modal_quotes(
    need_evidence: Sequence[Dict[str, object]],
    verdicts: Sequence[Dict[str, object]],
    *,
    max_per_need: int = 2,
    max_total: int = 4,
    max_caveats: int = 2,
) -> Tuple[List[Dict[str, object]], List[Dict[str, object]]]:
    """
    (kutipan pendukung, kutipan keluhan) untuk modal, diambil dari klausa need.

    Klausa yang dirujuk verdict didahulukan; pembagian bergiliran antar need supaya
    setiap need yang punya bukti mendapat minimal satu kutipan sebelum need lain dapat dua.
    """
    by_id = {v['need_id']: v for v in verdicts or ()}
    queues: List[Tuple[Dict[str, object], List[Dict[str, object]]]] = []
    caveats: List[Dict[str, object]] = []
    seen_reviews: set = set()
    for entry in need_evidence or ():
        verdict = by_id.get(entry['need_id']) or {}
        if verdict.get('verdict', entry.get('data_verdict')) == VERDICT_ABSENT:
            continue
        cited = list(verdict.get('evidence') or [])
        cands = sorted(
            entry.get('candidates') or [],
            key=lambda c: (c['id'] not in cited, -(c.get('sim') or 0.86)),
        )
        positives = [c for c in cands if c.get('polarity') != 'negative']
        queues.append((entry, positives[:max_per_need]))
        for cand in cands:
            if cand.get('polarity') == 'negative' and len(caveats) < max_caveats:
                caveats.append(_quote_row(entry, cand))
                break
    display: List[Dict[str, object]] = []
    for round_idx in range(max_per_need):
        for entry, positives in queues:
            if len(display) >= max_total or round_idx >= len(positives):
                continue
            cand = positives[round_idx]
            key = (cand.get('review_id'), cand.get('clause'))
            if key in seen_reviews:
                continue
            seen_reviews.add(key)
            display.append(_quote_row(entry, cand))
    return display, caveats


def need_support_predicate(
    need_evidence: Sequence[Dict[str, object]],
    verdicts: Sequence[Dict[str, object]],
):
    """
    Predikat klausa/potongan ringkasan yang MENDUKUNG kebutuhan user: memuat label/terms
    need yang verdict-nya didukung/campuran, atau tumpang tindih dengan klausa bukti
    positifnya, dan bukan keluhan. Menggantikan predikat berbasis keyword retrieval.
    """
    by_id = {v['need_id']: v for v in verdicts or ()}
    phrase_sets: List[set] = []
    clause_sets: List[set] = []
    for entry in need_evidence or ():
        verdict = (by_id.get(entry['need_id']) or {}).get('verdict', entry.get('data_verdict'))
        if verdict not in (VERDICT_SUPPORTED, VERDICT_MIXED):
            continue
        for phrase in [entry.get('label'), *(entry.get('terms') or ())]:
            tokens = _content_tokens(str(phrase or ''))
            if tokens:
                phrase_sets.append(tokens)
        for cand in entry.get('candidates') or []:
            if cand.get('polarity') == 'negative':
                continue
            tokens = _content_tokens(cand.get('clause') or '')
            if tokens:
                clause_sets.append(tokens)

    def _predicate(text: str) -> bool:
        text = _clean(text)
        if not text or not (phrase_sets or clause_sets):
            return False
        if clause_polarity(text) == 'negative':
            return False
        tokens = _content_tokens(text)
        if not tokens:
            return False
        if any(ps <= tokens for ps in phrase_sets):
            return True
        return any(len(cs & tokens) >= min(2, len(cs)) for cs in clause_sets)

    return _predicate


def deterministic_need_paragraph(
    shop_name: str,
    need_evidence: Sequence[Dict[str, object]],
    verdicts: Optional[Sequence[Dict[str, object]]] = None,
    *,
    avg_rating: Optional[float] = None,
) -> str:
    """Paragraf tanpa LLM yang dibangun dari verdict data per need (tanpa token retrieval)."""
    if verdicts is None:
        verdicts, _ = validate_need_verdicts([], need_evidence)
    by_id = {v['need_id']: v for v in verdicts or ()}
    name = _clean(shop_name) or 'Coffee shop ini'
    supported = [
        e['label']
        for e in need_evidence or ()
        if (by_id.get(e['need_id']) or {}).get('verdict') in (VERDICT_SUPPORTED, VERDICT_MIXED)
    ]
    if supported:
        intro = f'{name} layak dipertimbangkan untuk {_join_labels(supported)} menurut ulasan pengunjung'
    else:
        intro = f'{name} masuk daftar dari ulasan yang ada, tetapi kebutuhanmu belum banyak dibahas pengunjung'
    if avg_rating is not None:
        try:
            intro += f', dengan rata-rata rating {float(avg_rating):.1f}/5'
        except (TypeError, ValueError):
            pass
    parts = [intro + '.']
    absent = []
    for entry in need_evidence or ():
        verdict = by_id.get(entry['need_id'])
        if not verdict:
            continue
        if verdict['verdict'] == VERDICT_ABSENT:
            absent.append(entry['label'])
            continue
        sentence = coverage_sentence(entry, verdict)
        if sentence:
            parts.append(sentence)
    if absent:
        parts.append(
            f'Belum ada ulasan yang membahas {_join_labels(absent)}, jadi hal itu belum bisa dipastikan.'
        )
    return ' '.join(parts)


# --------------------------------------------------------------------------
# Generasi bersitasi: cek deterministik per kalimat (pengganti Claim Verifier LLM)
# --------------------------------------------------------------------------

_ABSENCE_SENTENCE_RE = re.compile(
    r'\b(?:belum ada|tidak ada (?:ulasan|yang|info|informasi|pengunjung)|tak ada|'
    r'belum (?:di)?sebut|belum (?:pernah )?(?:di)?bahas|belum bisa dipastikan|'
    r'tidak (?:di)?sebut|tidak (?:di)?bahas|belum ada info|belum (?:ada yang )?menyinggung|'
    r'(?:belum|tidak) (?:ada yang )?(?:membahas|menyebut|menyebutkan|mengulas)|'
    r'belum bisa dipastikan|belum diketahui)\b'
)
# Kata fakta konkret (harga, jam/waktu, fasilitas) yang hanya boleh muncul bila ada di
# klausa bukti, kebutuhan user, atau data profil toko. Ini menutup klaim bebas seperti
# "datang sebelum sore" atau "harganya kurang sebanding".
# Kata yang menyiratkan banyak ulasan; tidak jujur bila bukti need hanya satu ulasan.
_GENERALIZING_RE = re.compile(
    r'\b(?:pada umumnya|umumnya|kebanyakan|mayoritas|sebagian besar|rata-rata pengunjung'
    r'|banyak (?:pengunjung|ulasan|orang|yang|reviewer)|beberapa (?:pengunjung|ulasan|orang|reviewer)'
    r'|para pengunjung|selalu|sering disebut|banyak disebut)\b'
)


def _need_support_count(entry: Dict[str, object], cited_cands: Sequence[Dict[str, object]]) -> int:
    """Jumlah ulasan pendukung need sesuai arah kalimat: keluhan bila semua klausa dirujuk negatif."""
    if cited_cands and all(c.get('polarity') == 'negative' for c in cited_cands):
        return int(entry.get('n_neg') or 0)
    return int(entry.get('n_pos') or 0)


_FACT_TOKENS = frozenset(
    {
        'harga',
        'murah',
        'mahal',
        'terjangkau',
        'pricey',
        'budget',
        'promo',
        'diskon',
        'jam',
        'buka',
        'tutup',
        'pagi',
        'siang',
        'sore',
        'malam',
        'subuh',
        'weekend',
        'wifi',
        'internet',
        'sinyal',
        'parkir',
        'musholla',
        'salat',
        'stopkontak',
        'charge',
        'outdoor',
        'indoor',
        'smoking',
        'rokok',
        'merokok',
        'toilet',
        'lantai',
        'reservasi',
        'antri',
        'antre',
        'live',
        'musik',
        'music',
        'lift',
        'sofa',
        'kipas',
        'ac',
    }
)
# Kata penghubung gaya rekomendasi; tidak dihitung sebagai bukti tumpang tindih.
_GLUE_TOKENS = frozenset(
    {
        'pengunjung',
        'ulasan',
        'review',
        'menyebut',
        'bilang',
        'katanya',
        'menurut',
        'juga',
        'banget',
        'sangat',
        'cukup',
        'cocok',
        'pas',
        'karena',
        'jadi',
        'kalau',
        'soal',
        'terutama',
        'apalagi',
        'beberapa',
        'ada',
        'yang',
        'ini',
        'itu',
        'nya',
        'tempatnya',
        'disebut',
        'dibilang',
        'cari',
        'mencari',
        'kamu',
        'kalian',
        'rekomendasi',
    }
)


def citation_min_sim() -> float:
    return _env_float('COFIND_CITATION_MIN_SIM', 0.72)


def _sentence_text(item: object) -> str:
    if isinstance(item, dict):
        return _clean(item.get('text') or item.get('kalimat') or '')
    return _clean(item)


def _sentence_refs(item: object, key: str) -> List[str]:
    if not isinstance(item, dict):
        return []
    raw = item.get(key)
    if raw is None and key == 'evidence':
        raw = item.get('cite') or item.get('citations')
    if isinstance(raw, (str, int)):
        raw = [raw]
    return [str(r).strip() for r in raw or () if str(r).strip()]


@dataclass
class _CitationContext:
    """Data acuan cek sitasi, dibangun sekali per ringkasan toko."""

    need_evidence: Sequence[Dict[str, object]]
    clauses: Dict[str, Tuple[Dict[str, object], Dict[str, object]]]
    entry_by_need: Dict[str, Dict[str, object]]
    absent_entries: List[Dict[str, object]]
    absent_ids: set
    shop_tokens: set
    allowed_fact: set
    absent_tokens: List[Tuple[str, set]]


@dataclass
class _SentenceCheck:
    """Hasil cek satu kalimat: lolos, dibuang (alasan), atau perlu cek embedding."""

    decision: Optional[str] = None  # None = lolos, str = alasan dibuang
    detail: Optional[str] = None
    embed_clauses: Optional[List[str]] = None
    absence: bool = False


def _need_phrases(entry: Dict[str, object], *, with_query: bool) -> List[object]:
    head = [entry.get('label'), entry.get('query')] if with_query else [entry.get('label')]
    return [*head, *(entry.get('terms') or ())]


def _allowed_fact_tokens(
    need_evidence: Sequence[Dict[str, object]],
    extra_context: Sequence[str],
) -> set:
    """Fakta konkret yang boleh disebut: dari klausa, kebutuhan user, dan data profil."""
    allowed_fact = set()
    for entry in need_evidence or ():
        for phrase in _need_phrases(entry, with_query=True):
            allowed_fact |= _content_tokens(str(phrase or ''))
        for cand in entry.get('candidates') or []:
            allowed_fact |= _content_tokens(cand.get('clause') or '')
    for text in extra_context or ():
        allowed_fact |= _content_tokens(text)
    return allowed_fact


def _absent_need_tokens(
    need_evidence: Sequence[Dict[str, object]],
    absent_entries: List[Dict[str, object]],
) -> List[Tuple[str, set]]:
    """Token khas tiap need yang tidak dibahas ulasan."""
    evidence_tokens = set()
    for entry in need_evidence or ():
        for cand in entry.get('candidates') or []:
            evidence_tokens |= _content_tokens(cand.get('clause') or '')
    # Token khas need yang tidak dibahas: menyebutnya di luar kalimat ketiadaan = klaim tanpa bukti.
    # Token yang juga milik need lain yang punya bukti (mis. "berisik" untuk "tidak ribut")
    # dan kata negasi/kuantitas tidak khas, jadi tidak dipakai menandai klaim need absen.
    present_need_tokens = set()
    for entry in need_evidence or ():
        if entry in absent_entries:
            continue
        for phrase in _need_phrases(entry, with_query=True):
            present_need_tokens |= _content_tokens(str(phrase or ''))
    absent_tokens: List[Tuple[str, set]] = []
    for entry in absent_entries:
        for phrase in _need_phrases(entry, with_query=False):
            tokens = (
                _content_tokens(str(phrase or ''))
                - evidence_tokens
                - _GLUE_TOKENS
                - _NEGATION_TOKENS
                - present_need_tokens
            )
            if tokens:
                absent_tokens.append((entry['need_id'], tokens))
    return absent_tokens


def _build_citation_context(
    need_evidence: Sequence[Dict[str, object]],
    verdicts: Sequence[Dict[str, object]],
    shop_name: str,
    extra_context: Sequence[str],
) -> _CitationContext:
    """Indeks klausa per ID, need yang tidak dibahas, dan token acuan."""
    clauses: Dict[str, Tuple[Dict[str, object], Dict[str, object]]] = {}
    for entry in need_evidence or ():
        for cand in entry.get('candidates') or []:
            clauses[str(cand['id'])] = (entry, cand)
    verdict_by_need = {v['need_id']: v.get('verdict') for v in verdicts or ()}
    absent_entries = [
        e
        for e in need_evidence or ()
        if verdict_by_need.get(e['need_id'], e.get('data_verdict')) == VERDICT_ABSENT
    ]
    return _CitationContext(
        need_evidence=need_evidence,
        clauses=clauses,
        entry_by_need={e['need_id']: e for e in need_evidence or ()},
        absent_entries=absent_entries,
        absent_ids={e['need_id'] for e in absent_entries},
        shop_tokens=_content_tokens(shop_name),
        allowed_fact=_allowed_fact_tokens(need_evidence, extra_context),
        absent_tokens=_absent_need_tokens(need_evidence, absent_entries),
    )


def _judge_absence_sentence(
    text: str,
    tokens: set,
    cited: List[str],
    need_refs: List[str],
    ctx: _CitationContext,
) -> Optional[_SentenceCheck]:
    """Kalimat "belum ada ulasan ...": lolos bila soal need tak dibahas; None = cek biasa."""
    about_absent = (
        any(n in ctx.absent_ids for n in need_refs)
        or any(tokens & toks for _nid, toks in ctx.absent_tokens)
        or any(_mentions_absence(text, e) for e in ctx.absent_entries)
    )
    if about_absent:
        return _SentenceCheck(absence=True)
    about_supported = any(n not in ctx.absent_ids for n in need_refs) or any(
        _mentions_absence(text, e)
        for e in ctx.need_evidence or ()
        if e['need_id'] not in ctx.absent_ids
    )
    if not cited:
        # "Belum ada ulasan soal X" padahal X punya bukti = bertentangan dengan data;
        # ketiadaan untuk hal di luar kebutuhan user = tanpa dasar.
        return _SentenceCheck('contradicts_evidence' if about_supported else 'uncited')
    # Kalimat campuran yang tetap merujuk klausa: dinilai dengan cek biasa.
    return None


def _overgeneralized_needs(
    cited: List[str],
    need_refs: List[str],
    ctx: _CitationContext,
) -> List[str]:
    """Need yang dirujuk kalimat generalisasi tetapi didukung kurang dari 2 ulasan."""
    by_need: Dict[str, List[Dict[str, object]]] = {n: [] for n in need_refs}
    for cid in cited:
        entry_c, cand_c = ctx.clauses[cid]
        by_need.setdefault(entry_c['need_id'], []).append(cand_c)
    return [
        nid
        for nid, cands in by_need.items()
        if nid in ctx.entry_by_need and _need_support_count(ctx.entry_by_need[nid], cands) < 2
    ]


def _cited_support_tokens(cited: List[str], ctx: _CitationContext) -> set:
    """Kata isi dari klausa yang dirujuk beserta label/term need-nya."""
    support = set()
    for cid in cited:
        entry, cand = ctx.clauses[cid]
        support |= _content_tokens(cand.get('clause') or '')
        for phrase in _need_phrases(entry, with_query=False):
            support |= _content_tokens(str(phrase or ''))
    return support


_FACT_VARIANT_MAX_EXTRA = 3
# Fakta pendek tidak diberi toleransi: "buka" ~ "bukan", "jam" ~ "jamur".
_FACT_VARIANT_MIN_LEN = 5


def _fact_supported(token: str, allowed: set) -> bool:
    """
    Fakta ada di konteks, termasuk varian ejaan ulasan dengan akhiran tambahan
    ("indoorny" untuk indoor, "parkiran" untuk parkir).
    """
    if token in allowed:
        return True
    if len(token) < _FACT_VARIANT_MIN_LEN:
        return False
    return any(
        word.startswith(token) and len(word) - len(token) <= _FACT_VARIANT_MAX_EXTRA
        for word in allowed
    )


def _judge_sentence(item: object, text: str, ctx: _CitationContext) -> _SentenceCheck:
    """Terapkan aturan cek sitasi berurutan pada satu kalimat ringkasan."""
    low = text.lower()
    tokens = _content_tokens(text) - ctx.shop_tokens
    cited = [c for c in _sentence_refs(item, 'evidence') if c in ctx.clauses]
    need_refs = [n for n in _sentence_refs(item, 'need') if n in ctx.entry_by_need]

    if _ABSENCE_SENTENCE_RE.search(low):
        absence_check = _judge_absence_sentence(text, tokens, cited, need_refs, ctx)
        if absence_check is not None:
            return absence_check

    if any(toks <= tokens for _nid, toks in ctx.absent_tokens):
        return _SentenceCheck('absent_need_claim')
    unsupported = {
        tok for tok in tokens & _FACT_TOKENS if not _fact_supported(tok, ctx.allowed_fact)
    }
    if unsupported:
        return _SentenceCheck('unsupported_fact', ','.join(sorted(unsupported)))
    if not cited:
        return _SentenceCheck('uncited')
    if _GENERALIZING_RE.search(low):
        thin = _overgeneralized_needs(cited, need_refs, ctx)
        if thin:
            return _SentenceCheck('overgeneralized', ','.join(sorted(thin)))
    if (tokens - _GLUE_TOKENS) & _cited_support_tokens(cited, ctx):
        return _SentenceCheck()
    return _SentenceCheck(embed_clauses=[str(ctx.clauses[c][1].get('clause') or '') for c in cited])


def _apply_embedding_check(
    pending: List[Tuple[int, str, List[str]]],
    decisions: List[Optional[str]],
    use_embedding: bool,
    stats: Dict[str, object],
) -> None:
    """Kalimat tanpa kata isi bersama: lolos bila mirip (embedding) dengan klausa sitasinya."""
    if not pending:
        return
    ok_embed = False
    if use_embedding:
        try:
            from retrieval.dense import model_available, score_documents

            ok_embed = model_available()
        except Exception:
            ok_embed = False
    for idx, text, cited_clauses in pending:
        if not ok_embed:
            decisions[idx] = 'ungrounded'
            continue
        stats['embedding_checks'] = int(stats['embedding_checks']) + 1
        try:
            scores, _tel = score_documents(text, cited_clauses)
        except Exception:
            scores = []
        if not scores or max(scores) < citation_min_sim():
            decisions[idx] = 'ungrounded'


def _collect_kept_sentences(
    texts: List[str],
    decisions: List[Optional[str]],
    details: Dict[int, str],
    stats: Dict[str, object],
) -> List[str]:
    """Kalimat yang lolos; yang dibuang dicatat (alasan + teks) di statistik."""
    reasons: Dict[str, int] = stats['reasons']  # type: ignore[assignment]
    kept: List[str] = []
    for idx, (text, decision) in enumerate(zip(texts, decisions)):
        if decision is None:
            kept.append(text)
            continue
        reasons[decision] = reasons.get(decision, 0) + 1
        stats['dropped'] = int(stats['dropped']) + 1
        if idx == 0:
            stats['opening_dropped'] = True
        tag = f'{decision}:{details[idx]}' if idx in details else decision
        stats['dropped_texts'].append(f'[{tag}] {text[:220]}')  # type: ignore[union-attr]
    stats['kept'] = len(kept)
    return kept


def check_sentence_citations(
    sentences: Sequence[object],
    need_evidence: Sequence[Dict[str, object]],
    verdicts: Sequence[Dict[str, object]],
    *,
    shop_name: str = '',
    extra_context: Sequence[str] = (),
    use_embedding: bool = True,
) -> Tuple[List[str], Dict[str, object]]:
    """
    Cek deterministik kalimat ringkasan bersitasi. Return (kalimat lolos, statistik).

    Kalimat lolos bila:
      - merujuk ID klausa yang ada dan isinya tertelusur ke klausa itu (kata isi bersama,
        atau kemiripan embedding >= COFIND_CITATION_MIN_SIM), ATAU
      - kalimat ketiadaan ("belum ada ulasan ...") untuk need yang verdict-nya tidak_dibahas;
    dan tidak:
      - mengklaim hal positif/negatif tentang need yang tidak dibahas ulasan;
      - menyebut fakta konkret (harga, jam, fasilitas) yang tidak ada di klausa, kebutuhan
        user, atau data profil;
      - menggeneralisasi ("umumnya", "banyak pengunjung", ...) padahal need yang dirujuk
        hanya didukung kurang dari 2 ulasan (alasan: overgeneralized).
    """
    ctx = _build_citation_context(need_evidence, verdicts, shop_name, extra_context)
    stats: Dict[str, object] = {
        'method': 'citation',
        'sentences': 0,
        'kept': 0,
        'dropped': 0,
        'absence_sentences': 0,
        'embedding_checks': 0,
        'reasons': {},
        'dropped_texts': [],
    }
    pending_embedding: List[Tuple[int, str, List[str]]] = []
    decisions: List[Optional[str]] = []  # None = lolos, str = alasan dibuang
    details: Dict[int, str] = {}
    texts: List[str] = []

    for item in sentences or ():
        text = _sentence_text(item)
        if not text:
            continue
        idx = len(texts)
        texts.append(text)
        stats['sentences'] = int(stats['sentences']) + 1
        check = _judge_sentence(item, text, ctx)
        decisions.append(check.decision)
        if check.detail is not None:
            details[idx] = check.detail
        if check.absence:
            stats['absence_sentences'] = int(stats['absence_sentences']) + 1
        if check.embed_clauses is not None:
            pending_embedding.append((idx, text, check.embed_clauses))

    _apply_embedding_check(pending_embedding, decisions, use_embedding, stats)
    kept = _collect_kept_sentences(texts, decisions, details, stats)
    return kept, stats
