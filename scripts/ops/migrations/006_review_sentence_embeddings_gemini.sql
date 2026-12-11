-- Vektor per kalimat ulasan untuk lajur dense (COFIND_DENSE_CHUNKS=true), pengganti tabel
-- per klausa (005). Kalimat dipilih dari data/eval/embedding_granularity_experiment.json.
-- Tabel baru, bukan isi ulang tabel 005: hash teks dan model_id tidak berubah saat cara
-- memotong berubah, sehingga backfill tidak bisa mendeteksi potongan klausa yang tersisa.
-- Nama tabel: COFIND_REVIEW_CHUNK_EMBEDDINGS_TABLE (default <COFIND_REVIEW_EMBEDDINGS_TABLE>_sentences).
-- Isi: python scripts/ops/backfill_review_embeddings.py --chunks
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS public.review_embeddings_gemini_sentences (
    review_id BIGINT NOT NULL REFERENCES public.reviews(id) ON DELETE CASCADE,
    chunk_idx INTEGER NOT NULL,
    place_id TEXT NOT NULL,
    embedding vector(768) NOT NULL,
    model_id TEXT NOT NULL,
    source_text_hash TEXT NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (review_id, chunk_idx)
);

-- Lajur dense memfilter per toko kandidat lalu scan eksak; indeks place_id cukup.
CREATE INDEX IF NOT EXISTS review_embeddings_gemini_sentences_place_idx
    ON public.review_embeddings_gemini_sentences (place_id);

-- Sama seperti tabel publik lain: RLS aktif tanpa policy (anon/authenticated ditolak).
-- Flask memakai DATABASE_URL (pemilik tabel) sehingga tidak terpengaruh.
ALTER TABLE public.review_embeddings_gemini_sentences ENABLE ROW LEVEL SECURITY;
