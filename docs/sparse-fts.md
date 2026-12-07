# Sparse retrieval: Postgres FTS (`review_tsv`)

Jalur sparse produksi dapat memakai **BM25 in-memory** (`rank_bm25`, per ulasan) atau **PostgreSQL full-text search** pada kolom agregat per toko.

## Env

| Variabel | Nilai sparse Postgres |
|----------|------------------------|
| `COFIND_BM25_BACKEND` | `postgres` |
| `COFIND_BM25_UNIT` | **`shop`** (wajib; `review` memaksa fallback memory) |

Lihat juga [`.env.example`](../.env.example).

## Skema

- `coffee_shops.review_document_text` — **metadata toko** (nama, alamat, jam, snapshot Google, fasilitas) **+ gabungan seluruh teks ulasan**
- `coffee_shops.review_tsv` — `tsvector` + indeks GIN (`idx_coffee_shops_review_tsv`)
- Isi: [`retrieval.search_store.refresh_shop_search_document`](../shop_search_store.py)

## Backfill

Setelah impor ulasan besar atau pertama kali mengaktifkan `postgres`:

```bash
python scripts/ops/backfill_shop_review_tsv.py
python scripts/ops/backfill_shop_review_tsv.py --dry-run --limit 5
python scripts/ops/backfill_shop_review_tsv.py --place-id ChIJ...
```

Impor snapshot Google (`import_google_reviews_from_snapshot.py`) otomatis memanggil refresh FTS **setelah commit** per toko (`fts_refreshed` / `fts_failed` di ringkasan JSON).

## Verifikasi

```sql
SELECT COUNT(*) AS shops_total FROM coffee_shops;
SELECT COUNT(*) AS shops_with_tsv
FROM coffee_shops
WHERE review_tsv IS NOT NULL;
```

Telemetry rekomendasi Fase 2: `bm25_backend: postgres` (bukan `bm25_postgres_skipped`).

## Query expansion (sinonim)

Bila `COFIND_QUERY_EXPANSION=true`, token expansion (maks **5 frasa per pill**: standard + typo + english + local, `data/lexicon/query_expansion.json` skema v2) digabung ke `tsquery`: `(inti & ...) | (syn1 | syn2 | ...)`. Lihat [`retrieval.fts.build_fts_tsquery`](../postgres_fts.py) dan [`query/pill_lexicon.py`](../pill_lexicon.py).

## Batasan
- Tokenizer FTS: konfigurasi `simple` + normalisasi slang di refresh (bukan `tokenize_for_match` penuh di query SQL).

Urutan runbook lengkap: [runbook-operasional.md](./runbook-operasional.md).