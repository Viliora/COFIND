# Checklist Environment Variable Produksi

Target: backend + worker di **Railway**, frontend di **Vercel**, DB **Supabase**, Redis **Upstash**,
embedding **Gemini**. Disusun dari `.env` lokal dan variabel yang benar-benar dibaca kode.

Aturan umum:
- Isi di dashboard platform (Railway/Vercel), jangan commit nilai apa pun.
- `PORT` diisi Railway otomatis. Jangan di-set manual.
- Setelah mengubah variabel `VITE_*` di Vercel, wajib **redeploy** (nilai ditanam saat build).

---

## A. Railway: service `web` dan service `worker`

Gunakan **Shared Variables** Railway agar nilai yang sama tidak diketik dua kali. Worker
membutuhkan variabel yang sama dengan web (DB, Redis, LLM, embedding).

### A1. Rahasia dan koneksi (wajib)

| Variabel | Isi | Catatan |
|---|---|---|
| `DATABASE_URL` | Connection string **pooler** Supabase | IPv4-friendly. URL-encode karakter khusus di password (`@` jadi `%40`) |
| `REDIS_URL` | `rediss://default:PASS@xxx.upstash.io:6379` | Harus `rediss://` (TLS). Dipakai Celery dan cache vektor |
| `GEMINI_API_KEY` | Key Google AI Studio | Dipakai LLM **dan** embedding |
| `GOOGLE_PLACES_API_KEY` | Key Places API | **Opsional.** Hanya untuk sinkronisasi toko dari admin. Aplikasi tetap hidup tanpanya |
| `CORS_ORIGINS` | `https://<domain-vercel>` | Hanya domain produksi, **tanpa localhost**. Kalau kosong, default kode ikut membuka localhost |

### A2. Hanya bila fitur ambil ulasan dijalankan dari produksi

| Variabel | Catatan |
|---|---|
| `SEARCH_API_KEY` | SearchApi (ulasan Maps) |
| `SERPAPI_API_KEY` | Alternatif SerpApi |
| `COFIND_SEARCHAPI_DISABLED` | `0` = aktif, `1` = nonaktif. Set `1` bila tidak mau menghabiskan kuota |

Jika scraping/impor ulasan hanya dilakukan dari laptop, lewati A2.

### A3. Embedding Gemini (wajib konsisten dengan data di Supabase)

| Variabel | Nilai |
|---|---|
| `COFIND_EMBEDDING_PROVIDER` | `gemini` |
| `COFIND_EMBEDDING_MODEL` | `gemini-embedding-001` |
| `COFIND_PGVECTOR_DIM` | `768` |
| `COFIND_REVIEW_EMBEDDINGS_TABLE` | `review_embeddings_gemini` |
| `COFIND_EMBEDDING_STORE` | `pgvector` |
| `COFIND_SEMANTIC_GATE` | `true` |
| `COFIND_SEMANTIC_PRELOAD` | `true` |

Peringatan: ganti satu nilai saja (misalnya dimensi atau nama tabel) tanpa backfill ulang membuat
pencarian dense kosong atau error dimensi.

### A4. LLM

| Variabel | Nilai di `.env` Anda |
|---|---|
| `GEMINI_MODEL` | `gemini-3.8-flash` |
| `COFIND_LLM_MAX_RETRIES` | `1` |
| `COFIND_LLM_BACKOFF_FACTOR` | `0.8` |
| `COFIND_RATE_LIMIT_AUTH` / `COFIND_RATE_LIMIT_RECOMMEND` | `10/minute;50/hour` / `5/minute;60/hour` (bawaan; hitungan per worker, 429 bila terlampaui) |
| `COFIND_LLM_TIMEOUT_SECONDS` | `45` (batas tunggu satu panggilan Gemini) |
| `COFIND_GEMINI_EMBED_TIMEOUT_SECONDS` | `20` (batas tunggu satu request embedding) |
| `COFIND_LLM_MAX_CHAT_TOKENS_CAP` | salin dari `.env` |
| `COFIND_MODAL_QUOTE_LLM` | `false` |

### A5. Parameter pipeline rekomendasi (salin persis dari `.env` lokal agar hasil sama dengan evaluasi skripsi)

| Variabel | Nilai |
|---|---|
| `COFIND_INTENT_MIN_CANDIDATES` | `3` |
| `COFIND_BM25_BACKEND` | `postgres` |
| `COFIND_BM25_UNIT` | `shop` |
| `COFIND_RRF_K` | `60` |
| `COFIND_RRF_POOL_SIZE` | `20` |
| `COFIND_RRF_TIES` | `average` (default; boleh tidak diset) |
| `COFIND_RETRIEVAL_TOP_K` | `5` (sama dengan pool curation; toko urutan 4-5 menggantikan toko yang gugur karena kebutuhan user tidak dibahas ulasan) |
| `COFIND_RETRIEVAL_QUALITY_WEIGHT` | `0` |
| `COFIND_ANN_TOP_K` | `300` |
| `COFIND_DENSE_USE_ANN` | `true` |
| `COFIND_DENSE_AGGREGATE` | `topk_mean` (default; boleh tidak diset) |
| `COFIND_DENSE_TOP_K` | `5` |
| `COFIND_DENSE_MAX_REVIEWS` | `25` |
| `COFIND_DENSE_MIN_SIM` | `0` |
| `COFIND_DENSE_CHUNKS` | `true` (tabel `review_embeddings_gemini_sentences` harus sudah terisi, migrasi 006 + backfill `--chunks`) |
| `COFIND_RETRIEVAL_PARALLEL` | `true` |
| `COFIND_PROMPT_REVIEW_SCAN` / `_LIMIT` | `75` / `8` |
| `COFIND_QUERY_EXPANSION` | `true` |
| `COFIND_QUERY_EXPANSION_PER_PILL` / `_MAX_TERMS` | `5` / `18` |
| `COFIND_EVIDENCE_VERIFIER` | `true` |
| `COFIND_EVIDENCE_POOL` | `6` |
| `COFIND_SEMANTIC_THRESHOLD` | `0.82` |
| `COFIND_SEMANTIC_SCORE_CAP` | `0.6` |
| `COFIND_SEMANTIC_MAX_CLAUSES` | `70` |
| `COFIND_SEMANTIC_ENCODE_BUDGET` | `2000` |
| `COFIND_COVERAGE_SEMANTIC_MIN` | `0.65` |

### A6. Runtime dan Celery

| Variabel | Nilai | Catatan |
|---|---|---|
| `COFIND_LOG_LEVEL` | `INFO` | |
| `COFIND_RECOMMEND_VERBOSE` | `false` | |
| `COFIND_DB_POOL_SIZE` | `6` | Koneksi per proses gunicorn: 2 worker = 12 koneksi untuk web. Turunkan ke `4` jika kena batas koneksi Supabase |
| `CELERY_WORKER_CONCURRENCY` | `1` | |
| `COFIND_SUMMARY_TASK_TIME_LIMIT_SECONDS` | `300` | |
| `COFIND_SUMMARY_TASK_SOFT_TIME_LIMIT_SECONDS` | `240` | |
| `COFIND_JOB_RESULT_TTL_SECONDS` | `3600` | |
| `COFIND_EMBEDDING_ASYNC` | `true` bila ingin embed ulasan baru lewat Celery | Wajib ada worker + `REDIS_URL`  Worker harus di-deploy dari commit yang memuat perbaikan `sys.path` di `celery_app.py`; sebelum itu task gagal `No module named 'retrieval'` |
| `COFIND_EMBEDDING_REPAIR_INTERVAL_SECONDS` | `600` (default) | Jeda thread web yang membuat ulang vektor hilang/basi; `0` = mati |

---

## B. Jangan dibawa ke produksi

| Variabel | Alasan |
|---|---|
| `COFIND_QUERY_INTENT_ROUTING`, `COFIND_EVIDENCE_RELEVANCE`, `COFIND_LLM_MIN_FIT` | Tidak ada rujukan di kode (router intent sudah dihapus). Sisa lama di `.env` |
| `COFIND_CROSS_ENCODER`, `COFIND_CROSS_ENCODER_MODEL`, `COFIND_CE_RERANK`, `COFIND_CE_RERANK_CANDIDATES`, `COFIND_CE_RERANK_WEIGHT`, `COFIND_CE_PRELOAD` | Tidak dibaca kode mana pun (reranker di-hardcode `rrf` di `app.py`). Sisa percobaan lama |
| `COFIND_DEV_LLM_STRICT` | Khusus development |
| `COFIND_RAGAS_*`, `COFIND_EVAL_*` | Khusus evaluasi |
| `VITE_GOOGLE_MAPS_API_KEY`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | Ada di `.env` **backend** padahal Vite tidak membacanya dari sana. Letaknya di Vercel (bagian C) |
| `COFIND_EMBEDDING_DEVICE` | Hanya untuk embedding lokal/torch |
| `FLASK_DEBUG` | Jangan aktif di produksi |

---

## C. Vercel (frontend, Root Directory = `frontend-cofind`)

| Variabel | Isi | Catatan |
|---|---|---|
| `VITE_API_BASE` | `https://<service-web>.up.railway.app` | **Wajib**, HTTPS, tanpa slash di akhir. Tanpa ini frontend memanggil `/api` di domain Vercel sendiri |
| `VITE_SUPABASE_URL` | URL project Supabase | |
| `VITE_SUPABASE_ANON_KEY` | Publishable/anon key | **Jangan** `service_role` |
| `VITE_GOOGLE_MAPS_API_KEY` | Key Maps JavaScript API | Batasi dengan HTTP referrer ke domain Vercel (dan localhost untuk dev) |
| `VITE_MAP_PROVIDER` | Sesuai kebutuhan | Opsional, lihat `frontend-cofind/.env.example` |

Jangan di-set di produksi: `VITE_USE_REMOTE_API`, `VITE_DISABLE_AUTO_LOGIN` (flag development).
Semua `VITE_*` terlihat publik di browser, jadi jangan isi rahasia apa pun.

---

## D. Di luar environment variable (tetap perlu dicek)

- [ ] Migrasi pgvector 004, 005, dan 006 sudah dijalankan di Supabase
- [ ] Backfill embedding selesai (`backfill_review_embeddings.py`, plus `--chunks`)
- [ ] `scripts/ops/backfill_shop_review_tsv.py` sudah dijalankan (dibutuhkan `COFIND_BM25_BACKEND=postgres`)
- [ ] RLS dan auth Supabase dicek (`docs/rls-dan-auth-langkah-perbaikan.md`)
- [ ] Service **worker** di Railway memakai config file `/railway.worker.toml` (Settings > Config-as-code). Mengganti start command lewat dashboard saja tidak cukup, karena `railway.toml` di root menimpa setelan dashboard
- [ ] `data/review_vocab.txt` ter-commit (dibaca `slang_normalize.py`; bila hilang, koreksi huruf berulang berperilaku beda dari lokal)

## E. Verifikasi setelah deploy

- [ ] `GET <railway>/health` mengembalikan `200 {"status":"ok"}`
- [ ] `GET <railway>/health/deep` menunjukkan `llm_available: true`, `redis_ok: true`, `celery_worker_ok: true`
- [ ] Log startup menampilkan `Model siap: gemini-embedding-001 (gemini, dim=768)` dan `Database backend: postgresql`
- [ ] Dari domain Vercel: login, rekomendasi pill, rekomendasi free-text, modal ulasan berhasil
- [ ] Tidak ada error CORS di console browser
- [ ] RAM service web stabil (dashboard Railway) setelah beberapa request
