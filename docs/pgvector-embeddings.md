# pgvector review embeddings

## Overview

Dense vectors for hybrid retrieval are stored in **`review_embeddings`** (Supabase pgvector, 384 dims, cosine). Default encoder: **`intfloat/multilingual-e5-small`** (`COFIND_EMBEDDING_MODEL`); E5 uses automatic `query:` prefix in `retrieval.dense._embedding_encode_text`.

- **Write:** `features.reviews` CRUD calls `schedule_review_embedding_after_write` when `COFIND_EMBEDDING_STORE=pgvector` (sync or Celery if `COFIND_EMBEDDING_ASYNC=true`).
- **Read (per-id):** `retrieval.dense.score_reviews_by_id` loads vectors from Postgres; encodes the query only (+ backfill missing rows).
- **Read (Fase 2 ANN):** `retrieval.hybrid.score_shops_dense` uses `ann_search_reviews` when `COFIND_DENSE_USE_ANN` is on (default on for pgvector): top-K reviews scoped to `place_id` from Fase 1, then max-pool per shop.
- **Rollback:** set `COFIND_EMBEDDING_STORE=cache` (legacy Redis/file via `core/vector_cache.py`); ANN auto-off in cache mode.

See also [cache-and-persistence.md](cache-and-persistence.md).

## Setup

1. Apply migrations: `python scripts/ops/run_pgvector_migration.py` (001 + optional 002 `reviews.place_id` index).
2. Sparse (jika `COFIND_BM25_BACKEND=postgres`): `python scripts/ops/backfill_shop_review_tsv.py` — lihat [sparse-fts.md](sparse-fts.md)
3. Backfill dense: `set COFIND_EMBEDDING_STORE=pgvector` then `python scripts/ops/backfill_review_embeddings.py` (jika skrip ada) atau jadwal embedding saat impor
4. Enable in production (Railway): `COFIND_EMBEDDING_STORE=pgvector`, `COFIND_DENSE_USE_ANN=true` (default when pgvector).
5. Verify: `python scripts/ops/backfill_review_embeddings.py --dry-run --refresh-stale` (tanpa vektor & basi = 0)
6. Admin dashboard: coverage % on `/api/admin/dashboard` → `charts.embedding_stats`.

## ANN (scoped)

- SQL: join `review_embeddings` ⋈ `reviews`, filter `place_id IN (...)`, `ORDER BY embedding <=> query`, `LIMIT COFIND_ANN_TOP_K` (default 300).
- Index: HNSW on `review_embeddings.embedding`; optional `idx_reviews_place_id` on `reviews`.
- Fallback: if ANN error or zero rows → legacy max-pool (`COFIND_DENSE_MAX_REVIEWS` per shop).
- Telemetry: `dense.pool` = `ann` | `max` in recommendation logs and `recommendation_pipeline_runs.snapshot_json`.

## Coverage SQL

```sql
SELECT COUNT(*) AS embedded FROM review_embeddings;
SELECT COUNT(*) AS reviews FROM reviews WHERE review_text IS NOT NULL;
```

Compare with Admin **Coverage embedding** or `GET /api/admin/embedding-stats`.

## Model change

If `COFIND_EMBEDDING_MODEL` changes, re-run backfill (`model_id` + `source_text_hash` invalidate stale rows).

## Production (Railway)

1. Set `COFIND_EMBEDDING_STORE=pgvector` on web (+ worker if async embed).
2. Redeploy (sentence-transformers on image).
3. Backfill: `python scripts/ops/backfill_review_embeddings.py` with production `DATABASE_URL`.
4. Optional: `COFIND_EMBEDDING_ASYNC=true` + Celery worker consuming `cofind.embed_review_task`.
5. Monitor: hybrid ms, `ann_usage_rate`, embedding coverage in Admin.
