# Panduan backend Cofind: dari request sampai rekomendasi

Dokumen ini menjelaskan jalan sebuah permintaan rekomendasi di backend: file mana yang
dilewati, apa yang terjadi di tiap fase, dan di mana mencari bila ingin mendalami.
Nama file `PANDUAN_APP_PY.md` dipertahankan karena dirujuk dokumen lain; isinya kini
mencakup seluruh backend, bukan hanya `app.py`.

Baca **Bagian 1–3** untuk gambaran besar. **Bagian 4** adalah inti metode skripsi.

---

## 1. Gambaran besar

> LLM tidak mengarang daftar kafe. Retrieval memilih kandidat dari ulasan di database,
> lalu LLM hanya menulis ringkasan untuk kandidat itu. Setiap kalimat ringkasan diperiksa
> terhadap kutipan ulasan asli, dan toko yang tidak terbukti cocok tidak ditampilkan.

```mermaid
flowchart LR
  FE[Frontend React] -->|POST /api/recommend-by-preferences/stream| API[api/recommendation_routes.py]
  API --> P[recommendation/pipeline.py]
  P --> Q[query/: guardrail, orchestrator, intent]
  P --> R[retrieval/: BM25 + dense -> RRF]
  P --> G[generation/: bukti, ringkasan, verifikasi, kurasi]
  R --> DB[(PostgreSQL + pgvector)]
  G --> LLM[Gemini, fallback Hugging Face]
```

| Folder | Peran |
|---|---|
| `app.py` | Titik masuk Flask: blueprint, CORS, gzip, migrasi ringan saat startup, `/health`, `/api/llm/status` |
| `api/` | Endpoint HTTP per area; rekomendasi ada di `recommendation_routes.py` |
| `recommendation/` | Orkestrasi pipeline: profil toko, bukti per toko, ringkasan, rakit respons |
| `preprocessing/` | Normalisasi teks (slang, dialek Pontianak) |
| `query/` | Pemahaman kueri: kamus pill, guardrail teks bebas, orchestrator, intent LLM |
| `retrieval/` | BM25, embedding, pgvector, hybrid RRF |
| `generation/` | Panggilan LLM, need-evidence, Evidence Verifier, Claim Verifier, Response Curation |
| `features/` | Fitur aplikasi di luar metode: akun, ulasan, favorit, vote, fasilitas, feedback |
| `core/` | Infrastruktur: env, logging, koneksi DB, Redis, cache vektor, telemetri |

---

## 2. Saat server dinyalakan (`app.py`, ±400 baris)

1. `load_dotenv()` lalu impor modul (`generation.llm` memilih Gemini atau Hugging Face sesuai env).
2. `configure_logging()`: logger `cofind.*` ke stdout.
3. `app = Flask(__name__)` lalu `register_blueprints(app)` (`api/__init__.py`).
4. Flag pipeline dibaca sekali (`COFIND_DEV_LLM_STRICT`, `COFIND_MODAL_QUOTE_LLM`, …).
5. Migrasi ringan dengan retry: tabel feedback, kolom pencarian FTS, kolom Google Places,
   skema ulasan gabungan, dimensi vektor pgvector. Tidak ada migrasi data.
6. CORS untuk `/api/*` (Vercel + Vite lokal; override `CORS_ORIGINS`), header CORS juga
   ditempel pada respons 4xx/5xx, dan kompresi gzip untuk JSON ≥ 1 KB.
7. Thread latar: pemanasan cache katalog; preload model embedding hanya bila
   `COFIND_SEMANTIC_PRELOAD=true`.

Produksi menjalankan `gunicorn app:app` (lihat `railway.toml`); `python app.py` untuk lokal.

Endpoint yang masih didefinisikan di `app.py`:

| Endpoint | Fungsi |
|---|---|
| `GET /health` | Liveness murah, selalu 200 selama proses hidup (dipakai Railway) |
| `GET /health/deep` | Cek LLM, Redis, worker Celery; 503 bila LLM tidak tersedia |
| `GET /api/llm/status` | Konfigurasi LLM dan pipeline tanpa memanggil model |

---

## 3. Endpoint rekomendasi (`api/recommendation_routes.py`)

Semua endpoint di bawah wajib login (`features/auth_guards.require_authenticated_user`).

| Endpoint | Perilaku |
|---|---|
| `POST /api/recommend-by-preferences` | Menunggu sampai selesai, mengirim satu JSON |
| `POST /api/recommend-by-preferences/stream` | Server-Sent Events: `progress` per tahap, lalu satu `result`. Frontend memakai `fetch` + stream karena butuh header `Authorization` |
| `POST /api/recommend-by-preferences/feedback` | Simpan thumbs up/down per toko |
| `GET /api/recommend-by-preferences/feedback` | Peta vote user untuk satu set pill |
| `GET /api/recommend-by-preferences/feedback/summary` | Ringkasan evaluasi untuk admin |

Feedback **hanya disimpan** untuk analitik dan tampilan; tidak menyaring toko di fase mana pun.

Kedua endpoint rekomendasi memanggil generator yang sama:
`recommendation.pipeline.recommendation_pipeline_events(prefs, user, query_text)`.

### 3.1 Dua jalur input, saling eksklusif

`recommendation/request_prefs.read_recommendation_preferences()` membaca body:

```json
{ "preferences": ["kerja", "wifi_kencang"] }
```
atau
```json
{ "query_text": "tempat tenang buat nugas, wifi kencang" }
```

- **Jalur pill:** maksimal 1 pill aktivitas + 3 pill fasilitas; hanya kunci di `PILL_MAPPING` yang lolos.
- **Jalur teks bebas:** maksimal 100 karakter, hanya huruf, angka, spasi, dan koma (`query/intent.normalize_free_text_query`).
- Mengirim keduanya, atau tidak keduanya, ditolak dengan 400.

---

## 4. Pipeline rekomendasi (`recommendation/pipeline.py`)

Fungsi `recommendation_pipeline_events` membaca dari atas ke bawah seperti daftar isi;
setiap langkah adalah fungsi kecil di file yang sama.

```mermaid
flowchart TD
  A[Input pill / teks bebas] --> V{Valid?}
  V -->|tidak| E400[400]
  V -->|pill| PP[_parse_pill_query: pill -> kebutuhan pengguna]
  V -->|teks| FT[_parse_free_text_query: guardrail -> orchestrator -> intent LLM]
  FT -->|ditolak guardrail / kueri tak jelas| EX[keluar awal]
  PP --> F1[Fase 1: _load_profiles]
  FT --> F1
  F1 --> F2[Fase 2: _retrieve_candidates -> BM25 + dense -> RRF]
  F2 --> EV[_build_candidate_evidence + _verify_candidate_evidence]
  EV --> K{Ada kandidat?}
  K -->|tidak| Empty[200, daftar kosong + pesan]
  K -->|ya| F3[Fase 3: Response Curation bertahap]
  F3 --> OUT[1-3 toko + other_options + telemetri]
```

### 4.0 Pemahaman kueri (sebelum Fase 1)

- **Pill:** `query/pill_aliases.normalize_pill_keys` menyeragamkan kunci, lalu
  `generation/need_evidence.needs_from_pills` menurunkan *kebutuhan* pengguna (mis. "wifi
  kencang", "tenang") yang nanti harus dibuktikan kutipan.
- **Teks bebas:**
  1. `query/guardrails.evaluate_input_guardrails`: tolak prompt injection, ujaran kebencian,
     dan permintaan berbahaya sebelum ada panggilan LLM.
  2. `query/orchestrator.orchestrate_free_text_search`: lapisan deterministik untuk vibe,
     persona → fasilitas, hiperbola kualitas, dan dialek Pontianak.
  3. `query/intent.extract_search_intent` (LLM): kata kunci untuk BM25 + kalimat untuk dense.
  4. `query/edge_cases`: kueri dengan praanggapan keliru ditangani khusus.

### 4.1 Fase 1: hard filter (`recommendation/profiles.py`)

`_build_profiles_for_recommendation` memuat semua toko beserta ulasannya secara batch.
Toko tanpa minimal 1 ulasan (`REVIEW_BASED_MIN_REVIEWS = 1`) tidak ikut ranking. Profil
juga membawa ringkasan fasilitas dan sinyal komunitas untuk **tampilan/prompt**, bukan
sebagai pengganti bukti ulasan.

### 4.2 Fase 2: hybrid retrieval (`retrieval/hybrid.py`)

Pipeline selalu memakai mode **hybrid**; mode `sparse`/`dense` hanya untuk ablation
(`retrieval/modes.py`).

| Lajur | Isi | File |
|---|---|---|
| Sparse | BM25 level ulasan, agregasi `sum_top` 3 ulasan terbaik per toko | `retrieval/bm25.py` |
| Dense | Cosine kueri vs vektor ulasan (pgvector), agregasi `topk_decay` k = 5 | `retrieval/dense.py`, `embedding_store.py` |
| Aktivitas / atribut | Daftar peringkat leksikal per pill (ikut RRF, bukan penyaring) | `retrieval/hybrid.py` |

Semua lajur digabung dengan **Reciprocal Rank Fusion**, `score = Σ 1/(k + rank)` dengan
k = 60 (`reciprocal_rank_fusion`). Bobot kualitas toko default 0 (RRF murni). Pool ke Fase 3:
7 toko teratas (`COFIND_RETRIEVAL_TOP_K`).

Untuk pill, `PILL_MAPPING` (`query/pills.py`) dipakai sebagai **teks kueri**:
`review_keywords` menjadi token BM25, `dense_query` menjadi kalimat dense.

Setelah ranking, tiap kandidat diberi bukti (`_build_candidate_evidence`: kutipan yang cocok
secara kata atau makna) lalu **Evidence Verifier** (`generation/evidence_verifier.py`)
menilai kutipan: relevan secara embedding dan polaritasnya tidak menolak kebutuhan.

### 4.3 Fase 3: Response Curation (`generation/curation.py`)

Tanpa reranker: urutan tetap skor RRF. `run_batched_curation` memproses pool 5 kandidat
teratas (`COFIND_CURATION_POOL`) per batch:

1. **Precheck leksikal** (`recommendation/response._prepare_curation_candidate`): buang
   toko yang kutipannya justru menolak aktivitas (mis. "tidak cocok untuk kerja").
2. **Ringkasan LLM** per toko (`recommendation/summary.py`, prompt di `summary_prompt.py`).
3. **Cek sitasi kebutuhan** (`generation/need_evidence.check_sentence_citations`) dan
   **Claim Verifier** (`generation/claim_verifier.verify_summary`): kalimat yang tidak
   didukung kutipan dibuang atau dipangkas.
4. **Seleksi** (`curate_entries`): toko lolos hanya bila ringkasan akhir masih ada dan kutipan
   yang tersisa mendukung kebutuhan pengguna.
5. Bila kurang dari 3 toko lolos, batch berikutnya mengisi dari pool.

Hasil akhir **1 sampai 3** toko; sistem tidak memaksa mengisi 3 slot. Kandidat lain yang
lolos Fase 2 dikirim sebagai `other_options`.

Bila LLM gagal, ringkasan deterministik dari kutipan dipakai
(`_build_review_summary_deterministic`), kecuali `COFIND_DEV_LLM_STRICT=true` (503).

### 4.4 Progress bar (SSE)

| `stage` | Persen | Label di UI |
|---|---|---|
| `intent` | – | (jalur teks bebas, sebelum `start`) |
| `start` | 6 | Memahami konteks Anda |
| `profiles` | 22 | Mengumpulkan ulasan pengunjung |
| `scoring` | 48 | Mencari tempat yang relevan |
| `rerank` | 72 | Memilih yang paling cocok |
| `summary` | 88 | Menyusun rekomendasi untuk Anda |
| `done` | 100 | Rekomendasi siap |

Persen adalah perkiraan porsi waktu; yang pasti benar adalah tahap yang sedang berjalan.

```
event: progress
data: {"stage":"scoring","percent":48,...}

event: result
data: {"status_code":200,"body":{...}}
```

### 4.5 Isi satu rekomendasi

Dirakit di `recommendation/response._build_summary_output_entry`: identitas toko, skor dan
cakupan pill (terbukti / belum), paragraf ringkasan, `supporting_evidence` (kutipan
pendukung, catatan/caveat, rating, fasilitas), dan jumlah ulasan. Frontend menampilkannya
di `RecommendationModal`.

### 4.6 Tanpa personalisasi

Hasil hanya bergantung pada kueri dan data toko; riwayat pengguna (ulasan, favorit, vote,
feedback) tidak dipakai. Dua pengguna dengan kueri sama mendapat hasil sama.

---

## 5. Cache, flag, dan log

**Cache:** vektor embedding (memori → Redis → file di `cache/`, `core/vector_cache.py`) dan
profil toko Fase 1 (`retrieval/profile_cache.py`, otomatis usang bila ulasan/toko berubah).
Ringkasan **tidak** di-cache supaya teks selalu mengikuti kueri.

| Variabel | Default | Arti |
|---|---|---|
| `COFIND_RRF_K` | 60 | Konstanta RRF |
| `COFIND_RETRIEVAL_TOP_K` | 7 | Pool kandidat Fase 2 |
| `COFIND_CURATION_POOL` | 5 | Kandidat yang diproses curation |
| `COFIND_DENSE_AGGREGATE` / `COFIND_DENSE_TOP_K` | `topk_decay` / 5 | Agregasi skor dense per toko |
| `COFIND_DENSE_CHUNKS` | true | Vektor per kalimat untuk lajur dense (tabel `*_sentences`) |
| `COFIND_SEMANTIC_THRESHOLD` | 0,55 | Ambang kecocokan makna kutipan |
| `COFIND_EMBEDDING_PROVIDER` | `local` | `gemini` untuk konfigurasi skripsi |
| `COFIND_DEV_LLM_STRICT` | false | LLM wajib hidup; tanpa fallback deterministik |
| `CORS_ORIGINS` | Vercel + Vite lokal | Origin yang diizinkan |

Dasar setiap angka ada di [`docs/kalibrasi-parameter.md`](docs/kalibrasi-parameter.md).

**Log:** logger `cofind.recommend` (langkah fase), `cofind.metric` (durasi
`profile_load_ms`, `hybrid_retrieval_ms`, `llm_summary_ms`). Set
`COFIND_LOG_LEVEL_RECOMMEND=DEBUG` untuk melihat alasan toko lolos/gugur. Di akhir setiap
request (`_release_request_state`) budget embedding direset dan cache vektor di-flush;
kegagalan flush tidak menggagalkan respons.

---

## 6. Urutan belajar yang disarankan

1. `recommendation_pipeline_events` di `recommendation/pipeline.py`, dari atas ke bawah.
2. `PILL_MAPPING` di `query/pills.py` (lapis aktivitas vs fasilitas).
3. `retrieve_top_k` dan `reciprocal_rank_fusion` di `retrieval/hybrid.py`.
4. `run_batched_curation` di `generation/curation.py`.
5. `verify_summary` di `generation/claim_verifier.py` dan `check_sentence_citations` di `generation/need_evidence.py`.

Tes per tahap ada di `tests/<tahap>/` (lihat [`tests/README.md`](tests/README.md)); setiap
tahap bisa ditunjukkan langsung saat sidang dengan `scripts/demo_bab4/`.

---

## 7. Checklist pemahaman

1. Apa beda jalur pill dan jalur teks bebas, dan mengapa tidak boleh dikirim bersamaan?
2. Apa beda Fase 1, 2, dan 3?
3. Mengapa BM25 dan dense digabung dengan RRF, bukan dijumlahkan skornya?
4. Mengapa hasil bisa **nol toko**, bukan selalu tiga?
5. Apa peran LLM, dan apa yang **tidak** boleh dilakukannya?
6. Mengapa toko dengan wifi bagus bisa tidak muncul saat aktivitasnya "belajar"?
7. Mengapa kandidat ke-4 dan ke-5 ikut diproses padahal hasil maksimal 3?

Jawaban singkat:

1. Pill memakai kamus terkontrol; teks bebas lewat guardrail + intent LLM. Keduanya
   menghasilkan kueri yang berbeda bentuk, jadi satu request memakai satu jalur.
2. Filter toko berulasan → cari kandidat dari ulasan (BM25 + dense → RRF) → ringkasan LLM,
   verifikasi klaim, dan kurasi.
3. Skala skor BM25 dan cosine berbeda; RRF hanya memakai peringkat sehingga tidak perlu
   normalisasi skor.
4. Response Curation hanya meloloskan toko yang terbukti; tidak ada padding.
5. Menulis ringkasan (dan intent untuk teks bebas); tidak mengurutkan toko dan tidak boleh
   mengarang toko atau kutipan.
6. Kebutuhan aktivitas harus didukung kutipan; fasilitas saja tidak cukup.
7. Supaya hasil tetap terisi bila ada toko yang gugur di curation.

---

## 8. Menjalankan lokal

```powershell
python app.py                                   # backend di http://localhost:5000
$env:COFIND_LOG_LEVEL_RECOMMEND="DEBUG"; python app.py   # log tiap tahap
```

Frontend Vite (port 5173) sudah masuk daftar CORS default.

*Sumber kebenaran tetap kode: docstring `recommendation_pipeline_events` dan
`retrieval/hybrid.py`.*
