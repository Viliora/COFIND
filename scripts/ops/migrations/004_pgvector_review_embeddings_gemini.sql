-- pgvector: embedding Gemini (gemini-embedding-001, dipotong ke 768 dimensi, cosine).
-- Tabel BARU; review_embeddings (E5-384) tetap utuh untuk rollback.
-- Aktifkan di .env: COFIND_REVIEW_EMBEDDINGS_TABLE=review_embeddings_gemini
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS public.review_embeddings_gemini (
  review_id INTEGER PRIMARY KEY REFERENCES public.reviews(id) ON DELETE CASCADE,
  embedding vector(768) NOT NULL,
  model_id TEXT NOT NULL,
  source_text_hash TEXT NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS review_embeddings_gemini_hnsw_idx
  ON public.review_embeddings_gemini
  USING hnsw (embedding vector_cosine_ops);
