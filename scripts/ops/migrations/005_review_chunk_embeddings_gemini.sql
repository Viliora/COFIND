-- Vektor per potongan (klausa) ulasan untuk lajur dense (COFIND_DENSE_CHUNKS=true).
-- Skor ulasan = potongan terdekat; vektor per ulasan (review_embeddings_gemini) tetap
-- dipakai tahap need evidence. Nama tabel: COFIND_REVIEW_CHUNK_EMBEDDINGS_TABLE
-- (default <COFIND_REVIEW_EMBEDDINGS_TABLE>_chunks).
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS public.review_embeddings_gemini_chunks (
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
CREATE INDEX IF NOT EXISTS review_embeddings_gemini_chunks_place_idx
    ON public.review_embeddings_gemini_chunks (place_id);

-- Sama seperti tabel publik lain: RLS aktif tanpa policy (anon/authenticated ditolak).
-- Flask memakai DATABASE_URL (pemilik tabel) sehingga tidak terpengaruh.
ALTER TABLE public.review_embeddings_gemini_chunks ENABLE ROW LEVEL SECURITY;
