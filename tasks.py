from __future__ import annotations

from celery_app import celery_app


@celery_app.task(
    bind=True,
    name='cofind.embed_review_task',
    max_retries=3,
    default_retry_delay=60,
)
def embed_review_task(self, review_id: int):
    """
    Buat atau perbarui vektor satu ulasan (tabel per ulasan dan, bila COFIND_DENSE_CHUNKS aktif,
    tabel per kalimat) dari teks ulasan di DB. Dipicu schedule_review_embedding_after_write saat
    COFIND_EMBEDDING_ASYNC=true. Gagal → dicoba ulang 3 kali berjeda 60 detik; bila tetap gagal,
    thread perbaikan berkala di app.py mengambilnya.
    """
    from core.db import get_connection
    from retrieval.embedding_store import (
        canonical_embedding_text,
        delete_review_embedding,
        is_embeddable,
        upsert_review_embedding,
        use_pgvector_store,
    )

    if not use_pgvector_store():
        return {'status': 'skipped', 'reason': 'not_pgvector'}
    rid = int(review_id)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute('SELECT review_text FROM reviews WHERE id = %s', (rid,))
        row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        return {'status': 'skipped', 'reason': 'review not found', 'review_id': rid}
    text = row[0] or ''
    if not is_embeddable(canonical_embedding_text(text)):
        # Ulasan kosong atau terlalu pendek (mis. dikosongkan setelah tugas diantrekan).
        delete_review_embedding(rid)
        return {'status': 'deleted', 'review_id': rid}
    if not upsert_review_embedding(rid, text):
        try:
            raise self.retry()
        except self.MaxRetriesExceededError:
            return {'status': 'error', 'message': 'upsert failed', 'review_id': rid}
    return {'status': 'success', 'review_id': rid}
