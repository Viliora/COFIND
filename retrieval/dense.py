"""
Gerbang makna (semantic gate) untuk pipeline rekomendasi Cofind.

Masalah yang diselesaikan: pencocokan kata kunci (kata utuh + imbuhan ringan) hanya
menangkap istilah yang ada di `PILL_MAPPING`. Ulasan bersifat subjektif, sehingga
"wifinya ngebut" atau "koneksinya kenceng" bisa lolos padahal maksudnya sama
dengan pill "wifi kencang".

Modul ini menambahkan jaring kedua: kalimat/klausa yang GAGAL pencocokan kata
dibandingkan maknanya dengan frasa acuan pill memakai sentence embedding
(cosine similarity). Perannya hanya penyaring murah — keputusan sentimen kutipan
ditentukan generation/evidence_verifier.py (relevansi embedding + polaritas leksikal).

Vektor yang sudah dihitung disimpan di core.vector_cache (memori → Redis → file),
jadi review yang sama tidak pernah di-encode dua kali.

Env:
  COFIND_SEMANTIC_GATE             aktifkan gerbang makna (default: true)
  COFIND_EMBEDDING_MODEL           model sentence-transformers
                                   (default: intfloat/multilingual-e5-small)
  COFIND_SEMANTIC_THRESHOLD        ambang cosine similarity 0..1 (default: 0.55)
  COFIND_SEMANTIC_MAX_CLAUSES      batas klausa yang di-encode per toko (default: 80)
  COFIND_SEMANTIC_BATCH_SIZE       batch encode (default: 32)
  COFIND_SEMANTIC_SCORE_CAP        batas kontribusi sinyal semantik ke skor (default: 0.6)
  COFIND_EMBEDDING_DEVICE          paksa device torch, mis. "cpu" (default: auto)
  COFIND_EMBEDDING_PROVIDER        "local" (sentence-transformers, default) atau "gemini"
                                   (gemini-embedding-001, lihat retrieval/embedding.py)
"""

from __future__ import annotations

import contextvars
import os
import re
import threading
import time
from typing import Dict, List, Optional, Sequence, Tuple

from core.log import get_logger
from core.vector_cache import PersistentCache, decode_vector, digest_key, encode_vector

DEFAULT_MODEL = 'intfloat/multilingual-e5-small'

logger = get_logger('semantic')

_MIN_CLAUSE_TOKENS = 2
_MAX_CLAUSE_CHARS = 350
# Pemisahan pada koma hanya untuk potongan yang cukup panjang; frasa pendek
# seperti "adem, nyaman" justru lebih jelas bila dibiarkan utuh.
_COMMA_SPLIT_MIN_TOKENS = 4

_SENTENCE_SPLIT_RE = re.compile(r'[.!?;\n\r]+|\u2026')
_CONTRAST_SPLIT_RE = re.compile(
    r'\s+(?:tapi|tetapi|namun|namun demikian|walaupun|walau|meskipun|meski|'
    r'sedangkan|sayangnya|padahal|cuma|kecuali|hanya saja|tp)\s+',
    re.IGNORECASE,
)
_COMMA_SPLIT_RE = re.compile(r'\s*,\s*')

# Titik/koma di dalam angka ("Rp 15.000", "4,5", "10.30") bukan batas kalimat/klausa.
# Diganti karakter pengganti sebelum memecah, dikembalikan setelahnya.
_NUM_DOT_RE = re.compile(r'(?<=\d)\.(?=\d)')
_NUM_COMMA_RE = re.compile(r'(?<=\d),(?=\d)')
_RUPIAH_DOT_RE = re.compile(r'\b(rp|idr)\.\s*(?=\d)', re.IGNORECASE)
_DOT_PLACEHOLDER = '․'
_COMMA_PLACEHOLDER = '‚'
# Emoji/simbol gambar tidak membawa makna untuk model teks dan hanya mengotori klausa.
_EMOJI_RE = re.compile('[\U0001f000-\U0001faff←-⇿⌀-⏿☀-➿⬀-⯿️‍]+')
# Kata sambung di awal klausa ("Tapi parkirnya sempit") bukan bagian isi klausa.
_LEADING_CONJ_RE = re.compile(
    r'^(?:tapi|tetapi|namun(?: demikian)?|walaupun|walau|meskipun|meski|sedangkan|'
    r'sayangnya|padahal|cuma|kecuali|hanya saja|tp|dan|serta|terus|trus|lalu)\s+',
    re.IGNORECASE,
)
_HAS_WORD_RE = re.compile(r'[A-Za-zÀ-ɏ]{3,}')

_cache = PersistentCache('semantic_embeddings')
_model = None
_model_error: Optional[str] = None
_model_lock = threading.Lock()
_encode_lock = threading.Lock()
_reference_cache: Dict[str, object] = {}
_reference_lock = threading.Lock()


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


def semantic_gate_enabled() -> bool:
    return _env_flag('COFIND_SEMANTIC_GATE', True)


def embedding_provider() -> str:
    raw = (os.getenv('COFIND_EMBEDDING_PROVIDER') or 'gemini').strip().lower()
    return raw if raw in ('local', 'gemini') else 'gemini'


def model_name() -> str:
    if embedding_provider() == 'gemini':
        from retrieval.embedding import DEFAULT_GEMINI_EMBEDDING_MODEL

        return (
            os.getenv('COFIND_EMBEDDING_MODEL') or DEFAULT_GEMINI_EMBEDDING_MODEL
        ).strip() or DEFAULT_GEMINI_EMBEDDING_MODEL
    return (os.getenv('COFIND_EMBEDDING_MODEL') or DEFAULT_MODEL).strip() or DEFAULT_MODEL


def similarity_threshold() -> float:
    # Default 0,55 berasal dari kalibrasi tests/smoke/smoke_threshold.py (16 klausa
    # berlabel): presisi 1,00 dan recall 0,88. Klausa topikal yang lolos berada di
    # 0,61-0,83, klausa tidak relevan tertinggi 0,35. Recall belum 1,00 karena
    # klausa implisit seperti "sinyal susah masuk di lantai dua" hanya 0,33.
    # Tabel presisi/recall per ambang: docs/kalibrasi-parameter.md.
    return _env_float('COFIND_SEMANTIC_THRESHOLD', 0.55, min_value=0.1, max_value=0.95)


def max_clauses_per_shop() -> int:
    return _env_int('COFIND_SEMANTIC_MAX_CLAUSES', 80, min_value=5, max_value=1000)


def encode_batch_size() -> int:
    return _env_int('COFIND_SEMANTIC_BATCH_SIZE', 32, min_value=1, max_value=256)


def semantic_score_cap() -> float:
    return _env_float('COFIND_SEMANTIC_SCORE_CAP', 0.6, min_value=0.0, max_value=1.0)


def encode_budget_per_request() -> int:
    """Batas klausa BARU yang boleh di-encode dalam satu request (0 = tanpa batas)."""
    return _env_int('COFIND_SEMANTIC_ENCODE_BUDGET', 1500, min_value=0, max_value=1_000_000)


# Budget encode per request hanya dipotong oleh klausa baru; klausa dari cache
# tidak menghabiskan budget.
_encode_budget_var = contextvars.ContextVar('cofind_semantic_encode_budget', default=None)


def begin_encode_budget(limit: Optional[int] = None):
    """Mulai budget encode untuk satu request; return token untuk reset."""
    value = encode_budget_per_request() if limit is None else int(limit)
    return _encode_budget_var.set(
        {'remaining': value if value > 0 else None, 'encoded': 0, 'throttled': 0}
    )


def reset_encode_budget(token) -> None:
    if token is None:
        return
    try:
        _encode_budget_var.reset(token)
    except ValueError:
        _encode_budget_var.set(None)


def encode_budget_state() -> Dict[str, object]:
    state = _encode_budget_var.get()
    return dict(state) if isinstance(state, dict) else {}


def _take_encode_budget(requested: int) -> int:
    state = _encode_budget_var.get()
    if not isinstance(state, dict):
        return requested
    remaining = state.get('remaining')
    if remaining is None:
        state['encoded'] = int(state.get('encoded') or 0) + requested
        return requested
    allowed = max(0, min(int(remaining), requested))
    state['remaining'] = int(remaining) - allowed
    state['encoded'] = int(state.get('encoded') or 0) + allowed
    if allowed < requested:
        state['throttled'] = int(state.get('throttled') or 0) + (requested - allowed)
    return allowed


def gate_config() -> Dict[str, object]:
    return {
        'enabled': semantic_gate_enabled(),
        'model': model_name(),
        'threshold': similarity_threshold(),
        'max_clauses_per_shop': max_clauses_per_shop(),
        'score_cap': semantic_score_cap(),
        'encode_budget': encode_budget_per_request(),
        'model_loaded': _model is not None,
        'model_error': _model_error,
    }


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------


def load_model():
    """
    Muat SentenceTransformer sekali per proses. Return None (tanpa raise) bila
    library/model tidak tersedia, supaya pipeline tetap jalan tanpa gerbang makna.
    """
    global _model, _model_error
    if _model is not None or _model_error is not None:
        return _model
    with _model_lock:
        if _model is not None or _model_error is not None:
            return _model
        started = time.perf_counter()
        if embedding_provider() == 'gemini':
            try:
                from retrieval.embedding import GeminiEmbedder

                dim = int(os.getenv('COFIND_PGVECTOR_DIM', '768') or '768')
                _model = GeminiEmbedder(model_name(), dim)
                logger.info(f'Model siap: {model_name()} (gemini, dim={dim})')
            except Exception as err:
                _model_error = str(err)[:200]
                _model = None
                logger.warning(f'Model tidak tersedia: {_model_error}')
            return _model
        try:
            from sentence_transformers import SentenceTransformer

            kwargs = {}
            device = (os.getenv('COFIND_EMBEDDING_DEVICE') or '').strip()
            if device:
                kwargs['device'] = device
            _model = SentenceTransformer(model_name(), **kwargs)
            expected_dim = int(os.getenv('COFIND_PGVECTOR_DIM', '768') or '768')
            try:
                dim_fn = (
                    getattr(_model, 'get_embedding_dimension', None)
                    or _model.get_sentence_embedding_dimension
                )
                actual_dim = int(dim_fn())
                if actual_dim != expected_dim:
                    raise ValueError(
                        f'COFIND_PGVECTOR_DIM={expected_dim} tetapi model={actual_dim}'
                    )
            except ValueError as dim_err:
                _model_error = str(dim_err)[:200]
                _model = None
                logger.warning(_model_error)
                return _model
            logger.info(
                f'Model siap: {model_name()} ({round((time.perf_counter() - started) * 1000)}ms)'
            )
        except Exception as err:
            _model_error = str(err)[:200]
            _model = None
            logger.warning(f'Model tidak tersedia: {_model_error}')
        return _model


def model_available() -> bool:
    return semantic_gate_enabled() and load_model() is not None


# --------------------------------------------------------------------------
# Pemecahan klausa
# --------------------------------------------------------------------------


def review_embed_max_chars() -> int:
    """
    Batas karakter teks yang di-encode (vektor per ulasan dan kueri). Terpisah dari batas
    klausa (_MAX_CLAUSE_CHARS) karena klausa sudah dipecah per kalimat/koma sebelum dipotong.
    Default = batas klausa, jadi perilaku tidak berubah kecuali env diisi.
    """
    return _env_int(
        'COFIND_REVIEW_EMBED_MAX_CHARS', _MAX_CLAUSE_CHARS, min_value=100, max_value=4000
    )


def clean_clause_for_embedding(value: str) -> str:
    """
    Teks yang di-embed (query dan chunk, simetris): normalisasi ringan (format, whitespace/
    tanda baca, huruf kecil, huruf berulang) lalu dipotong. Tanpa kamus slang.
    """
    from preprocessing.normalize import normalize_for_embedding

    return _clean_clause(normalize_for_embedding(value), limit=review_embed_max_chars())


def _clean_clause(value: str, limit: Optional[int] = None) -> str:
    cap = _MAX_CLAUSE_CHARS if limit is None else limit
    # Potong dulu, baru buang tanda baca tepi: kebalikannya meninggalkan tanda baca di ujung
    # potongan yang terbuang pada pemanggilan kedua (kunci vektor tidak cocok / tidak idempoten).
    cleaned = re.sub(r'\s+', ' ', str(value or '')).strip()[:cap]
    return cleaned.strip(' \t-–—•·"\',:;.')


def _token_count(value: str) -> int:
    return len([t for t in str(value or '').split() if t])


def _protect_numbers(text: object) -> str:
    """Buang emoji dan lindungi titik/koma di dalam angka sebelum teks dipecah."""
    raw = _EMOJI_RE.sub(' ', str(text or ''))
    raw = re.sub(r'\s+', ' ', raw).strip()
    if not raw:
        return ''
    raw = _RUPIAH_DOT_RE.sub(r'\1 ', raw)
    raw = _NUM_DOT_RE.sub(_DOT_PLACEHOLDER, raw)
    return _NUM_COMMA_RE.sub(_COMMA_PLACEHOLDER, raw)


def split_sentences(text: object, *, limit: Optional[int] = None) -> List[str]:
    """
    Pecah teks review per kalimat saja (tanda baca kuat), tanpa pemisah konjungsi kontras
    dan koma. Pelindung angka/emoji dan filter minimum sama dengan split_clauses, sehingga
    perbedaan keduanya hanya tingkat pemecahan. Satuan vektor lajur dense
    (review_embedding_chunks).
    """
    raw = _protect_numbers(text)
    if not raw:
        return []
    sentences: List[str] = []
    seen = set()
    for sentence in _SENTENCE_SPLIT_RE.split(raw):
        cleaned = _clean_clause(sentence)
        cleaned = cleaned.replace(_DOT_PLACEHOLDER, '.').replace(_COMMA_PLACEHOLDER, ',')
        if _token_count(cleaned) < _MIN_CLAUSE_TOKENS or not _HAS_WORD_RE.search(cleaned):
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        sentences.append(cleaned)
    if limit is not None and limit > 0:
        return sentences[:limit]
    return sentences


def split_clauses(text: object, *, limit: Optional[int] = None) -> List[str]:
    """
    Pecah teks review menjadi klausa yang dinilai terpisah.

    Tiga tingkat pemisah: tanda baca kuat, konjungsi kontras ("tapi", "namun", ...),
    lalu koma untuk potongan yang masih panjang. Hasilnya kalimat bernada campur
    seperti "kursinya bagus tapi ngga nyaman, wifinya bagus" dinilai per klausa.

    Pelindung: titik/koma di dalam angka ("Rp 15.000", "4,5") tidak memecah; emoji
    dibuang; kata sambung di awal klausa ("Tapi ...") dilepas; potongan tanpa kata
    (mis. "4/5") dibuang.
    """
    raw = _protect_numbers(text)
    if not raw:
        return []

    clauses: List[str] = []
    seen = set()

    def push(candidate: str) -> None:
        cleaned = _clean_clause(candidate)
        stripped = _LEADING_CONJ_RE.sub('', cleaned, count=1).strip()
        # Lepas kata sambung hanya bila sisanya masih klausa utuh; "walaupun mahal"
        # tetap dipertahankan karena "mahal" saja terlalu pendek.
        if _token_count(stripped) >= _MIN_CLAUSE_TOKENS:
            cleaned = stripped
        cleaned = cleaned.replace(_DOT_PLACEHOLDER, '.').replace(_COMMA_PLACEHOLDER, ',')
        if _token_count(cleaned) < _MIN_CLAUSE_TOKENS or not _HAS_WORD_RE.search(cleaned):
            return
        key = cleaned.lower()
        if key in seen:
            return
        seen.add(key)
        clauses.append(cleaned)

    for sentence in _SENTENCE_SPLIT_RE.split(raw):
        sentence = _clean_clause(sentence)
        if not sentence:
            continue
        for part in _CONTRAST_SPLIT_RE.split(sentence):
            part = _clean_clause(part)
            if not part:
                continue
            if ',' in part and _token_count(part) >= _COMMA_SPLIT_MIN_TOKENS:
                for chunk in _COMMA_SPLIT_RE.split(part):
                    push(chunk)
            else:
                push(part)

    if limit is not None and limit > 0:
        return clauses[:limit]
    return clauses


def review_embedding_chunks(text: object) -> List[str]:
    """
    Potongan ulasan untuk vektor lajur dense (COFIND_DENSE_CHUNKS): satu kalimat = satu
    potongan. Kalimat dipilih atas klausa dan ulasan utuh berdasarkan
    data/eval/embedding_granularity_experiment.json. Ulasan yang tidak menghasilkan kalimat
    (mis. satu kata) memakai teks kanoniknya bila minimal 6 karakter, supaya tiap ulasan
    embeddable punya vektor.
    """
    sentences = split_sentences(text)
    if sentences:
        return sentences
    canon = clean_clause_for_embedding(str(text or ''))
    return [canon] if len(canon) >= 6 else []


# --------------------------------------------------------------------------
# Embedding + cache
# --------------------------------------------------------------------------


def _uses_e5_prefix() -> bool:
    name = model_name().lower()
    return 'e5' in name or 'multilingual-e5' in name


def _embedding_encode_text(text: str, *, role: str = 'passage') -> str:
    """E5: query untuk kueri, passage untuk dokumen/klausa ulasan."""
    if _uses_e5_prefix():
        prefix = 'query' if role == 'query' else 'passage'
        return f'{prefix}: {text}'
    return text


def _cache_model_tag() -> str:
    # Gemini bisa dipotong ke dimensi berbeda; vektor cache harus dipisah per dimensi.
    if embedding_provider() == 'gemini':
        return f'{model_name()}@{os.getenv("COFIND_PGVECTOR_DIM", "768")}'
    return model_name()


def _cache_key(text: str, *, role: str = 'passage') -> str:
    return digest_key(_cache_model_tag(), 'v2', role, text.lower())


def embed_texts(texts: Sequence[str], *, role: str = 'passage') -> Dict[str, object]:
    """
    Vektor ter-normalisasi (cosine = dot product) per teks unik.
    Teks yang sudah pernah dihitung diambil dari cache, sisanya di-encode batch.
    """
    unique: List[str] = []
    seen = set()
    embed_cap = review_embed_max_chars()
    for text in texts or []:
        cleaned = _clean_clause(text, limit=embed_cap)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(cleaned)
    if not unique:
        return {}

    model = load_model()
    if model is None:
        return {}

    import numpy as np

    vectors: Dict[str, object] = {}
    cache_keys = {text: _cache_key(text, role=role) for text in unique}
    cached = _cache.get_many(cache_keys.values())
    missing: List[str] = []
    for text in unique:
        payload = cached.get(cache_keys[text])
        vector = decode_vector(payload) if payload is not None else None
        if vector is None or getattr(vector, 'size', 0) == 0:
            missing.append(text)
        else:
            vectors[text] = vector

    if missing:
        # Klausa dari cache selalu dipakai; hanya encoding baru yang dibatasi budget.
        allowed = _take_encode_budget(len(missing))
        missing = missing[:allowed]
    if missing:
        batch = encode_batch_size()
        # Encoding diserialisasi agar dua request paralel tidak berebut CPU.
        with _encode_lock:
            encode_inputs = [_embedding_encode_text(t, role=role) for t in missing]
            extra = {'role': role} if getattr(model, 'is_remote', False) else {}
            encoded = model.encode(
                encode_inputs,
                batch_size=batch,
                **extra,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        to_store = {}
        for text, vector in zip(missing, np.asarray(encoded)):
            vec = np.asarray(vector, dtype=np.float32)
            vectors[text] = vec
            to_store[cache_keys[text]] = encode_vector(vec)
        _cache.set_many(to_store)

    return vectors


def prefetch_review_vectors(review_lists: Sequence[Sequence[object]]) -> Dict[str, object]:
    """
    Ambil vektor semua kandidat sekaligus sebelum evidence dibangun per toko.

    Tanpa ini, tiap toko memicu satu query pgvector (vektor ulasan) dan satu `mget` Redis
    (vektor klausa) secara berurutan; dengan 7 kandidat itu puluhan detik latensi jaringan.
    Prefetch hanya mengisi cache memori; jalur per toko tetap sama dan tetap benar bila
    prefetch gagal.
    """
    import time

    started = time.perf_counter()
    telemetry: Dict[str, object] = {'review_vectors': 0, 'clause_keys': 0, 'clause_hits': 0}
    reviews = [r for rows in review_lists or [] for r in rows or []]
    if not reviews:
        return telemetry

    ids = []
    for review in reviews:
        if isinstance(review, dict) and review.get('id') is not None:
            try:
                ids.append(int(review['id']))
            except (TypeError, ValueError):
                continue
    try:
        from retrieval.embedding_store import prefetch_embeddings, use_pgvector_store

        if ids and use_pgvector_store():
            telemetry['review_vectors'] = prefetch_embeddings(ids)
    except Exception as err:
        telemetry['review_vectors_error'] = str(err)[:160]

    keys = []
    seen = set()
    for review in reviews:
        text = (
            review.get('text') or review.get('review_text') if isinstance(review, dict) else review
        )
        for clause in split_clauses(text):
            cleaned = _clean_clause(clause)
            if not cleaned or cleaned.lower() in seen:
                continue
            seen.add(cleaned.lower())
            keys.append(_cache_key(cleaned, role='passage'))
    telemetry['clause_keys'] = len(keys)
    if keys:
        try:
            telemetry['clause_hits'] = len(_cache.get_many(keys))
        except Exception as err:
            telemetry['clause_error'] = str(err)[:160]
    telemetry['ms'] = round((time.perf_counter() - started) * 1000, 1)
    return telemetry


def reference_embeddings(terms: Sequence[str]):
    """Matriks vektor frasa acuan pill (dihitung sekali per kombinasi frasa)."""
    cleaned = []
    seen = set()
    for term in terms or []:
        text = _clean_clause(term)
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(text)
    if not cleaned:
        return [], None

    signature = digest_key(_cache_model_tag(), '|'.join(sorted(t.lower() for t in cleaned)))
    with _reference_lock:
        hit = _reference_cache.get(signature)
    if hit is not None:
        return hit  # type: ignore[return-value]

    import numpy as np

    # Frasa acuan pendek (1-3 kata) tidak perlu dipecah klausa.
    vectors = embed_texts(cleaned)
    kept = [t for t in cleaned if t in vectors]
    if not kept:
        return [], None
    matrix = np.vstack([np.asarray(vectors[t], dtype=np.float32) for t in kept])
    result = (kept, matrix)
    with _reference_lock:
        _reference_cache[signature] = result
    return result


def similarity_matrix(clause_matrix, reference_matrix):
    """
    Cosine similarity antar dua matriks vektor ter-normalisasi.
    Memakai model.similarity() bila tersedia (sentence-transformers >= 3),
    fallback ke dot product numpy.
    """
    import numpy as np

    model = load_model()
    if model is not None and hasattr(model, 'similarity'):
        try:
            scores = model.similarity(clause_matrix, reference_matrix)
            return np.asarray(getattr(scores, 'cpu', lambda: scores)(), dtype=np.float32)
        except Exception as err:
            logger.debug(f'model.similarity gagal, pakai dot product numpy: {str(err)[:120]}')
    return (
        np.asarray(clause_matrix, dtype=np.float32)
        @ np.asarray(reference_matrix, dtype=np.float32).T
    )


def _embed_query_vector(query_text: str):
    import numpy as np

    vectors = embed_texts([query_text], role='query')
    key = clean_clause_for_embedding(query_text)
    vec = vectors.get(key)
    if vec is None:
        return None, key
    return np.asarray(vec, dtype=np.float32), key


def embed_query_vector(query_text: str):
    """Vektor query untuk ANN pgvector (L2-normalized, cosine = dot product)."""
    return _embed_query_vector(query_text)


def semantic_embedding_cache_stats() -> Dict[str, object]:
    return _cache.stats()


def score_reviews_by_id(query_text: str, items):
    from retrieval.embedding_store import (
        canonical_embedding_text,
        fetch_embeddings,
        is_embeddable,
        source_text_hash,
        upsert_review_embedding,
        use_pgvector_store,
    )
    from retrieval.embedding_store import (
        model_name as stored_model_name,
    )

    telemetry = {
        'documents': len(items or []),
        'encoded': 0,
        'skipped': None,
        'store': 'pgvector' if use_pgvector_store() else 'cache',
    }
    if not query_text or not items:
        telemetry['skipped'] = 'no_input'
        return [0.0] * len(items or []), telemetry
    if not model_available():
        telemetry['skipped'] = 'model_unavailable'
        return [0.0] * len(items), telemetry

    prepared = []
    for rid, raw in items:
        prepared.append((rid, raw or '', canonical_embedding_text(raw or '')))

    if not use_pgvector_store():
        return score_documents(query_text, [c for _, _, c in prepared])

    import numpy as np

    q, _ = _embed_query_vector(query_text)
    if q is None:
        telemetry['skipped'] = 'query_encode_failed'
        return [0.0] * len(items), telemetry

    ids = [int(r) for r, _, c in prepared if r is not None and c]
    fetched = fetch_embeddings(ids)
    expected_model = stored_model_name()
    scores = []
    encoded = 0
    for rid, raw, canon in prepared:
        if not canon:
            scores.append(0.0)
            continue
        vec = None
        if rid is not None:
            th = source_text_hash(canon)
            hit = fetched.get(int(rid))
            if hit and hit[1] == th and hit[2] == expected_model:
                vec = hit[0]
        if vec is None:
            one = embed_texts([canon])
            vec = one.get(canon)
            # Teks terlalu pendek memang tidak pernah disimpan: cukup skor dari vektor
            # (ter-cache), jangan upsert yang hanya berakhir DELETE setiap request.
            if vec is not None and rid is not None and is_embeddable(canon):
                upsert_review_embedding(int(rid), raw)
                hit = fetch_embeddings([int(rid)]).get(int(rid))
                if hit:
                    vec = hit[0]
        if vec is None:
            scores.append(0.0)
            continue
        encoded += 1
        scores.append(float(np.dot(q, np.asarray(vec, dtype=np.float32))))
    telemetry['encoded'] = encoded
    return scores, telemetry


def score_documents(
    query_text: str, documents: Sequence[str]
) -> Tuple[List[float], Dict[str, object]]:
    """
    Cosine similarity query vs tiap dokumen (vektor ter-normalisasi).
    Dipakai Hybrid Retrieval: satu vektor per ulasan, lalu max-pool per toko.
    Dokumen yang gagal di-encode mendapat skor 0.
    """
    telemetry: Dict[str, object] = {
        'documents': len(documents or []),
        'encoded': 0,
        'skipped': None,
    }
    if not query_text or not documents:
        telemetry['skipped'] = 'no_input'
        return [0.0] * len(documents or []), telemetry
    if not model_available():
        telemetry['skipped'] = 'model_unavailable'
        return [0.0] * len(documents), telemetry

    import numpy as np

    cleaned_docs = [clean_clause_for_embedding(doc) for doc in documents]
    query_key = clean_clause_for_embedding(query_text)
    query_vec = embed_texts([query_text], role='query').get(query_key)
    if query_vec is None:
        telemetry['skipped'] = 'query_encode_failed'
        return [0.0] * len(documents), telemetry
    doc_keys = [d for d in cleaned_docs if d]
    passage_vectors = embed_texts(doc_keys, role='passage') if doc_keys else {}

    q = np.asarray(query_vec, dtype=np.float32)
    scores: List[float] = []
    encoded = 0
    for doc in cleaned_docs:
        vec = passage_vectors.get(doc) if doc else None
        if vec is None:
            scores.append(0.0)
            continue
        encoded += 1
        scores.append(float(np.dot(q, np.asarray(vec, dtype=np.float32))))
    telemetry['encoded'] = encoded
    return scores, telemetry


# --------------------------------------------------------------------------
# Gerbang makna per review
# --------------------------------------------------------------------------


def match_reviews(
    reviews: Sequence[dict],
    reference_terms: Sequence[str],
    *,
    threshold: Optional[float] = None,
    max_clauses: Optional[int] = None,
) -> Tuple[Dict[int, dict], Dict[str, object]]:
    """
    Cari review yang maknanya dekat dengan frasa acuan meski tidak memuat katanya.

    Return (matches, telemetry):
      matches: index review -> {'score', 'clause', 'term'} untuk yang lolos ambang
      telemetry: ringkasan jumlah klausa/hit untuk logging
    """
    telemetry: Dict[str, object] = {
        'reviews': len(reviews or []),
        'clauses': 0,
        'matched_reviews': 0,
        'best_score': 0.0,
        'skipped': None,
    }
    if not reviews or not reference_terms:
        telemetry['skipped'] = 'no_input'
        return {}, telemetry
    if not model_available():
        telemetry['skipped'] = 'model_unavailable'
        return {}, telemetry

    limit = max_clauses if max_clauses is not None else max_clauses_per_shop()
    gate = threshold if threshold is not None else similarity_threshold()

    clause_owner: List[int] = []
    clause_texts: List[str] = []
    for idx, review in enumerate(reviews):
        if limit and len(clause_texts) >= limit:
            break
        text = review.get('text') if isinstance(review, dict) else review
        for clause in split_clauses(text):
            if limit and len(clause_texts) >= limit:
                break
            clause_texts.append(clause)
            clause_owner.append(idx)

    telemetry['clauses'] = len(clause_texts)
    if not clause_texts:
        telemetry['skipped'] = 'no_clauses'
        return {}, telemetry

    terms, reference_matrix = reference_embeddings(reference_terms)
    if reference_matrix is None:
        telemetry['skipped'] = 'no_reference'
        return {}, telemetry

    clause_vectors = embed_texts(clause_texts)
    usable = [
        (owner, text) for owner, text in zip(clause_owner, clause_texts) if text in clause_vectors
    ]
    if not usable:
        telemetry['skipped'] = 'encode_failed'
        return {}, telemetry

    import numpy as np

    clause_matrix = np.vstack(
        [np.asarray(clause_vectors[text], dtype=np.float32) for _, text in usable]
    )
    scores = similarity_matrix(clause_matrix, reference_matrix)
    if scores.ndim == 1:
        scores = scores.reshape(len(usable), -1)

    matches: Dict[int, dict] = {}
    best_overall = 0.0
    for row_idx, (owner, text) in enumerate(usable):
        row = scores[row_idx]
        best_col = int(np.argmax(row))
        best_score = float(row[best_col])
        best_overall = max(best_overall, best_score)
        if best_score < gate:
            continue
        current = matches.get(owner)
        if current is not None and current['score'] >= best_score:
            continue
        matches[owner] = {
            'score': round(best_score, 4),
            'clause': text,
            'term': terms[best_col] if best_col < len(terms) else '',
        }

    telemetry['matched_reviews'] = len(matches)
    telemetry['best_score'] = round(best_overall, 4)
    # Rata-rata skor review yang lolos, dipakai pemanggil sebagai tingkat keyakinan.
    telemetry['mean_score'] = (
        round(sum(item['score'] for item in matches.values()) / len(matches), 4) if matches else 0.0
    )
    return matches, telemetry


def flush_cache() -> None:
    """Simpan lapis file cache (dipanggil di akhir pipeline / batch job)."""
    _cache.flush()


def cache_stats() -> Dict[str, int]:
    return _cache.stats()
