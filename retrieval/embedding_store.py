"""
Persist review dense embeddings in Supabase pgvector (optional via COFIND_EMBEDDING_STORE).
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from core.db import get_connection
from core.log import get_logger
from retrieval.dense import clean_clause_for_embedding, embed_texts, model_name

logger = get_logger('semantic')

PGVECTOR_DIM = int(os.getenv('COFIND_PGVECTOR_DIM', '768'))


def embeddings_table() -> str:
    """
    Nama tabel vektor ulasan. Produksi: review_embeddings_gemini (set COFIND_REVIEW_EMBEDDINGS_TABLE
    bersama COFIND_PGVECTOR_DIM=768). Default review_embeddings (E5-384) hanya untuk instalasi
    baru tanpa env; tabel E5 lama di basis data produksi sudah dihapus.
    """
    raw = (os.getenv('COFIND_REVIEW_EMBEDDINGS_TABLE') or 'review_embeddings_gemini').strip()
    return raw if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', raw) else 'review_embeddings_gemini'


def chunk_embeddings_table() -> str:
    """
    Tabel vektor per potongan (kalimat) ulasan; dipakai lajur dense bila COFIND_DENSE_CHUNKS aktif.
    Tabel klausa lama (<tabel>_chunks) sengaja tidak dipakai ulang: hash teks dan model_id tidak
    berubah saat cara memotong berubah, sehingga isi lama tidak akan terdeteksi basi.
    """
    default = f'{embeddings_table()}_sentences'
    raw = (os.getenv('COFIND_REVIEW_CHUNK_EMBEDDINGS_TABLE') or default).strip()
    return raw if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', raw) else default


def dense_chunks_enabled() -> bool:
    """
    Lajur dense memakai vektor per kalimat (skor ulasan = potongan terbaik). Default: aktif.
    Bila tabel potongan belum ada/kosong, lajur dense jatuh ke vektor per ulasan.
    """
    raw = (os.getenv('COFIND_DENSE_CHUNKS') or 'true').strip().lower()
    return raw in ('1', 'true', 'yes', 'on')


def ensure_review_embedding_vector_dim() -> bool:
    """Selaraskan dimensi kolom vector dengan COFIND_PGVECTOR_DIM (idempotent, best-effort)."""
    if not use_pgvector_store():
        return False
    from core.db import get_connection

    dim = PGVECTOR_DIM
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute('CREATE EXTENSION IF NOT EXISTS vector')
        cur.execute(
            f'ALTER TABLE {embeddings_table()} ALTER COLUMN embedding TYPE vector(%s)',
            (dim,),
        )
        conn.commit()
        return True
    except Exception as err:
        conn.rollback()
        logger.warning(
            'ensure_review_embedding_vector_dim(%s) gagal (backfill ulang mungkin diperlukan): %s',
            dim,
            err,
        )
        return False
    finally:
        conn.close()


def embedding_store_mode() -> str:
    return (os.getenv('COFIND_EMBEDDING_STORE') or 'cache').strip().lower()


def use_pgvector_store() -> bool:
    return embedding_store_mode() == 'pgvector'


# Teks kanonik lebih pendek dari ini ("nice", "Cozy.") tidak disimpan sebagai vektor.
MIN_EMBEDDABLE_CHARS = 6


def canonical_embedding_text(review_text: str) -> str:
    return clean_clause_for_embedding(review_text or '')


def is_embeddable(canonical_text: str) -> bool:
    """True bila teks kanonik cukup panjang untuk disimpan di tabel vektor."""
    return len(canonical_text or '') >= MIN_EMBEDDABLE_CHARS


def source_text_hash(text: str) -> str:
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()


def _vector_literal(vec: Sequence[float]) -> str:
    parts = [f'{float(x):.8f}' for x in vec]
    return '[' + ','.join(parts) + ']'


def _parse_vector_text(raw: object) -> Optional[np.ndarray]:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s.startswith('[') or not s.endswith(']'):
        return None
    inner = s[1:-1].strip()
    if not inner:
        return None
    try:
        vals = [float(x) for x in inner.split(',')]
    except ValueError:
        return None
    if len(vals) != PGVECTOR_DIM:
        return None
    return np.asarray(vals, dtype=np.float32)


def upsert_review_embedding(review_id: int, review_text: str) -> bool:
    if not use_pgvector_store():
        return False
    canon = canonical_embedding_text(review_text)
    if not is_embeddable(canon):
        delete_review_embedding(review_id)
        return False
    vectors = embed_texts([canon])
    # embed_texts re-_clean_clause input; ujung truncate bisa punya ./- yang di-strip.
    lookup = clean_clause_for_embedding(canon)
    vec = vectors.get(lookup)
    if vec is None:
        vec = vectors.get(canon)
    if vec is None:
        return False
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    if arr.size != PGVECTOR_DIM:
        logger.warning('review %s embedding dim %s != %s', review_id, arr.size, PGVECTOR_DIM)
        return False
    text_hash = source_text_hash(canon)
    model_id = model_name()
    literal = _vector_literal(arr)
    now = datetime.utcnow().isoformat()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute('SELECT 1 FROM reviews WHERE id = %s', (review_id,))
        if not cur.fetchone():
            logger.debug('upsert_review_embedding(%s) dilewati: review tidak ada', review_id)
            return False
        sql = (
            f'INSERT INTO {embeddings_table()} (review_id, embedding, model_id, source_text_hash, updated_at) '
            'VALUES (%s, %s::vector, %s, %s, %s) '
            'ON CONFLICT (review_id) DO UPDATE SET '
            'embedding = EXCLUDED.embedding, model_id = EXCLUDED.model_id, '
            'source_text_hash = EXCLUDED.source_text_hash, updated_at = EXCLUDED.updated_at'
        )
        cur.execute(sql, (review_id, literal, model_id, text_hash, now))
        conn.commit()
        _forget_embedding(review_id)
    except Exception as err:
        conn.rollback()
        logger.warning('upsert_review_embedding(%s) gagal: %s', review_id, err)
        return False
    finally:
        conn.close()
    if dense_chunks_enabled():
        upsert_review_chunk_embeddings(review_id, review_text)
    return True


def upsert_review_chunk_embeddings(review_id: int, review_text: str) -> bool:
    """
    Tulis ulang vektor per potongan satu ulasan (hapus lama → embed batch → insert).
    Potongan = kalimat dari review_embedding_chunks; ulasan tanpa kalimat memakai teks kanoniknya.
    """
    if not use_pgvector_store():
        return False
    from retrieval.dense import review_embedding_chunks

    canon = canonical_embedding_text(review_text)
    chunks = review_embedding_chunks(review_text) if is_embeddable(canon) else []
    keys = [clean_clause_for_embedding(c) for c in chunks]
    keys = [k for k in keys if k]
    vectors: Dict[str, Any] = {}
    if keys:
        for text, vec in embed_texts(keys).items():
            vectors[text.lower()] = vec
    rows = []
    for idx, key in enumerate(keys):
        vec = vectors.get(key.lower())
        if vec is None:
            logger.warning('chunk embedding review %s potongan %s gagal di-encode', review_id, idx)
            return False
        arr = np.asarray(vec, dtype=np.float32).reshape(-1)
        if arr.size != PGVECTOR_DIM:
            return False
        rows.append((idx, _vector_literal(arr)))
    text_hash = source_text_hash(canon)
    model_id = model_name()
    now = datetime.utcnow().isoformat()
    table = chunk_embeddings_table()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute('SELECT place_id FROM reviews WHERE id = %s', (review_id,))
        found = cur.fetchone()
        cur.execute(f'DELETE FROM {table} WHERE review_id = %s', (review_id,))
        if found and rows:
            cur.executemany(
                f'INSERT INTO {table} (review_id, chunk_idx, place_id, embedding, model_id, '
                'source_text_hash, updated_at) VALUES (%s, %s, %s, %s::vector, %s, %s, %s)',
                [
                    (review_id, idx, str(found[0]), lit, model_id, text_hash, now)
                    for idx, lit in rows
                ],
            )
        conn.commit()
        return bool(found)
    except Exception as err:
        conn.rollback()
        logger.warning('upsert_review_chunk_embeddings(%s) gagal: %s', review_id, err)
        return False
    finally:
        conn.close()


def delete_review_embedding(review_id: int) -> None:
    if not use_pgvector_store():
        return
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM {embeddings_table()} WHERE review_id = %s', (review_id,))
        conn.commit()
        _forget_embedding(review_id)
    except Exception as err:
        conn.rollback()
        logger.debug('delete_review_embedding(%s): %s', review_id, err)
    finally:
        conn.close()
    if dense_chunks_enabled():
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute(
                f'DELETE FROM {chunk_embeddings_table()} WHERE review_id = %s', (review_id,)
            )
            conn.commit()
        except Exception as err:
            conn.rollback()
            logger.debug('delete chunk embeddings(%s): %s', review_id, err)
        finally:
            conn.close()


# Cache vektor ulasan per proses. Aman dari data basi karena pemanggil selalu mencocokkan
# source_text_hash + model_id; upsert/delete tetap membuang entri terkait.
_EMBEDDING_MEMO: Dict[int, Tuple[np.ndarray, str, str]] = {}
_EMBEDDING_MISSING: set = set()
_EMBEDDING_MEMO_LOCK = threading.Lock()
_EMBEDDING_MEMO_MAX = 50000


def _forget_embedding(review_id: int) -> None:
    with _EMBEDDING_MEMO_LOCK:
        _EMBEDDING_MEMO.pop(int(review_id), None)
        _EMBEDDING_MISSING.discard(int(review_id))


def clear_embedding_memo() -> None:
    with _EMBEDDING_MEMO_LOCK:
        _EMBEDDING_MEMO.clear()
        _EMBEDDING_MISSING.clear()


def _query_embeddings(ids: Sequence[int]) -> Dict[int, Tuple[np.ndarray, str, str]]:
    placeholders = ','.join(['%s'] * len(ids))
    conn = get_connection()
    try:
        cur = conn.cursor()
        q = (
            'SELECT review_id, embedding::text, source_text_hash, model_id '
            f'FROM {embeddings_table()} WHERE review_id IN ({placeholders})'
        )
        cur.execute(q, tuple(ids))
        out: Dict[int, Tuple[np.ndarray, str, str]] = {}
        for row in cur.fetchall():
            rid, emb_text, thash, mid = row[0], row[1], row[2], row[3]
            vec = _parse_vector_text(emb_text)
            if vec is not None:
                out[int(rid)] = (vec, str(thash or ''), str(mid or ''))
        return out
    finally:
        conn.close()


def fetch_embeddings(review_ids: Sequence[int]) -> Dict[int, Tuple[np.ndarray, str, str]]:
    """Vektor tersimpan per review_id; hanya id yang belum ada di cache proses yang di-query."""
    ids = list(dict.fromkeys(int(i) for i in review_ids if i is not None))
    if not ids or not use_pgvector_store():
        return {}
    out: Dict[int, Tuple[np.ndarray, str, str]] = {}
    with _EMBEDDING_MEMO_LOCK:
        pending = []
        for rid in ids:
            hit = _EMBEDDING_MEMO.get(rid)
            if hit is not None:
                out[rid] = hit
            elif rid not in _EMBEDDING_MISSING:
                pending.append(rid)
    if pending:
        fetched = _query_embeddings(pending)
        out.update(fetched)
        with _EMBEDDING_MEMO_LOCK:
            if len(_EMBEDDING_MEMO) + len(fetched) > _EMBEDDING_MEMO_MAX:
                _EMBEDDING_MEMO.clear()
                _EMBEDDING_MISSING.clear()
            _EMBEDDING_MEMO.update(fetched)
            _EMBEDDING_MISSING.update(rid for rid in pending if rid not in fetched)
    return out


def prefetch_embeddings(review_ids: Sequence[int]) -> int:
    """Ambil vektor banyak ulasan sekaligus (satu query) ke cache proses. Return jumlah baru."""
    if not use_pgvector_store():
        return 0
    with _EMBEDDING_MEMO_LOCK:
        before = len(_EMBEDDING_MEMO)
    fetch_embeddings(review_ids)
    with _EMBEDDING_MEMO_LOCK:
        return max(0, len(_EMBEDDING_MEMO) - before)


def sync_review_embedding_after_write(review_id: int, review_text: str) -> None:
    if not use_pgvector_store():
        return
    try:
        upsert_review_embedding(review_id, review_text)
    except Exception as err:
        logger.warning('sync_review_embedding_after_write(%s): %s', review_id, err)


def embedding_async_enabled() -> bool:
    raw = (os.getenv('COFIND_EMBEDDING_ASYNC') or 'false').strip().lower()
    return raw in ('1', 'true', 'yes', 'on')


def review_embeddings_deferred() -> bool:
    """Tunda embedding (mis. batch fetch ulasan dulu, backfill belakangan)."""
    raw = (os.getenv('COFIND_DEFER_REVIEW_EMBEDDING') or '').strip().lower()
    return raw in ('1', 'true', 'yes', 'on')


def schedule_review_embedding_after_write(review_id: int, review_text: str) -> None:
    """Sync upsert atau queue Celery bila COFIND_EMBEDDING_ASYNC=true."""
    if review_embeddings_deferred():
        return
    if not use_pgvector_store():
        return
    if embedding_async_enabled():
        try:
            from tasks import embed_review_task

            embed_review_task.delay(int(review_id))
            return
        except Exception as err:
            logger.warning(
                'schedule_review_embedding async(%s) gagal, sync: %s',
                review_id,
                err,
            )
    sync_review_embedding_after_write(review_id, review_text)


def fetch_embedding_coverage_stats() -> Dict[str, Any]:
    """Hitung coverage review_embeddings vs ulasan yang bisa di-embed."""
    store_mode = embedding_store_mode()
    model_id = model_name()
    embedded_count = 0
    latest_updated_at = None
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) FROM {embeddings_table()}')
        row = cur.fetchone()
        embedded_count = int(row[0] if row else 0)
        cur.execute(f'SELECT MAX(updated_at) FROM {embeddings_table()}')
        row = cur.fetchone()
        if row and row[0] is not None:
            latest_updated_at = str(row[0])
        cur.execute(
            'SELECT r.review_text, e.source_text_hash, e.model_id FROM reviews r '
            f'LEFT JOIN {embeddings_table()} e ON e.review_id = r.id '
            'WHERE r.review_text IS NOT NULL'
        )
        review_rows = cur.fetchall()
    finally:
        conn.close()

    embeddable_count = 0
    stale_count = 0
    for text, stored_hash, stored_model in review_rows:
        canon = canonical_embedding_text(text or '')
        if not is_embeddable(canon):
            continue
        embeddable_count += 1
        if stored_hash is not None and (
            stored_hash != source_text_hash(canon) or stored_model != model_id
        ):
            stale_count += 1
    ratio = float(embedded_count) / float(embeddable_count) if embeddable_count > 0 else None
    return {
        'store_mode': store_mode,
        'model_id': model_id,
        'pgvector_dim': PGVECTOR_DIM,
        'embeddable_count': embeddable_count,
        'embedded_count': embedded_count,
        'stale_count': stale_count,
        'coverage_ratio': round(ratio, 4) if ratio is not None else None,
        'coverage_percent': round(100.0 * ratio, 1) if ratio is not None else None,
        'latest_updated_at': latest_updated_at,
    }


def ann_search_reviews(
    query_vector: np.ndarray,
    place_ids: Sequence[str],
    *,
    limit: int = 300,
    per_place_k: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    ANN cosine scoped ke place_id (Fase 1). Butuh pgvector + index HNSW.

    per_place_k=None: `limit` baris terdekat secara global (toko yang ulasan terbaiknya
    di luar batas tidak muncul sama sekali).
    per_place_k=k: k ulasan terdekat untuk SETIAP toko (jarak eksak + ROW_NUMBER per toko),
    sehingga skor tiap toko dihitung dari ulasannya sendiri.
    """
    telemetry: Dict[str, Any] = {
        'rows_returned': 0,
        'ann_ms': 0.0,
        'ann_top_k': int(limit),
        'per_place_k': int(per_place_k) if per_place_k else None,
        'error': None,
    }
    if not use_pgvector_store():
        telemetry['error'] = 'not_pgvector'
        return [], telemetry

    pids = [str(p).strip() for p in (place_ids or []) if str(p).strip()]
    if not pids or query_vector is None:
        telemetry['error'] = 'no_input'
        return [], telemetry

    arr = np.asarray(query_vector, dtype=np.float32).reshape(-1)
    if arr.size != PGVECTOR_DIM:
        telemetry['error'] = f'bad_dim_{arr.size}'
        return [], telemetry

    literal = _vector_literal(arr)
    cap = max(1, min(int(limit), 5000))
    # Vektor dari model lain (mis. sisa E5) tidak boleh ikut dibandingkan dengan kueri.
    active_model = model_name()
    use_chunks = dense_chunks_enabled()
    telemetry['unit'] = 'chunk' if use_chunks else 'review'
    if use_chunks:
        # Skor ulasan = potongan (kalimat) terdekat; lalu k ulasan terdekat per toko atau
        # `limit` ulasan terdekat global. Scan eksak, sama alasannya dengan mode per ulasan.
        per_review = (
            'SELECT c.review_id, c.place_id, MIN(c.embedding <=> %s::vector) AS distance '
            f'FROM {chunk_embeddings_table()} c '
            'WHERE c.place_id = ANY(%s::text[]) AND c.model_id = %s '
            'GROUP BY c.review_id, c.place_id'
        )
        if per_place_k:
            k = max(1, min(int(per_place_k), 50))
            sql = (
                'SELECT review_id, place_id, distance FROM ('
                '  SELECT review_id, place_id, distance, ROW_NUMBER() OVER ('
                '    PARTITION BY place_id ORDER BY distance) AS rn '
                f'  FROM ({per_review}) per_review'
                ') ranked WHERE rn <= %s'
            )
            params: List[Any] = [literal, pids, active_model, k]
        else:
            sql = f'SELECT review_id, place_id, distance FROM ({per_review}) per_review ORDER BY distance LIMIT %s'
            params = [literal, pids, active_model, cap]
    elif per_place_k:
        # Jarak EKSAK per toko (window function), bukan indeks HNSW: pencarian HNSW dengan
        # filter place_id hanya melihat ~ef_search tetangga global lalu menyaring, sehingga
        # toko yang ulasannya tidak masuk tetangga global bisa tidak mendapat baris sama sekali.
        # Corpus kecil (~1.000 ulasan), jadi scan eksak tetap murah.
        k = max(1, min(int(per_place_k), 50))
        sql = (
            'SELECT review_id, place_id, distance FROM ('
            '  SELECT re.review_id, r.place_id, (re.embedding <=> %s::vector) AS distance, '
            '         ROW_NUMBER() OVER ('
            '           PARTITION BY r.place_id ORDER BY re.embedding <=> %s::vector'
            '         ) AS rn '
            f'  FROM {embeddings_table()} re '
            '  INNER JOIN reviews r ON r.id = re.review_id '
            '  WHERE r.place_id = ANY(%s::text[]) AND re.model_id = %s'
            ') ranked WHERE rn <= %s'
        )
        params = [literal, literal, pids, active_model, k]
    else:
        placeholders = ','.join(['%s'] * len(pids))
        sql = (
            'SELECT re.review_id, r.place_id, (re.embedding <=> %s::vector) AS distance '
            f'FROM {embeddings_table()} re '
            'INNER JOIN reviews r ON r.id = re.review_id '
            f'WHERE r.place_id IN ({placeholders}) AND re.model_id = %s '
            'ORDER BY re.embedding <=> %s::vector '
            'LIMIT %s'
        )
        params = [literal, *pids, active_model, literal, cap]
    t0 = time.perf_counter()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, tuple(params))
        out: List[Dict[str, Any]] = []
        for rid, pid, dist in cur.fetchall():
            distance = float(dist or 0.0)
            similarity = max(0.0, min(1.0, 1.0 - distance))
            out.append(
                {
                    'review_id': int(rid),
                    'place_id': str(pid),
                    'similarity': similarity,
                }
            )
        telemetry['rows_returned'] = len(out)
        return out, telemetry
    except Exception as err:
        telemetry['error'] = str(err)[:200]
        logger.warning('ann_search_reviews gagal: %s', err)
        return [], telemetry
    finally:
        conn.close()
        telemetry['ann_ms'] = round((time.perf_counter() - t0) * 1000, 1)
