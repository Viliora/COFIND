-- pgvector: satu embedding per review (384-dim, cosine / MiniLM)
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS public.review_embeddings (
  review_id INTEGER PRIMARY KEY REFERENCES public.reviews(id) ON DELETE CASCADE,
  embedding vector(384) NOT NULL,
  model_id TEXT NOT NULL,
  source_text_hash TEXT NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS review_embeddings_hnsw_idx
  ON public.review_embeddings
  USING hnsw (embedding vector_cosine_ops);
