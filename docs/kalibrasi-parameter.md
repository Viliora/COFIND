# Kalibrasi Parameter Ranking — Cofind

**Legenda:** nilai **default kode** vs **nilai skripsi (dev)** setelah tuning pada [`data/eval/relevance_judgments.json`](../data/eval/relevance_judgments.json). Deployment production tidak diverifikasi dari repo.

**Dihapus dari jalur ranking (legacy):** `COFIND_HYBRID_*`, `COFIND_METADATA_*`, `COFIND_LLM_RERANK*`, LLM rerank, fusi metadata di hybrid.

---

## A. Parameter inti ranking (Fase 2 RRF)

| Nama Parameter | Lokasi | Default kode | Env Var | Efek | Rentang / literatur | Validasi |
|----------------|--------|--------------|---------|------|---------------------|----------|
| RRF constant `k` | `retrieval/hybrid.py` | 60 | `COFIND_RRF_K` | Kontribusi rank tail | 40–80 (Cormack et al. 2009) | `scripts/eval/relevance_metrics.py` |
| RRF pool size | `retrieval/hybrid.py` | 50 | `COFIND_RRF_POOL_SIZE` | Lebar union kandidat | 30–100 | Snapshot golden |
| Blend RRF norm : quality | `retrieval/hybrid.py` | **0.9 : 0.1** | — | Geser urutan dalam pool | 0.05–0.15 quality | Ablation manual |
| Top-K retrieval | `retrieval/hybrid.py` | 7 | `COFIND_RETRIEVAL_TOP_K` | Pool ke Fase 3 | 5–10 | Latency vs recall |
| Dense max reviews | `retrieval/hybrid.py` | 20 | `COFIND_DENSE_MAX_REVIEWS` | Ulasan di-encode pada jalur cadangan non-pgvector | 15–40 | Telemetry dense |
| ANN top-K | `retrieval/hybrid.py` | 300 | `COFIND_ANN_TOP_K` | Recall dense | 200–500 | `dense.ann_reviews` |
| Agregasi skor dense | `retrieval/hybrid.py` | topk_decay | `COFIND_DENSE_AGGREGATE` | Satu ulasan kebetulan tidak cukup mengangkat toko | max / topk_decay | `scripts/eval/dense_aggregate_ablation.py` |
| k ulasan dense per toko | `retrieval/hybrid.py` | 5 | `COFIND_DENSE_TOP_K` | nDCG@7 tertinggi pada ablation | 1–10 | `dense.dense_top_k`, `data/eval/dense_aggregate_ablation.json` |
| Vektor per kalimat | `retrieval/embedding_store.py` | true | `COFIND_DENSE_CHUNKS` | Skor ulasan = jarak kalimat terdekat (tabel `*_sentences`) | ulasan / kalimat / klausa | **kalimat**, `data/eval/embedding_granularity_experiment.json` |
| Ambang dense | `retrieval/hybrid.py` | 0 (mati) | `COFIND_DENSE_MIN_SIM` | Toko di bawah ambang keluar dari lajur dense saja | 0 / 0,65–0,75 | **0**, label manual §G |

**Sumber nilai skripsi (dev):** label manual 169 pasangan ([`data/eval/relevance_judgments_manual.json`](../data/eval/relevance_judgments_manual.json)), hasil analisis varian di [`data/eval/manual_eval_report.json`](../data/eval/manual_eval_report.json) (skrip pembuatnya, `compare_variants.py`, sudah dihapus; ada di tag `skripsi-bab4`). Lihat §G.

---

## B. Fase 3 — Response Curation

| Nama Parameter | Lokasi | Default | Env | Efek | Rentang | Validasi |
|----------------|--------|---------|-----|------|---------|----------|
| Pool kandidat RRF | `generation/curation.py` | 5 | `COFIND_CURATION_POOL` | Kandidat teratas yang boleh dipertimbangkan (diisi bertahap sampai 3 lolos) | 3–10 | `llm_pipeline.curation.dropped` |
| Claim Verifier | `generation/claim_verifier.py` | true | `COFIND_CLAIM_VERIFIER` | Buang/pangkas klaim tanpa bukti kutipan | on/off | `llm_pipeline.claim_verification` |
| Kutipan minimal (kata) | `recommendation/text.py` | 4 | `COFIND_MIN_QUOTE_WORDS` | Kutipan lebih pendek diperluas ke kalimat asal atau dibuang | 3–5 | Uji `test_retrieval_fixes.py` |
| Grounding | `generation/grounding.py` | true | `COFIND_LLM_GROUNDING_CHECK` | Kutipan harus di review | — | Ungrounded count |

---

## C. Semantic / embedding (dense)

| Nama Parameter | Lokasi | Default | Env | Validasi |
|---

## E. Free text & operasional

| Parameter | Default | Env | Catatan |
|-----------|---------|-----|---------|
| Free text intent | true | `COFIND_FREE_TEXT_INTENT` | Keywords untuk RRF |
| Legacy coverage env | — | `COFIND_COVERAGE_*` | **Tidak dibaca** jalur RAG; tetap di `.env.example` sebagai dokumentasi |

Summary LLM, cache vektor, logging: lihat `.env.example` § operasional.

---

## F. Metrik evaluasi

```bash
python scripts/eval/relevance_metrics.py --judgments data/eval/relevance_judgments.json --run-retrieval
python scripts/eval/dense_vs_hybrid_ablation.py --k 7 30
python scripts/eval/dense_aggregate_ablation.py
python scripts/eval/check_golden.py --full
```

Baseline struktural: [`data/eval/baseline.json`](../data/eval/baseline.json) (tanpa expect metadata gate).

Skrip ablation memakai `--k 7 30` agar metrik @7 tidak terpotong bila `.env` produksi memakai `COFIND_RETRIEVAL_TOP_K` lebih kecil. Skrip tuning lama (`threshold_tuning.py`, `compare_variants.py`) sudah dihapus; ada di tag `skripsi-bab4`.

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

## Metadata prior (offline / admin saja)

Modul [`retrieval/metadata_prior.py`](../retrieval/metadata_prior.py) dipakai badge fasilitas admin, **bukan** hybrid retrieval atau pipeline rekomendasi.
