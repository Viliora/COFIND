# Kalibrasi Parameter Ranking — Cofind

**Legenda:** nilai **default kode** vs **nilai skripsi (dev)** setelah tuning pada [`data/eval/relevance_judgments.json`](../data/eval/relevance_judgments.json). Deployment production tidak diverifikasi dari repo.

**Tidak dipakai di jalur ranking:** `COFIND_HYBRID_*`, `COFIND_METADATA_*`, `COFIND_LLM_RERANK*`, LLM rerank, fusi metadata di hybrid.

---

## A. Parameter inti ranking (Fase 2 RRF)

| Nama Parameter | Lokasi | Default kode | Env Var | Efek | Rentang / literatur | Validasi |
|----------------|--------|--------------|---------|------|---------------------|----------|
| RRF constant `k` | `retrieval/hybrid.py` | 60 | `COFIND_RRF_K` | Kontribusi rank tail | 40–80 (Cormack et al. 2009) | `scripts/eval/relevance_metrics.py` |
| RRF pool size | `retrieval/hybrid.py` | 50 | `COFIND_RRF_POOL_SIZE` | Lebar union kandidat | 30–100 | Snapshot golden |
| Bobot kualitas toko | `retrieval/hybrid.py` | **0 (RRF murni)** | `COFIND_RETRIEVAL_QUALITY_WEIGHT` | Bila > 0: blend RRF ternormalisasi dengan skor kualitas toko | 0–0.15 | Ablation manual |
| Top-K retrieval | `retrieval/hybrid.py` | 7 | `COFIND_RETRIEVAL_TOP_K` | Pool ke Fase 3 | 5–10 | Latency vs recall |
| Dense max reviews | `retrieval/hybrid.py` | 20 | `COFIND_DENSE_MAX_REVIEWS` | Ulasan di-encode pada jalur cadangan non-pgvector | 15–40 | Telemetry dense |
| ANN top-K | `retrieval/hybrid.py` | 300 | `COFIND_ANN_TOP_K` | Recall dense | 200–500 | `dense.ann_reviews` |
| Agregasi skor dense | `retrieval/hybrid.py` | topk_mean (k-max average pooling, Li dkk. 2023; rata-rata min(n, k) ulasan teratas) | `COFIND_DENSE_AGGREGATE` | Satu ulasan kebetulan tidak cukup mengangkat toko; bobot seragam tanpa parameter tambahan | topk_mean / max / topk_decay (ablasi) | `scripts/eval/dense_aggregate_ablation.py` |
| k ulasan dense per toko | `retrieval/hybrid.py` | 5 | `COFIND_DENSE_TOP_K` | nDCG@7 tertinggi pada ablation | 1–10 | `dense.dense_top_k`, `data/eval/dense_aggregate_ablation.json` |
| Vektor per kalimat | `retrieval/embedding_store.py` | true | `COFIND_DENSE_CHUNKS` | Skor ulasan = jarak kalimat terdekat (tabel `*_sentences`) | ulasan / kalimat / klausa | **kalimat**, `data/eval/embedding_granularity_experiment.json` |
| Ambang makna klausa | `retrieval/dense.py` | **0,82** | `COFIND_SEMANTIC_THRESHOLD` | Gerbang makna dan Evidence Verifier: klausa di bawah ambang tidak dianggap bukti | — | Nilai empiris untuk embedding Gemini; **belum dikalibrasi formal** dengan data berlabel |
| Ambang dense | `retrieval/hybrid.py` | 0 (mati) | `COFIND_DENSE_MIN_SIM` | Toko di bawah ambang keluar dari lajur dense saja | 0 / 0,65–0,75 | **0**, label manual §G |

**Sumber nilai skripsi (dev):** label manual 169 pasangan ([`data/eval/relevance_judgments_manual.json`](../data/eval/relevance_judgments_manual.json)), hasil analisis varian di [`data/eval/manual_eval_report.json`](../data/eval/manual_eval_report.json) (skrip pembuatnya, `compare_variants.py`, sudah dihapus; ada di tag `skripsi-bab4`). Lihat §G.

---

## B. Fase 3 — Response Curation

| Nama Parameter | Lokasi | Default | Env | Efek | Rentang | Validasi |
|----------------|--------|---------|-----|------|---------|----------|
| Pool kandidat RRF | `generation/curation.py` | 5 | `COFIND_CURATION_POOL` | Kandidat teratas yang boleh dipertimbangkan (diisi bertahap sampai 3 lolos) | 3–10 | `llm_pipeline.curation.dropped` |
| Kutipan minimal (kata) | `recommendation/text.py` | 4 | `COFIND_MIN_QUOTE_WORDS` | Kutipan lebih pendek diperluas ke kalimat asal atau dibuang | 3–5 | Uji `test_retrieval_fixes.py` |
| Grounding | `generation/grounding.py` | true | `COFIND_LLM_GROUNDING_CHECK` | Kutipan harus di review | — | Ungrounded count |

---

## C. Semantic / embedding (dense)

| Nama Parameter | Lokasi | Default kode | Env | Efek | Validasi |
|----------------|--------|--------------|-----|------|----------|
| Provider / model embedding | `retrieval/dense.py` | gemini / `gemini-embedding-001` | `COFIND_EMBEDDING_PROVIDER`, `COFIND_EMBEDDING_MODEL` | Ruang vektor untuk semua ambang di bawah | Dimensi harus sama dengan kolom vektor |
| Dimensi vektor | `retrieval/dense.py`, `retrieval/embedding_store.py` | 768 | `COFIND_PGVECTOR_DIM` | Ukuran kolom pgvector | `ensure_review_embedding_vector_dim` |
| Penyimpanan vektor | `retrieval/embedding_store.py` | `cache` (kode dan `.env.example`); produksi `pgvector` | `COFIND_EMBEDDING_STORE` | `pgvector` mengaktifkan jalur ANN per kalimat; `cache` memakai jalur cadangan per ulasan | Lihat [arsitektur-rag.md](arsitektur-rag.md) temuan C2 |
| ANN pgvector | `retrieval/hybrid.py` | mengikuti store | `COFIND_DENSE_USE_ANN` | *k* kalimat terdekat per toko, jarak eksak | Telemetri `dense.pool`, `dense.fallback` |
| Gerbang makna | `retrieval/dense.py` | true | `COFIND_SEMANTIC_GATE` | Kecocokan semantik untuk bukti kutipan | Telemetri `semantic_telemetry` |
| Klausa maks. per toko / budget encode per request / batch | `retrieval/dense.py` | 80 / 1500 / 32 | `COFIND_SEMANTIC_MAX_CLAUSES`, `COFIND_SEMANTIC_ENCODE_BUDGET`, `COFIND_SEMANTIC_BATCH_SIZE` | Batas biaya dan latensi | Keputusan rekayasa |
| Ambang cakupan semantik | `recommendation/stats.py` | 0,65 | `COFIND_COVERAGE_SEMANTIC_MIN` | Kecocokan semantik di bawah nilai ini tidak menandai pill sebagai tercakup | **Belum dikalibrasi** |
| Batas skor semantik | `retrieval/dense.py` | 0,6 | `COFIND_SEMANTIC_SCORE_CAP` | **Tidak dipakai** di perhitungan mana pun; hanya dilaporkan di konfigurasi | Kandidat dihapus |

Ambang makna klausa (`COFIND_SEMANTIC_THRESHOLD`, 0,82) ada di §A.

---

## D. Evidence Verifier, bukti per kebutuhan, dan cek sitasi (Fase 2b–3)

| Nama Parameter | Lokasi | Default kode | Env | Efek | Validasi |
|----------------|--------|--------------|-----|------|----------|
| Evidence Verifier | `generation/evidence_verifier.py` | true | `COFIND_EVIDENCE_VERIFIER` | Kutipan dipilah menjadi supporting / caveat / irrelevant | `tests/generation/test_evidence_verifier.py` |
| Pool diverifikasi | `generation/evidence_verifier.py` | 6 | `COFIND_EVIDENCE_POOL` | Kandidat teratas yang diverifikasi | Lebih besar dari pool curation (5) dan TOP_K produksi (5); lihat [arsitektur-rag.md](arsitektur-rag.md) temuan A6 |
| Ambang relevansi verifier | `generation/evidence_verifier.py` | = `COFIND_SEMANTIC_THRESHOLD` (0,82) | `COFIND_EVIDENCE_MIN_SIMILARITY` | Kutipan di bawah ambang menjadi `irrelevant` | **Belum dikalibrasi** |
| Klausa kandidat per kebutuhan | `generation/need_evidence.py` | 8 (2–20) | `COFIND_NEED_TOPK` | Klausa yang dinilai per kebutuhan | Keputusan rekayasa |
| Ambang klausa kebutuhan | `generation/need_evidence.py` | 0,85 | `COFIND_NEED_CLAUSE_MIN_SIM` | Klausa di bawah ambang bukan bukti kebutuhan | Gold set kebutuhan berstatus `draft_claude`, belum diverifikasi manusia |
| Ambang bukti kuat | `generation/need_evidence.py` | 0,92 | `COFIND_NEED_STRONG_SIM` | Di atas nilai ini data mengoreksi verdict LLM "tidak dibahas" | Sama dengan baris di atas |
| Jumlah kebutuhan maks. | `generation/need_evidence.py` | 6 (1–10) | `COFIND_NEED_MAX` | Batas kebutuhan per kueri | Keputusan rekayasa |
| Ambang sitasi | `generation/need_evidence.py` | 0,72 | `COFIND_CITATION_MIN_SIM` | Kalimat ringkasan yang tidak mirip klausa rujukannya dibuang | **Belum dikalibrasi** |
| Kandidat minimum lajur tunggal | `retrieval/modes.py` | 3 | `COFIND_INTENT_MIN_CANDIDATES` | Mode ablasi `sparse`/`dense` dilengkapi lajur lain bila kandidat kurang | Telemetri `strategy_fallback` |

Semua ambang di §C dan §D, ditambah 0,82 di §A, berada di ruang embedding yang sama tetapi dipilih
terpisah. Rencana kalibrasi dengan label yang sudah ada ada di [arsitektur-rag.md](arsitektur-rag.md) §5.

---

## E. Free text & operasional

| Parameter | Default | Env | Catatan |
|-----------|---------|-----|---------|
| Free text intent | true | `COFIND_FREE_TEXT_INTENT` | Keywords untuk RRF |
| Legacy coverage env | — | `COFIND_COVERAGE_*` | Tidak dibaca jalur RAG, **kecuali** `COFIND_COVERAGE_SEMANTIC_MIN` (lihat §C), yang dipakai `recommendation/stats.py` saat menyusun bukti |

Summary LLM, cache vektor, logging: lihat `.env.example` § operasional.

---

## F. Metrik evaluasi

```bash
python scripts/eval/relevance_metrics.py --judgments data/eval/relevance_judgments.json --run-retrieval
python scripts/eval/dense_vs_hybrid_ablation.py --k 7 30
python scripts/eval/dense_aggregate_ablation.py
```

Skrip ablation memakai `--k 7 30` agar metrik @7 tidak terpotong bila `.env` produksi memakai `COFIND_RETRIEVAL_TOP_K` lebih kecil.

---

## G. Label relevansi manual (Desember 2026)

**Protokol.** Satu penilai (`manual_1`). Pasangan (query, toko) dikumpulkan dengan *pooling* ala TREC: gabungan top-7 dari 7 varian (baseline, vektor per klausa, RRF k 5/10/20/40/100) untuk 19 query golden → **169 pasangan**. Penilai buta terhadap varian; urutan diacak (seed 20261203). Bukti yang ditampilkan: nama toko, jumlah ulasan, 3 kutipan teratas; untuk 39 pasangan terakhir (dan #64, #81, #127–130) ditambah ulasan hasil pencarian kata kunci, karena kutipan otomatis kadang melewatkan bukti (mis. "prayer room" untuk musholla). Rubrik 0–3: 3 sangat relevan (beberapa ulasan), 2 relevan (1–2 ulasan), 1 sedikit/ambigu, 0 tidak ada bukti atau bertentangan. Relevan untuk Recall = grade ≥ 1.

**Validitas label otomatis** (139 pasangan yang juga berlabel otomatis): sepakat relevan/tidak 89,9%, tetapi grade sama persis hanya 37,4%; Spearman 0,12; kappa berbobot kuadratik 0,10. Label otomatis lebih murah hati (rata-rata 2,34 vs 2,06). Kesimpulan: label otomatis layak untuk biner, tidak untuk gradasi → nDCG versi otomatis tidak dipakai untuk keputusan.

**Hasil (nDCG@7 / Recall@7 / MRR@7, label manual, n = 19 query):**

| Varian | nDCG@7 | Recall@7 | MRR@7 | Δ nDCG vs baseline | Menang/kalah/seri | CI95 bootstrap |
|--------|--------|----------|-------|--------------------|-------------------|----------------|
| Baseline (per ulasan, k 60) | 0,8090 | 0,8239 | 0,9737 | — | — | — |
| Vektor per klausa | 0,8218 | 0,8363 | 0,9605 | +0,0128 | 12/6/1 | [−0,035; +0,065] |
| RRF k 5 | 0,8224 | 0,8314 | 0,9737 | +0,0134 | 9/3/7 | [−0,008; +0,035] |
| RRF k 10 | 0,8205 | 0,8239 | 0,9737 | +0,0115 | 7/4/8 | [−0,003; +0,030] |
| RRF k 20 / 40 / 100 | 0,810 / 0,810 / 0,809 | 0,8239 | 0,9737 | ≤ +0,0013 | hampir semua seri | ≈ 0 |

**Keputusan.**
- `COFIND_DENSE_CHUNKS=true` (keputusan pengguna). Kenaikan ranking kecil dan tidak signifikan, tetapi skor dense lebih selaras dengan penilaian manusia: AUC (grade ≥ 1 vs 0) 0,711 → 0,809. Biaya ANN +~27 ms (106 → 134 ms per pencarian).
- `COFIND_RRF_K=60` dipertahankan. k 5/10 sedikit lebih baik, tetapi CI95 memuat nol dan sebagian besar query seri; dilaporkan sebagai analisis sensitivitas. Dengan vektor per klausa aktif, k 10 hanya +0,005 di atas k 60.
- `COFIND_DENSE_MIN_SIM=0`. Rentang skor dense grade 0 (0,654–0,777) tumpang tindih dengan grade 3 (0,651–0,808); setiap ambang yang membuang toko menurunkan metrik (ambang 0,7239: nDCG −0,050, Recall 0,824 → 0,745).
- **Pembaruan: satuan vektor = kalimat** (menggantikan klausa). Eksperimen granularitas, lajur dense saja
  (`scripts/eval/embedding_granularity_experiment.py`, 18 kueri, Gemini, topk_decay@5), dengan rujukan
  pendekatan per kalimat dari ERRA (Cheng dkk., 2023): nDCG@7 ulasan utuh 0,660, kalimat 0,793, klausa 0,738.
  Kalimat vs ulasan p = 0,003 (uji permutasi berpasangan); kalimat vs klausa p = 0,25 (setara), tetapi
  vektornya hampir separuh (2.928 vs 5.077). Belum diuji di pipeline hybrid lengkap.

**Catatan.** Satu penilai (tanpa kappa antar-penilai); Recall dihitung relatif terhadap pool; kombinasi vektor per klausa + RRF k di luar pool punya 1–3 toko tak berlabel di top-7 (dihitung 0).

---

## H. Lajur sparse dan skor seri RRF (13 Desember 2026)

Skrip: `scripts/eval/sparse_lane_ablation.py` → [`data/eval/sparse_lane_ablation.json`](../data/eval/sparse_lane_ablation.json).
Katalog aktif 12 toko, 18 kueri, label manual §G. Uji berpasangan memakai nilai harapan per kueri atas
30 urutan profil acak, karena urutan `SELECT` tanpa `ORDER BY` tidak dijamin stabil. Statistiknya
bootstrap CI95 dan uji permutasi (10.000, seed 13).

**Cakupan label.** Hanya 96 dari 216 pasangan (kueri, toko) yang berlabel, karena pool §G dibuat saat
katalog 20 toko. Toko tanpa label dihitung 0 (standar). Versi *condensed* (Sakai 2007) membuang toko
tanpa label. Ada 36 pasangan tanpa label yang masuk top-5 salah satu varian. Pelabelan ulang
tidak dilakukan, jadi ini dicatat sebagai **keterbatasan**: selisih antarvarian bisa sebagian
berasal dari bias pooling. Karena itu kolom *condensed* dan judged@3 dilaporkan berdampingan.

| Varian (hybrid) | nDCG@3 | nDCG@5 | cond. nDCG@3 | judged@3 |
|---|---|---|---|---|
| FTS + seri urutan masukan (produksi lama), harapan atas urutan acak | 0,742 | 0,786 | 0,807 | 0,875 |
| FTS + seri peringkat rata-rata (**produksi baru**) | 0,776 | 0,816 | 0,828 | 0,889 |
| FTS tanpa deduplikasi token + rata-rata | 0,793 | 0,826 | 0,827 | 0,907 |
| BM25 per ulasan + rata-rata | 0,667 | 0,732 | 0,796 | 0,815 |
| Dense saja | 0,758 | 0,750 | 0,840 | 0,833 |
| Urutan acak | 0,323 | 0,379 | 0,726 | 0,448 |

Hasil:

- **Peringkat rata-rata untuk skor seri dipakai** (`COFIND_RRF_TIES=average`, default).
  - Dibanding produksi lama: nDCG@5 +0,030, CI95 [+0,011; +0,051], p = 0,008. Untuk nDCG@3: +0,034, CI95 [+0,001; +0,072], p = 0,09.
  - Pada produksi lama, 46% top-3 berubah hanya karena urutan baris tabel berubah, dan nDCG@3 berkisar 0,688–0,824. Dengan peringkat rata-rata, hasilnya identik untuk semua urutan.
  - Angka produksi lama pada urutan baris saat ini (nDCG@3 0,841) adalah kebetulan. Toko di urutan awal (Upz, KOKOTUKU, Haruna) juga paling sering berlabel relevan.
- **BM25 per ulasan tidak dipakai.** Dibanding FTS + rata-rata: nDCG@3 −0,109, CI95 [−0,220; −0,014], p = 0,047. nDCG@5 −0,084, p = 0,039.
  - BM25 memakai OR, jadi lajurnya memuat 4–12 toko (median 12), sedangkan FTS (AND untuk token inti) memuat median 6.
  - Dengan k = 60 di 12 toko, masuk atau tidaknya toko ke lajur lebih menentukan daripada peringkat di dalam lajur. Akibatnya, efek filter FTS hilang.
  - Versi *condensed* hanya −0,032 (tidak signifikan), jadi sebagian selisih bisa jadi bias pooling.
- **FTS tanpa deduplikasi** hanya +0,017 nDCG@3 (p = 0,46) dan butuh backfill ulang `review_tsv`, jadi belum diterapkan.
- **Latensi lajur sparse** (median per kueri): FTS 122 ms, BM25 memori 27 ms. Lajur berjalan paralel dengan dense.
- **Hybrid vs dense saja:** belum berbeda signifikan (nDCG@5 +0,066, p = 0,12).
- **Negasi di lajur sparse (13 Desember 2026).** Parser FTS Postgres memecah token gabungan
  `tidak_berisik` di indeks menjadi `tidak` + `berisik`, jadi indeks produksi tidak menyimpan negasi.
  Kata kunci seperti "tidak berisik" dulu justru mencari toko yang ulasannya menyebut "berisik". Kini kata
  dalam lingkup negasi dibuang dari token inti kueri (`sparse_tokens_from_keywords`). Makna negasinya tetap
  dibawa lajur dense dan need. Tidak ada kueri evaluasi teks bebas yang memuat negasi, jadi angka tabel di atas
  tidak berubah.

---

## Metadata prior (offline / admin saja)

Modul [`retrieval/metadata_prior.py`](../retrieval/metadata_prior.py) dipakai badge fasilitas admin, **bukan** hybrid retrieval atau pipeline rekomendasi.
