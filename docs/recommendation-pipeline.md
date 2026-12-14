# Pipeline rekomendasi Cofind

Dokumen ini menjelaskan alur rekomendasi produksi setelah penyederhanaan untuk skripsi: **retrieval hybrid (BM25 + dense → RRF) → bukti kutipan → Evidence Verifier → urutan RRF → bukti per kebutuhan (need evidence) → summary LLM bersitasi → cek sitasi deterministik → guard cakupan need → Response Curation**. Tidak ada reranker model maupun LLM. Urutan kandidat mengikuti skor RRF. Setelah curation, toko yang lolos (maksimal 3) diurutkan ulang menurut jumlah kebutuhan yang didukung ulasan; bila seri, kembali ke urutan RRF. Fasilitas ikut ranking hanya lewat lajur atribut, yang memakai bukti ulasan (ditambah jam buka profil untuk `buka_24_jam`). Metadata fasilitas Google tidak dipakai.

Pemetaan komponen ke taksonomi RAG Huang & Huang (2026), status dasar setiap aturan, dan temuan audit ada di [arsitektur-rag.md](arsitektur-rag.md).

## Ringkasan arsitektur

1. **Input:** pill **atau** free text (saling eksklusif di UI dan API).
2. **Free text:** `extract_search_intent` → `keywords` + `dense_query` → hybrid retrieval.
3. **Tanpa routing strategi:** tidak ada klasifikasi kueri untuk memilih mode. Setelah Fase 1, setiap kueri (pill maupun teks bebas) langsung masuk retrieval hybrid; mode `sparse`/`dense` hanya tersedia eksplisit lewat parameter `retrieval_mode` untuk ablasi.
4. **Fase 2:** retrieval hybrid (BM25 + dense/ANN) → **RRF**. Pill aktivitas menambah lajur leksikal aktivitas. Fasilitas yang diminta, baik lewat pill maupun terdeteksi di teks bebas, menambah lajur atribut.
5. **Fase 2b: Evidence Verifier** (`generation/evidence_verifier.py`): relevansi kutipan memakai cosine embedding (kebutuhan, kutipan) dari model + cache gerbang makna; polaritas memakai cascade: aturan leksikal (`generation.aspect_sentiment`, `generation.weakness`) dulu, lalu kutipan berlabel supporting diperiksa ulang LLM yang hanya boleh menurunkan (lihat **Cascade polaritas** di bawah) → supporting / caveat / irrelevant. Berlaku untuk pill dan teks bebas; tanpa tabel offline. Menggantikan ABSA IndoBERT per klausa.
6. **Fase 3: Response Curation** (`generation/curation.py`): urutan kandidat = skor RRF. Pool teratas (`COFIND_CURATION_POOL`, default 5) diproses bertahap: precheck penolakan aktivitas (leksikal) → bukti per need (`generation/need_evidence.py`) → summary LLM bersitasi (verdict per need + kalimat yang merujuk ID klausa, satu panggilan) → **cek sitasi deterministik** (`generation.need_evidence.check_sentence_citations`, membuang kalimat tanpa klausa pendukung) → validasi verdict + guard cakupan need → seleksi: toko lolos bila ringkasan akhir masih ada dan ada need yang didukung/campuran, atau kutipan mendukung kebutuhan pill (aktivitas, fasilitas), atau kutipan bukti untuk teks bebas umum. Claim Verifier LLM sudah dihapus (lihat bagian cek sitasi di bawah). Batch berikutnya mengisi kekurangan sampai 3 toko, sehingga hasil **1 sampai 3 toko**. Toko yang lolos lalu diurutkan menurut jumlah kebutuhan yang didukung; bila seri, menurut urutan RRF (`run_batched_curation`, telemetri `reordered_by_need`).
7. **Respons:** `recommendations` (skema tidak berubah) + telemetri `llm_pipeline.curation` (toko yang disaring dan alasannya).

Orkestrasi utama: [`recommendation/pipeline.py`](../recommendation/pipeline.py) (re-export dari [`app.py`](../app.py)).

## Modul utama

| Lapisan | File |
|---------|------|
| UI pill ⇌ keyword | `frontend-cofind/src/pages/ShopList.jsx` |
| HTTP + SSE | `app.py` → `_recommendation_pipeline_events` |
| Intent free text | `query/intent.py` |
| Query aneh / PVQR | `query/edge_cases.py` |
| Retrieval RRF (hybrid; sparse/dense hanya untuk ablasi) | `retrieval/hybrid.py`, konstanta mode di `retrieval/modes.py` |
| Bukti & kutipan | `recommendation/evidence.py`, `recommendation/quotes.py` |
| Evidence Verifier Fase 2b | `generation/evidence_verifier.py` |
| Bukti per kebutuhan, cek sitasi | `generation/need_evidence.py` |
| Cascade polaritas (tahap LLM) | `generation/polarity_judge.py` |
| Response Curation Fase 3 | `generation/curation.py` |
| Summary LLM | `recommendation/summary.py` (prompt: `recommendation/summary_prompt.py`; cek kutipan verbatim: `generation/grounding.py`) |

### Env aktif (subset)

| Env | Fungsi |
|-----|--------|
| `COFIND_RRF_K`, `COFIND_RRF_POOL_SIZE`, `COFIND_RETRIEVAL_TOP_K` | Retrieval |
| `COFIND_CURATION_POOL`, `COFIND_MIN_QUOTE_WORDS` | Fase 3 Response Curation |
| `COFIND_NEED_TOPK`, `COFIND_NEED_CLAUSE_MIN_SIM`, `COFIND_NEED_STRONG_SIM`, `COFIND_NEED_MAX`, `COFIND_CITATION_MIN_SIM` | Need evidence + cek sitasi |
| `COFIND_INTENT_MIN_CANDIDATES` | Fallback lajur tunggal (ablasi sparse/dense) |
| `COFIND_EVIDENCE_VERIFIER`, `COFIND_EVIDENCE_POOL`, `COFIND_EVIDENCE_MIN_SIMILARITY` | Evidence Verifier |
| `COFIND_POLARITY_LLM`, `COFIND_POLARITY_LLM_MAX_ITEMS` | Cascade polaritas (tahap LLM) |
| `COFIND_FREE_TEXT_INTENT` | Intent LLM |
| `COFIND_BM25_BACKEND`, `COFIND_EMBEDDING_MODEL` | Dense + BM25 |

Daftar lengkap: [`.env.example`](../.env.example).

---

## Diagram alur

```mermaid
flowchart TD
  input[Pill atau free_text] --> f1[Fase1 profil ulasan]
  f1 --> hy[Hybrid BM25 plus dense RRF]
  hy --> ev[Evidence kutipan ulasan]
  ev --> ver[Fase2b Evidence Verifier embedding plus polaritas]
  ver --> rrf[Urutan skor RRF]
  rrf --> need[Bukti per need: embedding klausa + frasa leksikal]
  need --> out[Summary LLM bersitasi, cek sitasi, guard need, Response Curation 1 sampai 3 toko]
```

---

## Cabang input

```mermaid
flowchart TD
  START([Request]) --> READ["_read_recommendation_preferences()"]
  READ --> V1{Ada pill?}
  V1 -->|tidak| V2{Ada query_text?}
  V2 -->|tidak| E400[400]
  V1 -->|ya| V3{Juga query_text?}
  V3 -->|ya| E400b[400]
  V3 -->|tidak| PILL[Jalur pill]
  V2 -->|ya| INTENT[extract_search_intent]
  INTENT --> FT[keywords + dense_query]
  PILL --> PIPE([pipeline Fase 1–3])
  FT --> PIPE
```

Free text: `MAX_FREE_TEXT_CHARS = 100` (validasi di intent/API). Kelas query (`negative_sentiment`, `false_presupposition`, `off_domain`, `standard`) di [`query/edge_cases.py`](../query/edge_cases.py).

---

## Mekanisme RRF (Fase 2)

Untuk setiap toko (`place_id`) `d`: `RRFscore(d) = Σ_r 1/(k + rank_r(d))` (`retrieval/hybrid.py`).

| Elemen | Nilai / perilaku |
|---|---|
| Konstanta `k` | 60, env `COFIND_RRF_K` |
| Ukuran pool per daftar | 50 teratas per skor mentah, env `COFIND_RRF_POOL_SIZE` |
| Daftar 1: BM25 | Peringkat dari BM25 (Postgres FTS pada produksi, lihat [infrastruktur-data.md](infrastruktur-data.md)) |
| Daftar 2: dense | pgvector: *k* ulasan terdekat per toko, rata-rata biasa atas min(n, *k*) ulasan (`topk_mean`); cadangan: encode ulasan di proses |
| Daftar 3 (kondisional) | Leksikal aktivitas: otomatis bila ada pill aktivitas; hanya berisi toko dengan bukti aktivitas di ulasan (`shop_has_activity_signal`); tanpa env tersendiri |
| Daftar 4 (kondisional) | Atribut/fasilitas: aktif bila ada fasilitas yang diminta; hanya berisi toko yang ulasannya menyebut fasilitas itu (sadar negasi), diurutkan menurut cakupan lalu jumlah ulasan berbukti (`attribute_evidence_scores`). Untuk `buka_24_jam`, jam buka profil juga dihitung sebagai bukti |
| Free text | Tanpa lajur aktivitas: daftar 1 dan 2, ditambah daftar 4 bila fasilitas terdeteksi oleh orkestrator, intent LLM, atau pencocokan leksikal (`attribute_pills_in_text`) |

Setelah fusi, `rrf_norm = rrf_score / max(rrf_scores)`. Pencampuran dengan skor kualitas toko
(`blend_rrf_norm_with_quality`) hanya aktif bila `COFIND_RETRIEVAL_QUALITY_WEIGHT > 0`; default 0
berarti **RRF murni** (produksi memakai 0). Karena itu bias rating dari aturan hiperbola orkestrator (`quality_by_place_for_orchestration`) tidak berpengaruh di produksi. Metadata fasilitas Google tidak ikut ranking; fasilitas hanya masuk lewat daftar 4;
`retrieval/metadata_prior.py` tersisa hanya sebagai sumber fungsi bantu negasi untuk
`generation/aspect_sentiment.py` dan `generation/weakness.py`.

---

## Perbandingan jalur Fase 2

| | Pill | Free text |
|---|------|-----------|
| Entry | `retrieve_top_k` | `retrieve_top_k_by_text` |
| Query | PILL_MAPPING + dense aktivitas | keywords + dense_query (LLM) |
| Ranking | RRF + lajur aktivitas (bila ada pill aktivitas) + lajur atribut (bila ada pill fasilitas) | RRF + lajur atribut (bila fasilitas terdeteksi di teks) |
| Fasilitas | Lewat lajur atribut, dari bukti ulasan (+ jam buka untuk `buka_24_jam`); metadata Google **tidak** dipakai | Sama |

`metadata_support` / `metadata_gate` di respons API tetap kosong untuk kompatibilitas UI lama.

---

## Need evidence, aturan pemisahan, dan cek sitasi

**Skor dense per toko.** Lajur dense mengambil *k* ulasan terdekat per toko (`COFIND_DENSE_TOP_K`=5, jarak eksak, bukan HNSW + filter yang bisa melewatkan toko), lalu menghitung rata-rata berbobot 1/*i* (`COFIND_DENSE_AGGREGATE=topk_decay`). Satu ulasan kebetulan cocok tidak lagi cukup mengangkat toko. Di ringkasan, jumlah ulasan pendukung dilaporkan jujur: kalimat guard menyebut "baru satu ulasan" atau "setidaknya N ulasan", dan cek sitasi membuang kalimat generalisasi ("umumnya", "banyak pengunjung") bila kebutuhan yang dirujuk hanya didukung kurang dari 2 ulasan (alasan `overgeneralized`). Ablation: `data/eval/dense_aggregate_ablation.json`.

**Aturan pemisahan.** Token retrieval (`query_tokens`, ekspansi kueri, token hint pill) hanya dipakai untuk menjaring kandidat (BM25 / dense / RRF). Semua yang dilihat LLM ringkasan atau pengguna berasal dari **needs** (`{id, label, query, terms}`; dari intent LLM untuk teks bebas, dari `dense_query` pill untuk jalur pill):

| Yang dilihat | Sumber |
|---|---|
| Blok data prompt ringkasan | klausa ber-ID per need (`need_prompt_block`), tanpa "kutipan umum" |
| Kutipan modal (pendukung + keluhan) | klausa need yang dirujuk verdict (`need_modal_quotes`) |
| Garis bawah bukti di paragraf | predikat berbasis need (`need_support_predicate`) |
| Fallback tanpa LLM | verdict data per need (`deterministic_need_paragraph`) |

Akibatnya token bocor seperti `wifi` dari hint pill atau `stop`/`kontak` yang terpecah (kini dinormalisasi jadi `stopkontak`) tidak pernah muncul sebagai topik jawaban.

**Normalisasi teks (`preprocessing/normalize.py`).** Dua pintu dengan tahap bersama:

| Pintu | Tahap | Dipakai oleh |
|---|---|---|
| `normalize_for_embedding` | 1 bersihkan format non-teks (HTML/URL/emoji/simbol), 2 rapikan whitespace dan tanda baca (angka dilindungi), 3 huruf kecil + buang aksen, 4 huruf berulang (maks 2, lalu cocokkan ke kosakata berfrekuensi) | `retrieval.dense.clean_text_for_embedding`: teks ulasan, chunk, dan kueri yang di-embed (simetris) |
| `normalize_for_sparse` | tahap 1–4 + 5 kamus (domain > Melayu Pontianak > slang) + 6 negasi/kontras (`ga/gak/ngga/...` → `tidak`, `banget/bgt` → `sangat`, `tp/namun` → `tapi`) | kolom `reviews.review_text_normalized`, BM25 |

BM25 menambah token gabungan `tidak_<kata>` (`add_negation_tokens`): "ga berisik" → `tidak berisik tidak_berisik`, "berisik banget" → `berisik sangat`. Lingkup negasi berhenti di tanda baca dan `tapi`. Stopword tidak dihapus dan angka dipertahankan. `normalize_text_with_slang` tetap ada sebagai versi sparse tanpa token tanda baca untuk pencocokan frasa. Daftar penanda negasi satu sumber: `preprocessing.normalize.NEGATOR_FORMS` (dipakai juga oleh `retrieval.hybrid` dan `generation.need_evidence`). Kosakata korpus untuk tahap 4: `python scripts/ops/build_review_vocab.py` → `data/review_vocab.txt`.

Setelah aturan normalisasi berubah, jalankan ulang `python scripts/ops/backfill_review_text_normalized.py --all` dan `python scripts/ops/backfill_review_embeddings.py --chunks --refresh-stale` (hash teks berubah, semua chunk dianggap basi).

**Bukti per need.** Ulasan disaring dengan vektor ulasan, lalu klausa paling mirip dilokalisasi (ambang `COFIND_NEED_CLAUSE_MIN_SIM=0.85`) dan digabung dengan pencocokan **frasa** leksikal (bukan kantong kata). Polaritas per klausa leksikal (keluhan/ketiadaan, negasi ganda seperti "jarang ribut"); need ternegasi ("tidak banyak anak kecil", "tanpa live music") membalik makna kemunculan kata. Polaritas leksikal ini lalu diperiksa ulang dengan cascade di bawah.

**Cascade polaritas (kamus → LLM yang hanya boleh menurunkan).** Kamus menemukan keluhan dengan presisi tinggi, tetapi keluhan yang frasanya tidak terdaftar ("wifinya ngadat terus") dinilai positif dan bisa tampil sebagai bukti pendukung. Setelah bukti need semua toko terkumpul dan sebelum ringkasan LLM, `refine_need_polarity` mengirim klausa tampil yang menurut kamus **positif** ke `generation.polarity_judge` dalam satu panggilan (temperature 0, JSON). Label LLM: `mendukung` / `keluhan` / `tidak_membahas`. Aturannya asimetris:

| Hasil kamus | Jawaban LLM | Hasil akhir |
|---|---|---|
| keluhan | (tidak dikirim) | keluhan |
| positif | `keluhan` | keluhan |
| positif | `tidak_membahas` | klausa dibuang dari bukti |
| positif | `mendukung`, kosong, ID/label tidak valid | positif (label kamus) |
| positif | LLM mati / gagal / JSON rusak | positif (label kamus) |

LLM tidak pernah menaikkan keluhan menjadi dukungan dan tidak bisa menambah bukti, sehingga kesalahan LLM paling buruk menyembunyikan dukungan yang benar, bukan menciptakan dukungan palsu. `n_pos`/`n_neg`/`data_verdict` disesuaikan sebelum prompt ringkasan, verdict, kutipan modal, dan curation membacanya. Evidence Verifier (Fase 2b) memakai aturan yang sama: supporting → caveat / irrelevant. Maksimal `COFIND_POLARITY_LLM_MAX_ITEMS` (default 40) klausa per panggilan; sisanya tetap berlabel kamus. Setiap perubahan label dicatat di log `polarity_judge`; telemetri di `need_coverage.polarity_judge`. `COFIND_POLARITY_LLM=false` mengembalikan perilaku leksikal murni.

**Generasi bersitasi menggantikan Claim Verifier LLM.** Step 5 mengembalikan `{"needs":[...], "sentences":[{"text","evidence":["c1"],"need":["n1"]}]}` dalam satu panggilan. `check_sentence_citations` (deterministik) membuang kalimat yang: tidak merujuk klausa valid; isinya tidak tertelusur ke klausa yang dirujuk (kata isi bersama atau embedding ≥ `COFIND_CITATION_MIN_SIM`); menyebut fakta konkret (harga, jam, fasilitas) yang tidak ada di klausa/kebutuhan/profil; mengklaim need yang tidak dibahas ulasan; atau menyatakan "belum ada ulasan" untuk need yang punya bukti. Kalimat ketiadaan yang jujur untuk need `tidak_dibahas` dipertahankan. Bila kalimat pembuka atau >1/3 kalimat dibuang, ringkasan di-retry sekali dengan umpan balik kalimat yang dibuang. Telemetri: `llm_pipeline.citation_check`.

Alasan Claim Verifier LLM dihapus (13 Desember 2026): (1) satu panggilan LLM tambahan per toko; (2) prompt-nya menilai klaim ketiadaan sebagai "tidak didukung", sehingga kalimat jujur "belum ada ulasan soal X" dibuang; (3) verdict per need sudah divalidasi data. (4) verifikatornya terlalu ketat sehingga kalimat berbukti ikut dibuang atau dipangkas, dan ringkasan kehilangan kalimat pembuka. Celah yang tersisa (klaim bebas di luar kebutuhan) ditutup cek sitasi tanpa biaya LLM.

**Evaluasi** (`scripts/eval/need_coverage_eval.py`, 135 sel gold, draf Claude belum diverifikasi):

| konfigurasi | accuracy | macro-F1 | absence error | hallucinated support |
|---|---|---|---|---|
| Leksikal saja | 0.600 | 0.413 | 0.091 | 0.071 |
| Semantik, verdict data @0.85 | 0.652 | 0.437 | 0.025 | 0.357 |
| Semantik + verdict LLM (produksi) | 0.726 | 0.632 | 0.033 | 0.286 |

Semantik memangkas absence error (kasus "musala tidak dibahas" padahal ada ulasan) dari 9,1% menjadi 2,5–3,3%; verdict LLM menekan dukungan palsu dari klausa generik ("tempatnya nyaman"). Ambang 0.85 terbaik pada sweep 0.78–0.92. Angka diperbarui setelah gold diverifikasi (`--verified-only`).

---

## Evaluasi (skripsi)

| Artefak | Peran |
|---------|--------|
| [`data/eval/eval_queries.json`](../data/eval/eval_queries.json) | Query eval dari calon pengguna (contoh: [`eval_queries.example.json`](../data/eval/eval_queries.example.json)) |
| [`data/eval/relevance_judgments.json`](../data/eval/relevance_judgments.json) | Label relevansi manual 0–3 |
| [`scripts/eval/relevance_metrics.py`](../scripts/eval/relevance_metrics.py) | nDCG@k, Recall@k, MRR@k |
| [`data/eval/need_gold.json`](../data/eval/need_gold.json) | Set gold need coverage: 15 query × 3 toko × need, verdict dianotasi (draf Claude → verifikasi manusia) |
| [`scripts/eval/build_need_gold_sheet.py`](../scripts/eval/build_need_gold_sheet.py) | Pemuat korpus dan gold untuk `need_coverage_eval.py` |
| [`scripts/eval/need_coverage_eval.py`](../scripts/eval/need_coverage_eval.py) | Akurasi verdict need: leksikal vs semantik (sweep ambang) vs semantik+LLM; absence error & hallucinated support |

Kalibrasi parameter: [`docs/kalibrasi-parameter.md`](kalibrasi-parameter.md).

---

## Tes terkait

- `python -m pytest tests -q -p no:cacheprovider`
- `tests/generation/test_response_curation.py`, `tests/generation/test_faithfulness_context.py` — seleksi 1–3 toko dan konteks kutipan
- `tests/generation/test_need_evidence.py`, `tests/evaluation/test_need_gold.py` — bukti per need, cek sitasi, skema gold + metrik
- `tests/generation/test_polarity_judge.py` — cascade polaritas: LLM hanya menurunkan, fallback kamus saat LLM gagal
- `tests/app/test_api_characterization.py` — daftar route, guard admin, respons JSON/SSE rekomendasi
