# Infrastruktur data: cache, vektor dense, dan sparse FTS

Dokumen ini menggabungkan tiga catatan lama (cache vs database, embedding pgvector, FTS Postgres).
Nilai env produksi lengkap ada di [checklist-env-produksi.md](checklist-env-produksi.md); urutan
operasional ada di [runbook-operasional.md](runbook-operasional.md).

## 1. Apa disimpan di mana

| Data | Penyimpanan | Catatan |
|---|---|---|
| Vektor dense ulasan | Postgres pgvector (`review_embeddings_gemini` dan `review_embeddings_gemini_sentences`) | Satu baris per ulasan (dan per kalimat); ditulis saat CRUD ulasan atau lewat Celery |
| Skor dense per toko (Fase 2) | Dihitung saat request | ANN per toko pada himpunan `place_id` Fase 1; tidak disimpan |
| Embedding kueri dan klausa | Memori, lalu Redis, lalu berkas `cache/*.json` (`core/vector_cache.py`, namespace `semantic_embeddings`) | Sementara; kunci Redis `cofind:vcache:<namespace>:<key>`. Folder `cache/` kosong dan di-ignore git bila Redis aktif |
| Verdict Evidence Verifier | Per request | Murah: embedding + aturan leksikal |
| Ringkasan rekomendasi (`explanation`) | Tidak di-cache | Dibangkitkan ulang per permintaan |
| Dokumen FTS per toko | `coffee_shops.review_document_text` dan `review_tsv` | Lihat bagian 3 |

`REDIS_URL` (Upstash) dipakai bersama untuk cache embedding **dan** broker Celery. Redis tidak
menggantikan pgvector untuk vektor ulasan. Kesehatan cache: `GET /api/admin/cache-health` (admin).

## 2. Dense: vektor ulasan di pgvector

| | Produksi (skripsi) | Default kode (tanpa env) |
|---|---|---|
| Encoder | `gemini-embedding-001` (`COFIND_EMBEDDING_PROVIDER=gemini`) | `intfloat/multilingual-e5-small` (lokal) |
| Dimensi (`COFIND_PGVECTOR_DIM`) | 768 (potong Matryoshka + normalisasi L2, `retrieval/embedding.py`) | 384 |
| Tabel (`COFIND_REVIEW_EMBEDDINGS_TABLE`) | `review_embeddings_gemini` + `review_embeddings_gemini_sentences` | `review_embeddings` |

Awalan `query:`/`passage:` (`retrieval.dense._embedding_encode_text`) hanya berlaku untuk model E5;
Gemini memakai task type.

- **Tulis:** CRUD di `features.reviews` memanggil `schedule_review_embedding_after_write` saat
  `COFIND_EMBEDDING_STORE=pgvector` (sinkron, atau Celery bila `COFIND_EMBEDDING_ASYNC=true`).
- **Perbaikan otomatis:** pembuatan vektor saat simpan hanya dicoba sekali (Celery: 3 kali ulang berjeda
  60 detik). Thread `cofind-embedding-repair` di `app.py` (`start_embedding_repair_loop`) setiap
  `COFIND_EMBEDDING_REPAIR_INTERVAL_SECONDS` (default 600, `0` = mati) membuat ulang vektor yang hilang
  atau basi di tabel per ulasan dan per kalimat, maksimal 50 ulasan per putaran. Kunci advisory Postgres
  memastikan hanya satu worker gunicorn yang bekerja. Backfill manual hanya untuk ganti model atau migrasi.
- **Redis mati saat mode async:** pengantrean gagal cepat (`retry=False`, connect timeout 3 detik) lalu
  jatuh ke embedding sinkron.
- **Baca per ID:** `retrieval.dense.score_reviews_by_id` memuat vektor dari Postgres dan hanya meng-encode kueri.
- **Baca Fase 2 (ANN):** `retrieval.hybrid.score_shops_dense` memakai `ann_search_reviews` bila
  `COFIND_DENSE_USE_ANN` aktif: *k* ulasan terdekat **per toko** (`COFIND_DENSE_TOP_K`, default 5)
  pada himpunan `place_id` Fase 1, lalu agregasi `topk_mean` (`COFIND_DENSE_AGGREGATE`: rata-rata
  min(n, k) ulasan teratas, bobot seragam). Dengan `COFIND_DENSE_CHUNKS=true`, skor sebuah ulasan adalah skor
  kalimat terdekatnya.
- **Mengapa bukan HNSW global:** SQL menggabungkan tabel embedding dengan `reviews`, memfilter
  `place_id IN (...)`, memakai jarak cosine eksak dengan `ROW_NUMBER()` per toko. HNSW dengan
  `LIMIT` global hanya melihat ~`ef_search` tetangga sebelum filter per toko, sehingga sebagian
  toko tidak mendapat baris. `COFIND_ANN_TOP_K` (default 300) hanya untuk agregasi `max` lama.
- **Cadangan:** bila ANN gagal atau kosong, ulasan di-encode di proses
  (`_score_shops_dense_maxpool`, `COFIND_DENSE_MAX_REVIEWS` per toko) dengan agregasi yang sama.
- **Telemetri:** `dense.pool` = `ann` atau `max` di log rekomendasi dan
  `recommendation_pipeline_runs.snapshot_json`.
- **Rollback:** `COFIND_EMBEDDING_STORE=cache` memakai jalur encode memori/Redis dan mematikan ANN.
  Baris `review_embeddings` tetap ada untuk diaktifkan lagi.

### Setup dan operasi

1. Migrasi: `python scripts/ops/run_pgvector_migration.py` (001, opsional 002 indeks `reviews.place_id`).
2. Atur env embedding Gemini (provider, model, dim 768, tabel) sesuai checklist produksi, lalu deploy ulang.
3. Backfill: `python scripts/ops/backfill_review_embeddings.py --refresh-stale` dan
   `--chunks --refresh-stale` dengan `DATABASE_URL` produksi. Uji dulu dengan `--dry-run --refresh-stale`
   (target: tanpa vektor dan basi = 0).
4. Opsional: `COFIND_EMBEDDING_ASYNC=true` dengan worker Celery yang menjalankan `cofind.embed_review_task`.
   Cek worker: `GET /health/deep` → `celery_worker_ok`.
5. Pantau: latensi hybrid, `ann_usage_rate`, dan cakupan embedding di dashboard admin
   (`/api/admin/dashboard` → `charts.embedding_stats`, `GET /api/admin/embedding-stats`).
6. Ganti model (`COFIND_EMBEDDING_MODEL`): jalankan ulang backfill; `model_id` dan
   `source_text_hash` menandai baris basi.

Cek cakupan:

```sql
SELECT COUNT(*) AS embedded FROM review_embeddings_gemini;
SELECT COUNT(*) AS reviews FROM reviews WHERE review_text IS NOT NULL;
```

## 3. Sparse: Postgres FTS (`review_tsv`)

Jalur sparse produksi memakai PostgreSQL full-text search pada kolom agregat per toko:
pencocokan `@@` (semua token inti, atau salah satu token ekspansi) lalu `ts_rank_cd`. Ini
**bukan BM25**: `ts_rank_cd` adalah cover density (Clarke dkk. 2000) tanpa IDF. Karena token
dokumen dideduplikasi saat refresh, setiap kata hanya punya satu posisi, sehingga kueri satu kata
memberi skor sama (0,1) ke semua toko yang cocok. Nilai lajur ini terutama berasal dari
filter pencocokannya. Skor seri diberi peringkat rata-rata di RRF (`COFIND_RRF_TIES=average`),
jadi urutan baris tabel tidak ikut menentukan hasil.

Alternatif BM25 memori `rank_bm25` per ulasan (`COFIND_BM25_UNIT=review`) diuji dan **lebih
buruk** (nDCG@3 −0,109, p = 0,047): pencocokannya OR, jadi hampir semua toko masuk lajur dan efek
filternya hilang. Lihat [kalibrasi-parameter.md §H](./kalibrasi-parameter.md).

| Env | Nilai |
|---|---|
| `COFIND_BM25_BACKEND` | `postgres` |
| `COFIND_BM25_UNIT` | `shop` (wajib; `review` memaksa fallback memori) |

- `coffee_shops.review_document_text`: metadata toko (nama, alamat, jam, snapshot Google,
  fasilitas) **ditambah gabungan seluruh teks ulasan**. Diisi oleh
  `retrieval.search_store.refresh_shop_search_document`.
- `coffee_shops.review_tsv`: `tsvector` dengan indeks GIN `idx_coffee_shops_review_tsv`.
- Tokenizer: konfigurasi `simple` + normalisasi slang saat refresh (bukan `tokenize_for_match` penuh di SQL).
- **Query expansion:** bila `COFIND_QUERY_EXPANSION=true`, token ekspansi (maks 5 frasa per pill:
  standar, typo, Inggris, lokal; `data/lexicon/query_expansion.json` skema v2) digabung ke
  `tsquery`: `(inti & ...) | (syn1 | syn2 | ...)` (`retrieval.fts.build_fts_tsquery`,
  `query/pill_lexicon.py`).

Backfill setelah impor ulasan besar atau saat pertama kali mengaktifkan `postgres`:

```bash
python scripts/ops/backfill_shop_review_tsv.py
python scripts/ops/backfill_shop_review_tsv.py --dry-run --limit 5
python scripts/ops/backfill_shop_review_tsv.py --place-id ChIJ...
```

Impor snapshot Google (`ingest/import_snapshot.py`) memanggil refresh FTS otomatis setelah commit
per toko (`fts_refreshed` / `fts_failed` di ringkasan JSON).

Verifikasi: `SELECT COUNT(*) FROM coffee_shops WHERE review_tsv IS NOT NULL;`. Telemetri Fase 2
harus menampilkan `bm25_backend: postgres` (bukan `bm25_postgres_skipped`).
