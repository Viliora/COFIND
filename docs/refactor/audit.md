# Audit Refactor Cofind (Fase 1)

Tanggal: 2026-12-07. Branch: `refactor/clean-code`. Titik aman: tag `skripsi-bab4` (commit `296655f`).
Fase ini **baca saja**: tidak ada kode yang diubah.

Status yang dipakai di dokumen ini:
- **PERTAHANKAN**: tetap ada; boleh dirapikan atau dipindah.
- **HAPUS**: dibuang di Fase 3.
- **KONFIRMASI**: perlu keputusan pengguna (lihat §0).

---

## 0. Keputusan yang perlu Anda ambil sebelum Fase 2/3

**K1. `.gitignore` menyembunyikan banyak file penting dari git (temuan T1).**
`scripts/*` diabaikan kecuali `scripts/eval`, `scripts/git`, `scripts/githooks`. Selain itu juga diabaikan: `*.md` di root (README, PANDUAN_APP_PY, MATERI_SIDANG), `*.txt` (termasuk `data/review_vocab.txt` yang dibaca aplikasi), `*.sql` (semua migrasi), dan `supabase/`.

Akibatnya:
- 60+ skrip pemeliharaan, ingest, dan bab4 **tidak ada di tag `skripsi-bab4`**. Menghapusnya tidak bisa dibatalkan lewat git.
- Penguji yang membuka repo tidak melihat skrip pengambilan data maupun migrasi DB.

> Usulan:
> 1. Di Fase 3 langkah 0, ubah `.gitignore` supaya file yang **dipertahankan** ikut di-track:
>    - `scripts/ingest`, `scripts/ops`, `scripts/demo_bab4`;
>    - migrasi SQL;
>    - `README.md`, `PANDUAN_APP_PY.md`;
>    - `data/review_vocab.txt`.
> 2. `data/annotation/` tetap diabaikan (memuat teks ulasan dan kunci sampel).
> 3. **Sebelum menghapus file yang tidak di-track**, buat arsip zip di luar repo, mis. `C:\Users\User\cofind-arsip-2026-12-07.zip`.

**K2. Daftar evaluasi yang benar-benar masuk skripsi.**
`docs/BAB-4` saat ini hanya merujuk `relevance_metrics.py` dan `dense_aggregate_ablation.py`, dan tabel §4.9 masih kosong. Memori proyek menyebut empat evaluasi lain. Mana yang dilaporkan di naskah final?
- (a) need coverage (`need_coverage_eval.py`, `need_gold.json`)
- (b) RAGAS faithfulness 10 kueri (`ragas_eval.py`, `ragas_faithfulness_10q.json`)
- (c) validasi juri-manusia (`judge_human_agreement.py`, `human_validation/`)
- (d) ablation intent routing (`intent_routing_ablation.json`). **Skripnya sudah terhapus** di commit `02372e3`, jadi angka ini tidak bisa direproduksi kecuali skripnya dipulihkan dari git.
- (e) ablation dense vs hybrid 12 toko (`dense_vs_hybrid_ablation_12shops.json`)

Item yang **tidak** dipilih berstatus HAPUS.

**K3. `review_expansion_store.py` (ekspansi dokumen via LLM, tabel `review_expansions`).**
Modul ini tidak dipanggil aplikasi. Pemakainya hanya `scripts/build_review_expansions.py` dan `scripts/bab4/s4_3_2_indexing.py`. Apakah ekspansi dokumen ditulis di skripsi?
- Tidak → HAPUS (tabel DB tidak disentuh).
- Ya → KONFIRMASI.

**K4. Tes `*_checks.py` (13 file) tidak pernah dijalankan pytest (temuan T2).**
Bila dijalankan manual, 3 dari 45 tes gagal. Usulan: HAPUS. Bila ada kasus penting, salin ke `tests/test_*.py` lebih dulu.

**K5. File `.pyc` ikut di-commit (141 file).**
Lokasinya `tests/__pycache__`, `scripts/eval/__pycache__`, dan lainnya. Usulan: `git rm --cached` semua `.pyc`. Aturan `.gitignore` untuk itu sudah ada.

---

## 1. Ringkasan angka

| Ukuran | Sekarang |
|---|---|
| File ter-track git | 1.039 (264 di antaranya folder alat AI: `.cursor`, `.agents`, `.codex`, `.impeccable`, `.github/skills`, `.github/agents`) |
| Modul `.py` di root + `api/` + `recommendation/` | 90 |
| Modul terjangkau dari `app.py`/`tasks.py`/`celery_app.py` (analisis impor AST) | 77 |
| File > 500 baris (backend) | 13 |
| Fungsi > 80 baris (backend) | 43 |
| Impor lokal di dalam fungsi | 198 (terbanyak: `recommendation/helpers.py` 20, `semantic_match.py` 14) |
| Siklus impor tingkat modul | tidak ada |
| Tes pytest | 328 lulus, 70 file (+13 `*_checks.py` tidak terkoleksi) |
| Frontend: file tak diimpor | 8 |

---

## 2. Peta modul backend (kategori APP)

Hasil analisis impor AST dari `app.py`, `tasks.py`, `celery_app.py`. Skrip analisis: scratchpad `reach.py`, bisa dijalankan ulang.

| Kelompok (paket usulan Fase 5) | Modul |
|---|---|
| **app / config** | `app.py`, `config_env.py`, `logging_config.py`, `cache_paths.py`, `celery_app.py`, `tasks.py`, `redis_utils.py` |
| **db** | `db_backend.py`, `db_helpers.py`, `postgres_fts.py`, `shop_search_store.py`, `vector_cache.py` |
| **api** | `api/*` (9 file rute), `auth_guards.py`, `auth_utils.py` |
| **domain toko & pengguna** | `coffee_shop_serialize.py`, `catalog_cache.py`, `facilities_store.py`, `favorites_utils.py`, `want_to_visit_utils.py`, `vote_utils.py`, `rating_aggregate.py`, `review_utils.py`, `pros_cons_utils.py`, `recommendation_feedback_utils.py`, `id_token_match.py` |
| **preprocessing** | `slang_normalize.py`, `review_text_normalize.py`, `pill_key_aliases.py` |
| **pre-retrieval (input & intent)** | `free_text_guardrails.py`, `free_text_intent.py`, `free_text_query_handling.py`, `query_intent_classifier.py`, `query_orchestrator.py`, `query_expansion.py`, `pill_config.py`, `pill_lexicon.py`, `activity_lexicon.py` |
| **retrieval** | `bm25_utils.py`, `hybrid_retrieval.py`, `semantic_match.py`, `gemini_embedding.py`, `review_embedding_store.py`, `metadata_prior.py`, `profile_cache.py` |
| **evidence & generation** | `need_evidence.py`, `evidence_verifier.py`, `claim_verifier.py`, `response_curation.py`, `review_weakness.py`, `pill_aspect_sentiment.py`, `recommendation_coverage.py`, `llm_backend.py`, `llm_recommender.py`, `recommendation/*` (kecuali `activity_evidence.py`) |
| **telemetri** | `pipeline_telemetry.py` |
| **ingest (dipakai app)** | `google_places_sync.py`, `places_api_client.py`, `fetch_google_places_reviews.py`, `google_reviews_snapshot_import.py` |

Modul yang **tidak** terjangkau dari app:

| Modul | Pemakai (grep) | Status |
|---|---|---|
| `gmaps_scraper_bridge.py` | `scripts/fetch_gmaps_scraper_reviews.py`, tes | PERTAHANKAN (INGEST) |
| `searchapi_client.py`, `searchapi_reviews_bridge.py`, `serpapi_client.py`, `review_star_sampling.py` | `scripts/fetch_*`, tes | PERTAHANKAN (INGEST) |
| `sync_google_places_to_db.py`, `import_google_reviews_from_snapshot.py` | runbook §1–2 (CLI) | PERTAHANKAN (INGEST) |
| `discover_modern_coffee_shops.py` (+ `coffee_shop_discovery_heuristics.py` yang diimpornya) | CLI mandiri; menghasilkan `data/pontianak_modern_coffee_discovery.json` yang dibaca `scripts/import_modern_discovery_pool.py` | PERTAHANKAN (INGEST) |
| `review_trim_archive.py` | `scripts/trim_google_reviews_by_star.py`, `restore_google_reviews_archive.py` | PERTAHANKAN (INGEST) |
| `recommendation/activity_evidence.py` | hanya `tests/test_activity_evidence.py` | **HAPUS** beserta tesnya |
| `review_expansion_store.py` | `scripts/build_review_expansions.py`, `scripts/bab4/s4_3_2_indexing.py` | **KONFIRMASI K3** |
| `warm_semantic_cache.py` | runbook §5–6; memakai `sentence-transformers` (era E5-384, sudah diganti Gemini) | **HAPUS**, perbarui runbook §5–6 |

---

## 3. Fungsi mati di kode aplikasi

Metode: nama fungsi/kelas tingkat modul yang tidak muncul di file lain mana pun (app, tes, skrip). Fungsi ber-dekorator (rute Flask) dikecualikan.
**Wajib verifikasi ulang dengan `grep -rn "<nama>"`** sebelum dihapus, karena pemanggilan lewat string (`getattr`) tidak terdeteksi.

**Tanpa pemakai sama sekali → HAPUS (Fase 3):**
- `activity_lexicon.py`: `activity_terms_by_pill`
- `bm25_utils.py`: `review_row_tokens_for_match`
- `config_env.py`: `env_int`, `env_float`
- `free_text_query_handling.py`: `off_domain_response_message`, `sort_profiles_for_negative_query`
- `hybrid_retrieval.py`: `minmax_normalize`
- `llm_backend.py`: `llm_text_generation`
- `llm_recommender.py`: `_loads_json`
- `pill_aspect_sentiment.py`: `review_supports_pill`
- `places_api_client.py`: `iter_legacy_text_search`, `geometry_lat_lng`
- `query_expansion.py`: `expansion_group_limits`
- `recommendation/evidence.py`: `_weakness_quote_lines_for_prompt`, `_evidence_has_relevant_quotes`, `collect_supporting_quotes`
- `recommendation/helpers.py`:
  - `_unsuitability_phrases`, `_strip_match_token`, `_community_score_from_signals`;
  - `_generate_recommendation_opening_line` (58 baris), `_build_opening_line_deterministic`;
  - `_preference_line_for_sentiment`, `_recommendation_summary_pill_key`, `_recommendation_summary_keyword_digest`, `_preference_definition_digest`.
- `recommendation_feedback_utils.py`: `get_not_helpful_place_ids`

**Hanya dipakai tes (kode produksi tidak memanggil):**
- `rating_aggregate.wilson_lower_bound`
- `helpers._vote_reaction_unit_score`
- `helpers._combined_shop_rating_signal`
- `metadata_prior.facility_pill_negative_in_review`
- `recommendation_coverage.pills_covered_by_opening_hours`
- `query_expansion.pill_expansion_phrases_ram`

Usulan: HAPUS bersama tesnya, kecuali yang dikutip di skripsi. `clear_*_cache` dan `assert_pipeline_symbols` adalah utilitas tes yang wajar, jadi PERTAHANKAN.

**Hanya dipakai skrip:** semuanya fungsi ingest atau `_quality_score_for_profile`, yang disebut di Bab 4 §4.2.3 sebagai opsi ablation. PERTAHANKAN.

---

## 4. File dan fungsi besar (target Fase 6)

**File > 500 baris:**

| Baris | File | Usulan pecahan |
|---|---|---|
| 4.150 | `recommendation/helpers.py` | `profiles.py` (bangun profil, Fase 1), `evidence_build.py` (`_build_review_based_evidence`, `_build_retrieval_evidence`), `summary_prompt.py` (`_single_shop_summary_prompt`, `_shop_summary_data_block`), `summary_llm.py` (`_llm_summary_for_one_shop`, `_llm_summaries_for_shops`, `_generate_llm_review_summary`, `_apply_llm_extracted_quotes`), `summary_deterministic.py`, `scoring.py` (rating/vote) |
| 1.640 | `hybrid_retrieval.py` | `sparse_lane.py`, `dense_lane.py`, `rrf.py` (`_hybrid_retrieve_rrf_core` 280 baris dipecah per lajur), `activity_gate.py`, `attribute_lane.py` |
| 1.217 | `api/admin_routes.py` | `admin_dashboard.py` (`admin_dashboard` 284 baris), `admin_users.py`, `admin_shops.py`, `admin_reviews.py`, `admin_system.py` |
| 1.163 | `need_evidence.py` | `need_parse.py`, `need_collect.py` (`collect_need_evidence`), `need_verdict.py`, `citation_check.py` (`check_sentence_citations` 183 baris) |
| 837 | `review_utils.py` | `review_write.py` (CRUD), `review_read.py` |
| 824 | `semantic_match.py` | `clause_split.py`, `clause_embedding.py`, `match.py` |
| 791 | `recommendation/evidence.py` | dipecah setelah helpers (dua fungsi > 130 baris) |
| 762 | `llm_backend.py` | `llm_probe.py`, `llm_client.py` |
| 684 | `recommendation/pipeline.py` | `recommendation_pipeline_events` **665 baris dalam satu fungsi**: pecah per fase (input → Fase 1 → Fase 2 → evidence → curation → generation → output), tiap fase satu fungsi bernama |
| 632, 546, 538, 530 | `google_reviews_snapshot_import.py`, `pros_cons_utils.py`, `review_embedding_store.py`, `google_places_sync.py` | rapikan fungsi panjang di dalamnya; tidak wajib dipecah |

**Fungsi terpanjang** (selengkapnya 43 fungsi > 80 baris; jalankan ulang skrip audit untuk daftar penuh):

| Baris | Fungsi |
|---|---|
| 665 | `recommendation/pipeline.py:19 recommendation_pipeline_events` |
| 284 | `api/admin_routes.py:56 admin_dashboard` |
| 280 | `hybrid_retrieval.py:1090 _hybrid_retrieve_rrf_core` |
| 261 | `google_reviews_snapshot_import.py:234 import_google_reviews_snapshot` |
| 183 | `need_evidence.py:980 check_sentence_citations` |
| 172 | `pipeline_telemetry.py:283 fetch_pipeline_dashboard_stats` |
| 166 | `free_text_intent.py:131 extract_search_intent` |
| 157 | `recommendation/helpers.py:1256 _build_review_based_evidence` |
| 153 | `recommendation/stats.py:25 build_evidence_keyword_detail` |
| 143 | `free_text_query_handling.py:161 merge_query_classification` |

---

## 5. Duplikasi

| Duplikasi | Lokasi | Usulan |
|---|---|---|
| Daftar kata negasi | `metadata_prior._NEGATION_PREFIXES` menyalin `slang_normalize.NEGATOR_FORMS` (+ `bukan`, `jangan`, `belum`, `tanpa`) | `NEGATOR_FORMS \| {...}`, sama seperti `hybrid_retrieval` dan `need_evidence` (Fase 6) |
| `_normalize_text` lokal | `pros_cons_utils.py:40` | Cek apakah setara `normalize_for_embedding`/`casefold_text`. Ganti hanya bila keluaran identik; bila tidak, catat sebagai temuan |
| Impor lokal di fungsi (198) | terbanyak di `helpers.py`, `semantic_match.py`, `app.py` | Tidak ada siklus impor tingkat modul, jadi sebagian besar bisa dinaikkan ke atas file. Kerjakan per file di Fase 6, **diuji satu per satu** karena urutan `load_dotenv()` bisa berubah |

---

## 6. Inventaris skrip (`scripts/`)

✱ = tidak di-track git (lihat K1).

### PERTAHANKAN → `scripts/ingest/`
`fetch_gmaps_scraper_reviews.py`✱, `run_gmaps_scrape_full.ps1`✱, `fetch_searchapi_gmaps_reviews.py`✱, `fetch_all_searchapi_shops.py`✱, `fetch_serpapi_shop_stars.py`✱, `run_star5_serpapi_remaining.py`✱, `fetch_star5_topup.py`✱, `fetch_stars_topup.py`✱, `refetch_reviews_missing_stars.py`✱, `trim_google_reviews_by_star.py`✱, `trim_star5_cap.py`✱, `restore_google_reviews_archive.py`✱, `import_modern_discovery_pool.py`✱, `places/*` (11 file)✱.
Pendukung: `tools/google_maps_scraper-*.exe` (diabaikan git, cukup).

### PERTAHANKAN → `scripts/ops/`
`backfill_review_embeddings.py`✱, `backfill_review_text_normalized.py`✱, `backfill_shop_review_tsv.py`✱, `refresh_search_tsv.py`✱, `refresh_all_pros_cons.py`✱, `build_review_vocab.py`✱, `build_pill_query_expansion.py`✱ (membangun `data/lexicon/query_expansion.json`), `run_pgvector_migration.py`✱, `migrations/*.sql` (6 file)✱, `supabase/migrations/*.sql`✱.

### PERTAHANKAN → `scripts/demo_bab4/`
`bab4/*` (10 file)✱. Catatan: `s4_4_2_embedding.py` masih menulis "E5" dan "max-pool"; teksnya diperbarui di Fase 8.

### HAPUS
| File | Alasan |
|---|---|
| `inspect_build_profile_tuple.py`, `inspect_intent.py`, `inspect_pill_prefs.py`, `inspect_pipeline.py`, `inspect_retrieval.py`, `inspect_review_indexing.py` (✱) | Alat debug. Fungsinya diwakili `scripts/bab4`. `inspect_build_profile_tuple.py` dirujuk Bab 4 baris 168, jadi rujukannya diganti ke `scripts/demo_bab4` |
| `aspect_mining_google_reviews.py` + 7 file `aspect_mining_*.json`, `compare_semantic_group_models.py`, `semantic_group_model_comparison.md` (✱) | Eksplorasi ABSA, fitur sudah dipensiunkan |
| `smoke_ann_search.py`, `verify_embedding_parity.py`, `preprocess_demo_one_shop.py`, `render_build_profile_tables_md.py`, `run_shop_name_migration.py`, `backfill_shop_name.sql`, `db/drop_review_photos.sql`, `Untitled` (✱) | Uji sekali pakai / migrasi yang sudah selesai / file kosong |
| `export_db_coffeeshops_table.py`, `export_review_star_tables.py`, `export_user_shop_review_table.py` (✱) + `data/exports/*` | Ekspor tabel sekali pakai. **KONFIRMASI** bila tabelnya dipakai di naskah |
| `build_review_expansions.py` (✱) | Ikut K3 |
| `annotation/*`, `relevance/*` (✱) | Alat pembuat sampel label. Labelnya sudah jadi data (`data/annotation/`, `relevance_judgments_manual.json`) |
| `git/*`, `githooks/*` | Alat penghapus co-author Cursor, bukan bagian aplikasi |

### `scripts/eval/` (43 file ter-track)
**PERTAHANKAN → `evaluation/`** (inti):
- `relevance_metrics.py` (Bab 4 §4.9);
- `dense_aggregate_ablation.py` (Tabel 4.19a) dan `bm25_aggregate_ablation.py` (bergantung pada `activity_gate_ablation.py`);
- `dense_vs_hybrid_ablation.py` (K2e);
- `activity_gate_ablation.py` (loader bersama);
- `active_shops.py`, `eval_queries_io.py`;
- `golden_retrieval_snapshot.py`, `compare_golden_snapshots.py` (jaring pengaman refactor).

**KONFIRMASI K2:**
- `need_coverage_eval.py` + `build_need_gold_sheet.py`;
- `ragas_eval.py`, `ragas_dataset.py`, `ragas_gemini.py`, `export_ragas_dataset.py` (juga dipakai `claim_verifier.py` dan tes);
- `judge_human_agreement.py` + `build_human_validation_sheet.py`.

**HAPUS:**
- `activity_lexicon_precision_audit.py`, `build_eval_relevance_judgments.py` (label otomatis; memori: jangan memutuskan dari label otomatis);
- `build_manual_label_pool.py`, `record_manual_labels.py`, `scaffold_relevance_judgments.py` (pembuat label, labelnya sudah jadi);
- `compare_variants.py`, `variant_eval.py`, `threshold_tuning.py`, `e2e_dense_hybrid_ablation.py`, `single_query_dense_hybrid_ablation.py`;
- `mine_pill_keyword_candidates.py`, `pill_corpus_semantic_survey.py`, `pill_corpus_survey.py`, `pill_keyword_drift_report.py`, `pill_keyword_redundancy_audit.py`;
- `progress.py`, `run_all_tests.py`, `run_golden_baseline.py`;
- `ragas_report*.json` (5), `sample_ragas_dataset.json`, `ragas_smoke_dataset.json` (cek `tests/test_ragas_eval.py`), `__pycache__/`.

Catatan: rujukan `pill_config.py` ke `mine_pill_keyword_candidates`/`pill_keyword_drift_report` hanya ada di komentar, jadi aman.

---

## 7. Inventaris data (`data/`)

**PERTAHANKAN (dibaca aplikasi):**
`indonesia_slang_map.json`, `pontianak_melayu_map.json`, `query_interpretation_rules.json`, `review_vocab.txt`✱ (perlu di-track, lihat T3), `lexicon/activity_lexicon.json`, `lexicon/query_expansion.json`.

**PERTAHANKAN (ingest):**
`google_reviews_snapshot.json`, `searchapi_reviews_snapshot.json`, `pontianak_coffee_discovery_raw.json`, `pontianak_coffee_new_staging.json`, `pontianak_modern_coffee_discovery.json`, `gmaps_scraper_input.txt`, `gmaps_scraper_results.jsonl`✱, `archives/*` (dipakai `restore_google_reviews_archive.py`).

**PERTAHANKAN (evaluasi):**
`eval/eval_queries.json`, `eval/relevance_judgments_manual.json`, `eval/dense_aggregate_ablation.json`, `eval/bm25_aggregate_ablation.json`, `eval/dense_vs_hybrid_ablation_12shops.json`, `annotation/`✱, ditambah hasil item K2 yang dipilih:
- K2a: `need_gold.json`, `need_coverage_report.*`, `need_llm_cache.json`
- K2b: `ragas_faithfulness_10q.json`, `ragas_cases_faithfulness_10q.jsonl`
- K2c: `human_validation/`
- K2d: `intent_routing_ablation.json`, `intent_classifier_queries.json`

**KONFIRMASI:**
`eval/relevance_judgments.json`. Ini label otomatis 20 toko, tetapi dirujuk Bab 4 §4.9 dan menjadi default banyak skrip. Usulan: ganti rujukan Bab 4 ke `relevance_judgments_manual.json`, lalu hapus.

**HAPUS:**
- semua `*.log` (`export_p*.log`, `*_test_results.log`, `fetch_stars_topup_run.log`, `gmaps_scrape_run.log`);
- `eval/golden_*.json` (4), `eval/pre_/post_refactor_golden_retrieval_snapshot.json`, `eval/retrieval_snapshot_after_activity_rrf.json`;
- `eval/post_ce_*.json` (3);
- `eval/pill_*.json` (7), `eval/activity_lexicon_precision_audit.json`, `eval/activity_gate_ablation.json`;
- `eval/manual_label_queue.json`, `eval/manual_label_pool_sources.json`, `eval/manual_eval_report.json`;
- `eval/relevance_judgments_rubric_v1_auto_33q.json`, `eval/relevance_metrics_results.json`;
- `eval/dense_vs_hybrid_ablation.json` (versi 20 toko), `eval/e2e_dense_hybrid_ablation.json`, `eval/single_query_ablation_latest.json`, `eval/intent_routing_ablation_before.json`;
- `eval/ragas_cases*.jsonl` selain yang dipakai K2b, `eval/ragas_12query_set.json`;
- `eval/ruff_*.txt`, `eval/baseline.json`, `eval/eval_queries.example.json` (cek `golden_retrieval_snapshot.py`);
- `searchapi_rice_n_shine.json`, `gmaps_scraper_results.jsonl.resume.json`, `activity_place_ids_summary.md`.

---

## 8. Tes

**Terkoleksi pytest: 70 file, 328 tes.** Kelompok TEST-INTI dipertahankan dan dikelompokkan per tahap di Fase 8:

| Tahap | Tes |
|---|---|
| preprocessing | `test_text_normalization`, `test_review_text_normalize`, `test_pontianak_melayu_normalize`, `test_split_clauses` |
| pre-retrieval | `test_query_orchestrator`, `test_free_text_guardrails`, `test_free_text_input`, `test_query_policy_llm` |
| retrieval | `test_bm25_review_level`, `test_free_text_sparse_tokens`, `test_dense_aggregate`, `test_dense_floor_and_chunks`, `test_hybrid_retrieval_safety`, `test_retrieval_lane_rank`, `test_retrieval_strategy_modes`, `test_retrieval_fixes`, `test_query_document_expansion`, `test_postgres_fts_query` |
| evidence & generation | `test_need_evidence`, `test_claim_verifier`, `test_evidence_verifier`, `test_response_curation`, `test_summary_evidence_spans`, `test_step5_response_parse`, `test_quote_snippet`, `test_other_options_from_phase2`, `test_llm_recommender` |
| wiring & cache | `test_recommendation_wiring`, `test_profile_and_probe_cache` |
| evaluasi | `test_eval_active_shops`, `test_eval_queries_schema`, `test_need_gold` (bila K2a) |

**HAPUS di Fase 8** (sesudah refactor, supaya tetap menjadi jaring pengaman selama refactor):
- **kurasi pill:** `test_pill_*` (6), `test_dessert_pill_keywords`, `test_pref_pill_limits`, `test_pill_corpus_survey`, `test_activity_lexicon`;
- **ingest:** `test_gmaps_scraper_bridge`, `test_searchapi_*` (2), `test_review_star_sampling`, `test_coffee_shop_discovery_heuristics`, `test_pontianak_selection`;
- **fitur pendukung:** `test_vote_reaction_scoring`, `test_rating_aggregate`, `test_rating_review_unified`, `test_catalog_stats`, `test_get_latest_reviews`, `test_shop_search_*` (2);
- **lainnya:** `test_env_example_sync`, `test_ragas_eval`, `test_export_ragas_pipeline_inputs` (kecuali K2b), `test_activity_evidence` (dihapus lebih awal, di Fase 3, bersama modulnya).

**HAPUS di Fase 3:** `tests/*_checks.py` (13, K4), `tests/smoke/` (skrip smoke manual; `smoke_*.py` sudah diabaikan git), `tests/__pycache__` yang ter-track (K5).

**Celah tes (ditambah di Fase 2):**
- `query_intent_classifier.py` adalah komponen skripsi, tetapi tesnya (`test_query_intent_classifier.py`) ikut terhapus di commit `296655f`. Pulihkan dari git (`git show 02372e3:tests/test_query_intent_classifier.py`) atau tulis tes karakterisasi baru.
- Belum ada tes karakterisasi untuk `recommendation/pipeline.py` (fungsi 665 baris) dan endpoint `api/recommendation_routes.py`.

---

## 9. Frontend

**File tidak diimpor di mana pun** (diverifikasi dengan grep nama) → HAPUS (Fase 4):
- `components/FacilityAttributePicker.jsx` (213 baris)
- `components/LatestReviewsAside.jsx` (142)
- `components/MapDirectionsLink.jsx` (34)
- `components/RecommendationReviewSourcePills.jsx` (264)
- `components/ShopReviewStarSummary.jsx` (84)
- `components/ui/index.js` (7)
- `services/recommendationFeedbackService.js` (58)
- `utils/supabase.js` (31)

**File besar (Fase 7):** `pages/Admin.jsx` 1.740, `pages/ShopList.jsx` 1.484, `pages/ShopDetail.jsx` 849, `components/Navbar.jsx` 837, `components/ReviewCard.jsx` 745.

**Lain-lain:** `frontend-cofind/.git_disabled/`, `.impeccable-audit-*.txt` → HAPUS (sudah diabaikan git, cukup dihapus dari disk). Tes vitest `*.test.js` diabaikan git (aturan `**/*.test.js`); keputusannya ikut K1.

---

## 10. Dokumen dan file root

| File | Status |
|---|---|
| `docs/BAB-4-hasil-dan-implementasi.md`, `recommendation-pipeline.md`, `arsitektur-rekomendasi.md`, `runbook-operasional.md`, `kalibrasi-parameter.md`, `landasan-akademik-metrik-evaluasi.md`, `evaluasi-rag-dan-batasan.md`, `data-pontianak-corpus.md`, `pengujian-blackbox.md`, `sparse-fts.md`, `pgvector-embeddings.md` (perbarui: masih 384-dim), `diagrams/cofind-erd-chen.html` | PERTAHANKAN |
| `docs/COFIND-UI-REDESIGN-AUDIT.md`, `COFIND-UI-REDESIGN-PLAN.md`, `PLAN-recall-safe-evidence-pipeline.md`, `checklist-diff-dokumentasi.md`, `supabase-framework-mcp.md` (MCP Cursor) | HAPUS (rencana lama / alat) |
| `docs/cache-and-persistence.md`, `review-star-distribution.md`, `rls-dan-auth-langkah-perbaikan.md`, `pedoman-pelabelan-aspek.md`, `examples/*` | KONFIRMASI. Usulan: gabungkan ke runbook atau hapus; pedoman pelabelan aspek terkait ABSA yang sudah pensiun |
| `README.md`, `PANDUAN_APP_PY.md`, `MATERI_SIDANG_COFIND.md`, `class_diagram_database.md`, `DOKUMENTASI_ACTIVITY_DIAGRAM_PLANTUML.md` | PERTAHANKAN, pindah ke `docs/` (Fase 8). **Keputusan Fase 8:** README dan PANDUAN tetap di root (ter-track); `MATERI_SIDANG_COFIND.md` dan `DOKUMENTASI_ACTIVITY_DIAGRAM_PLANTUML.md` tetap di root di luar git, nama modulnya diperbarui ke paket baru; `class_diagram_database.md` dihapus (bukan bagian langsung aplikasi) |
| `class_diagaram.md` (salah eja) | Ganti nama → `docs/class-diagram.md`. **Keputusan Fase 8:** dihapus |
| `DESIGN.md`, `PRODUCT.md` | KONFIRMASI (dokumen desain UI dari alat impeccable). **Keputusan Fase 8:** pindah ke `docs/` dan di-track |
| `witch main` (file salah ketik perintah), `warm_absa.err`, `warm_absa.log`, `cofind.db` (SQLite lama; aplikasi memakai Postgres) | HAPUS |
| `evals/README.md` | HAPUS (folder diganti `evaluation/`) |
| `requirements-llm-local.txt` | KONFIRMASI (LLM lokal masih dipakai?) |
| `.cursor/`, `.agents/`, `.codex/`, `.impeccable/`, `.github/skills/`, `.github/agents/`, `.github/hooks/`, `skills-lock.json` | Keluarkan dari git (keputusan Anda), tetap di disk |
| `.github/workflows/ci.yml` | PERTAHANKAN. Ganti `unittest discover` → `pytest` di Fase 8 |

---

## 11. Urutan eksekusi yang disarankan (risiko terendah dulu)

1. **Fase 2:** baseline golden + tes karakterisasi (pipeline, intent classifier, endpoint rekomendasi).
2. **Fase 3:**
   - langkah 0: arsip zip + perbaikan `.gitignore` (K1);
   - keluarkan folder alat dan `.pyc`;
   - hapus sampah root dan log;
   - hapus skrip debug;
   - hapus eval non-Bab 4;
   - hapus modul mati;
   - kelompokkan skrip.
3. **Fase 4:** ruff format/fix, hapus fungsi mati (§3) satu modul per commit, hapus 8 file frontend.
4. **Fase 5:** paket backend per kelompok §2.
5. **Fase 6:** `recommendation/pipeline.py` (fungsi 665 baris) → `helpers.py` → `hybrid_retrieval.py` → `need_evidence.py` → `admin_routes.py`.
6. **Fase 7–8:** frontend, pangkas tes, perbarui dokumen.
