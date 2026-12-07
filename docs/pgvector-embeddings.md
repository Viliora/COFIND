# pgvector review embeddings

## Overview

Dense vectors for hybrid retrieval are stored in Supabase pgvector (cosine).

| | Production (skripsi) | Code default (no env) |
|---|---|---|
| Encoder | `gemini-embedding-001` (`COFIND_EMBEDDING_PROVIDER=gemini`) | `intfloat/multilingual-e5-small` (local) |
| Dims (`COFIND_PGVECTOR_DIM`) | 768 (Matryoshka cut + L2-normalize, `retrieval/embedding.py`) | 384 |
| Table (`COFIND_REVIEW_EMBEDDINGS_TABLE`) | `review_embeddings_gemini` + `review_embeddings_gemini_chunks` | `review_embeddings` |

Production values are listed in [checklist-env-produksi.md](checklist-env-produksi.md). The E5 `query:`/`passage:` prefix (`retrieval.dense._embedding_encode_text`) only applies when an E5 model is configured; Gemini uses task types instead.

- **Write:** `features.reviews` CRUD calls `schedule_review_embedding_after_write` when `COFIND_EMBEDDING_STORE=pgvector` (sync or Celery if `COFIND_EMBEDDING_ASYNC=true`).
- **Read (per-id):** `retrieval.dense.score_reviews_by_id` loads vectors from Postgres; encodes the query only (+ backfill missing rows).
- **Read (Fase 2 ANN):** `retrieval.hybrid.score_shops_dense` uses `ann_search_reviews` when `COFIND_DENSE_USE_ANN` is on (default on for pgvector): the k nearest reviews **per shop** (`COFIND_DENSE_TOP_K`, default 5) scoped to the Fase 1 `place_id` set, then `topk_decay` aggregation per shop (`COFIND_DENSE_AGGREGATE`, weights 1, 1/2, 1/3, …). With `COFIND_DENSE_CHUNKS=true` a review's score is its closest clause chunk.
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

- SQL: join the embeddings table ⋈ `reviews`, filter `place_id IN (...)`, exact cosine distance with `ROW_NUMBER()` per shop (k = `COFIND_DENSE_TOP_K`). Not a global HNSW `LIMIT`: HNSW only sees ~`ef_search` neighbours before the per-shop filter, so some shops would get no rows. `COFIND_ANN_TOP_K` (default 300) only applies to the legacy `max` aggregate.
- Index: HNSW on the embedding column; optional `idx_reviews_place_id` on `reviews`.
- Fallback: if ANN errors or returns zero rows → encode reviews in-process (`_score_shops_dense_maxpool`, `COFIND_DENSE_MAX_REVIEWS` per shop) with the same aggregation (`topk_decay` or `max`).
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
2. Set the Gemini embedding env (provider, model, dim 768, tables) as in [checklist-env-produksi.md](checklist-env-produksi.md), then redeploy.
3. Backfill: `python scripts/ops/backfill_review_embeddings.py --refresh-stale` and `--chunks --refresh-stale` with production `DATABASE_URL`.
4. Optional: `COFIND_EMBEDDING_ASYNC=true` + Celery worker consuming `cofind.embed_review_task`.
5. Monitor: hybrid ms, `ann_usage_rate`, embedding coverage in Admin.
