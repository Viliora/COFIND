-- Document expansion (doc2query) BM25: istilah prediksi LLM per ulasan.
-- Diisi scripts/build_review_expansions.py; dibaca review_expansion_store.py
-- bila COFIND_DOC_EXPANSION=true.
CREATE TABLE IF NOT EXISTS public.review_expansions (
  review_id BIGINT PRIMARY KEY REFERENCES public.reviews(id) ON DELETE CASCADE,
  place_id TEXT NOT NULL,
  expansion_terms TEXT NOT NULL,
  source_text_hash TEXT NOT NULL,
  model_id TEXT,
  prompt_version TEXT NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_review_expansions_place_id
  ON public.review_expansions (place_id);

-- Flask memakai DATABASE_URL (bypass RLS); tanpa policy = deny anon/authenticated.
ALTER TABLE public.review_expansions ENABLE ROW LEVEL SECURITY;
