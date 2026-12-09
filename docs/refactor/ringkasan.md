# Ringkasan refactor: sebelum → sesudah

Pembanding: tag `skripsi-bab4` (titik aman sebelum refactor) dan branch `refactor/clean-code`
(53+ commit). Refactor ini murni: perilaku API, skema DB, dan hasil retrieval tidak berubah.
Buktinya adalah golden snapshot (`scripts/eval/check_golden.py --full`) yang identik di setiap
fase. Satu-satunya perbaikan perilaku adalah T9 (embed ulang vektor di setiap request), dikerjakan
atas permintaan pengguna di commit `fix(embedding)` yang terpisah.

Dokumen pendamping:
- Inventaris per file (dulu `audit.md`) sudah dihapus karena tugasnya selesai; riwayatnya ada di git history.
- [peta-nama-file.md](peta-nama-file.md): nama modul lama → baru.
- [temuan.md](temuan.md): bug/risiko yang ditemukan (T1–T22) dan statusnya.

## 1. Angka utama

| Ukuran | Sebelum | Sesudah |
|---|---|---|
| File ter-track di git | 1.039 | 461 |
| File konfigurasi alat AI/editor (`.cursor`, `.agents`, `.codex`, `.impeccable`) | 253 | 0 (tetap di disk, keluar dari git) |
| Modul `.py` di root repo | 70 | 3 (`app.py`, `tasks.py`, `celery_app.py`) |
| Paket backend | `api/`, `recommendation/` | `core/`, `preprocessing/`, `query/`, `retrieval/`, `generation/`, `recommendation/`, `features/`, `ingest/`, `api/` |
| Hasil eval di `data/eval/` | 51 | 16 (hanya yang dikutip Bab 4) |
| Skrip di `scripts/eval/` | 57 | 19 berkas (hanya penghasil angka Bab 4 dan jaring pengaman) |
| Berkas `.md` di `docs/` | 21 | 16 berkas ter-track, termasuk `refactor/` dan ERD (gabungan: `infrastruktur-data.md`, `data-korpus.md`; landasan akademik masuk `evaluasi-rag-dan-batasan.md`) |
| File kode/skrip/demo terbesar | `recommendation/helpers.py`, 4.149 baris | `retrieval/hybrid.py`, 1.775 baris |
| Fungsi terpanjang | `recommendation_pipeline_events`, 665 baris | `admin_dashboard`, 301 baris |

## 2. Halaman frontend

| Halaman | Sebelum | Sesudah | Pecahannya |
|---|---|---|---|
| `Admin.jsx` | 1.740 | 102 | `pages/admin/` (8 hook, section per panel, 4 modal) |
| `ShopList.jsx` | 1.484 | 183 | `pages/home/` (`catalog.js`, 4 hook, 6 section, 3 modal) |
| `ShopDetail.jsx` | 849 | 160 | `pages/detail/` (`normalizeShop.js`, 4 hook, 5 section, 2 modal) |

Tampilan dan urutan panggilan API dikunci oleh snapshot karakterisasi (jsdom) yang direkam
**sebelum** halaman dipecah. Snapshot tetap identik setelahnya.

## 3. File di atas 500 baris

Kode aplikasi dan skrip, tidak termasuk tes dan folder alat AI.

- **Sebelum (21 file):** `recommendation/helpers.py` 4.149, `Admin.jsx` 1.740,
  `hybrid_retrieval.py` 1.639, `ShopList.jsx` 1.484, `api/admin_routes.py` 1.216,
  `need_evidence.py` 1.162, `ShopDetail.jsx` 849, `Navbar.jsx` 837, `review_utils.py` 836,
  `semantic_match.py` 823, `recommendation/evidence.py` 790, `llm_backend.py` 761,
  `ReviewCard.jsx` 745, `recommendation/pipeline.py` 683, `google_reviews_snapshot_import.py` 631,
  `Login.jsx` 571, `RecommendationModal.jsx` 549, `pros_cons_utils.py` 545,
  `review_embedding_store.py` 537, `ReviewList.jsx` 533, `google_places_sync.py` 529.
- **Sesudah (22 file):** `retrieval/hybrid.py` 1.775, `generation/need_evidence.py` 1.468,
  `api/admin_routes.py` 1.359, `recommendation/evidence.py` 1.146, `recommendation/pipeline.py` 991,
  `recommendation/quotes.py` 934, `features/reviews.py` 903, `retrieval/dense.py` 850,
  `Navbar.jsx` 837, `ReviewCard.jsx` 745, `generation/llm.py` 732, `recommendation/summary.py` 728,
  `ingest/snapshot_import.py` 636, `recommendation/response.py` 623, `Login.jsx` 571,
  `recommendation/summary_parse.py` 568, `features/pros_cons.py` 565, `RecommendationModal.jsx` 549,
  `retrieval/embedding_store.py` 548, `ingest/places_sync.py` 540, `ReviewList.jsx` 533,
  `scripts/ingest/fetch_star5_topup.py` 515.

Jumlah file di atas 500 baris tidak turun, karena dua hal:
1. **`ruff format` (commit `20e4ea1`) menambah baris** tanpa mengubah logika. Panggilan panjang
   dipecah per argumen. Itu sebabnya `hybrid.py`, `need_evidence.py`, dan `admin_routes.py`
   lebih panjang daripada versi lamanya.
2. **Yang dipecah adalah file raksasa dan fungsi panjangnya.** `helpers.py` (4.149) dan
   `evidence.py` dipecah per topik menjadi 9 modul baru di `recommendation/` (`config`, `text`,
   `profiles`, `quotes`, `response`, `summary`, `summary_parse`, `summary_prompt`, `llm_io`), dan
   `wiring.py` dihapus (commit `91c2f40`). Di `hybrid.py` dan
   `need_evidence.py`, fungsi inti dipecah per langkah metode, tetapi file-nya tetap satu, supaya
   satu tahap metode berada dalam satu file yang bisa ditunjuk saat sidang.

## 4. Fungsi di atas 80 baris

| | Sebelum | Sesudah |
|---|---|---|
| Kode aplikasi | 44 fungsi | 41 fungsi |
| Skrip (`scripts/`) | 12 fungsi | 24 fungsi (modul ingest manual dipindah ke `scripts/`) |

Fungsi metode yang dipecah di Fase 6:
- `recommendation_pipeline_events`: 665 → 225 baris (fase 4.0–4.6 menjadi fungsi bernama).
- `_hybrid_retrieve_rrf_core`: 280 → 141 baris (per langkah BM25 / dense / RRF / lajur).
- `check_sentence_citations`: 183 → di bawah 80 (satu fungsi per aturan cek sitasi).
- `collect_need_evidence`: dipecah per sumber bukti.

**Fungsi aplikasi > 80 baris yang dibiarkan** (alasannya: alur linier tanpa cabang metode,
kebanyakan admin, ingest, atau CRUD; memecahnya tidak membuat penjelasan metode lebih mudah,
tetapi menambah risiko):

| Baris | Fungsi | Jenis |
|---|---|---|
| 301 | `api/admin_routes.py` `admin_dashboard` | admin (kumpulkan statistik) |
| 263 | `ingest/snapshot_import.py` `import_google_reviews_snapshot` | ingest manual |
| 225 | `recommendation/pipeline.py` `recommendation_pipeline_events` | generator SSE fase 4.0–4.6 (sudah dipecah dari 665) |
| 175 | `core/telemetry.py` `fetch_pipeline_dashboard_stats` | admin |
| 170 | `query/intent.py` `extract_search_intent` | aturan leksikal kueri |
| 155 | `recommendation/stats.py` `build_evidence_keyword_detail` | statistik bukti per pill |
| 143 | `query/edge_cases.py` `merge_query_classification` | tabel keputusan kueri |
| 141 | `retrieval/hybrid.py` `_hybrid_retrieve_rrf_core` | inti RRF (sudah dipecah dari 280) |
| 137 | `ingest/snapshot_import.py` `append_google_places_reviews` | ingest manual |
| 136 | `ingest/places_reviews.py` `main` | ingest manual |
| 123 | `features/feedback.py` `upsert_recommendation_feedback` | CRUD |
| 118 | `retrieval/embedding_store.py` `ann_search_reviews` | SQL ANN per toko |
| 117 | `features/reviews.py` `upsert_user_review` | CRUD |
| 111 | `api/admin_routes.py` `admin_get_users` | admin |
| 107 | `recommendation/response.py` `_apply_llm_extracted_quotes` | kutipan |
| 107 | `ingest/searchapi_reviews.py` `fetch_shop_reviews_via_searchapi` | ingest manual |
| 107 | `api/admin_routes.py` `admin_get_reviews` | admin |
| 106 | `recommendation/response.py` `_build_summary_output_entry` | bentuk respons |
| 103 | `features/pros_cons.py` `refresh_pros_cons` | fitur pros/cons |
| 99 | `recommendation/summary.py` `_build_review_summary_deterministic` | ringkasan fallback tanpa LLM |
| 99 | `features/feedback.py` `get_feedback_evaluation_summary` | admin |
| 95 | `retrieval/metadata_prior.py` `evaluate_metadata_gate` | gerbang metadata |
| 95 | `retrieval/dense.py` `match_reviews` | dense per ulasan |
| 95 | `ingest/places_sync.py` `upsert_shop_google_metadata` | ingest manual |
| 94 | `recommendation/summary_prompt.py` `_shop_summary_data_block` | teks prompt |
| 91 | `ingest/places_reviews.py` `process_shop` | ingest manual |
| 89 | `recommendation/summary_prompt.py` `_single_shop_summary_prompt` | teks prompt |
| 89 | `features/reviews.py` `_review_row_to_api_dict` | bentuk respons |
| 89 | `api/admin_routes.py` `admin_get_review_reports` | admin |
| 88 | `retrieval/hybrid.py` `rank_reviews_for_query` | peringkat ulasan untuk kutipan |
| 86 | `retrieval/hybrid.py` `retrieve_top_k` | pintu masuk Fase 2 |
| 86 | `recommendation/evidence.py` `_build_retrieval_evidence` | bukti retrieval |
| 86 | `generation/llm.py` `_probe_llm_uncached` | cek status LLM |
| 86 | `api/admin_routes.py` `admin_update_user` | admin |
| 85 | `recommendation/summary_evidence_spans.py` `build_summary_evidence_spans` | span bukti |
| 85 | `generation/curation.py` `run_batched_curation` | kurasi LLM |
| 84 | `recommendation/summary.py` `_verify_summary_claims` | verifikasi klaim |
| 83 | `features/reviews.py` `get_reviews_for_shop` | CRUD |
| 82 | `ingest/snapshot_import.py` `_migrate_legacy_google_maps_reviews_table` | migrasi lama |
| 82 | `ingest/discover_shops.py` `run_discovery` | ingest manual |
| 81 | `query/orchestrator.py` `interpret_nonliteral_query` | orkestrasi kueri |

Daftar ini dihitung dengan AST (`end_lineno - lineno + 1`, termasuk docstring).

## 5. Tes

| | Sebelum | Sesudah |
|---|---|---|
| Backend: tes terkoleksi pytest | 325 + 1 file gagal dikoleksi (`test_pontianak_selection`: `ModuleNotFoundError`) | 267 (+19 subtes), semua lulus tanpa DB dan tanpa API key |
| Backend: file tes | 75 `.py` datar di `tests/` (termasuk 13 `*_checks.py` yang tidak pernah dijalankan) | 35 file di 6 folder per tahap metode (`preprocessing`, `query`, `retrieval`, `generation`, `evaluation`, `app`) |
| Jaring pengaman refactor | – | Golden retrieval + pipeline (`check_golden.py --full`), karakterisasi API, early-exit pipeline, cek sitasi |
| CI | `unittest discover` (tidak menjalankan tes gaya pytest; T6) | `pytest tests/` di Python 3.10 dan 3.11 |
| Frontend (vitest) | 0 file ter-track (diabaikan `.gitignore`) | 7 file, 20 tes, termasuk snapshot karakterisasi Admin, ShopList, ShopDetail |

Puncak jumlah tes backend adalah 348, setelah tes karakterisasi Fase 2 ditambahkan. Lalu 49 tes non-metode
dipangkas: vote, rating, statistik katalog, scraper/SearchApi, heuristik penemuan toko, sampling bintang,
seleksi Pontianak, sinkronisasi `.env.example`. Pemangkasan lanjutan (11 file) membuang kurasi pill,
parse respons, dan indeks pencarian toko, sehingga tersisa 267 tes di 35 file.

## 6. Temuan dan sisa pekerjaan

Ada 22 temuan di [temuan.md](temuan.md). T4 dan T5 ternyata bukan bug, dan T22 duplikat T16.
Semua temuan lain sudah ditutup, kecuali dua:
- **T3:** `data/review_vocab.txt` dibaca saat runtime. Aturan `.gitignore` sudah diperbaiki,
  tinggal file ini di-commit oleh pengguna.
- **T10:** mengimpor `app` memicu pemanasan cache di latar. Ini catatan risiko saja, tanpa
  perubahan kode.

Perbaikan setelah refactor dikerjakan dalam commit `fix(...)` terpisah:
- **T11–T13:** tiga skrip pendukung kembali bisa dijalankan.
- **T14:** mock tes hybrid sekarang mengenai fungsi BM25 yang benar.
- **T18:** tabel admin dimuat ulang dengan filter yang aktif.
- **T20:** modal vote yang mati dihapus beserta dua fetch-nya.
- **T21:** alias mati dihapus.

Golden snapshot tetap identik.
