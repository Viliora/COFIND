# Panduan `app.py` — Otak Rekomendasi Cofind

Dokumen ini menjelaskan **seluruh isi** `app.py`: apa yang dilakukan file ini, bagaimana membacanya, dan bagaimana tiap bagian saling terhubung. Ditulis agar bisa dipelajari bertahap, bukan dihafal sekaligus.

Kalau Anda baru membuka repo, baca **Bagian 1–4** dulu. Bagian 5 adalah inti skripsi. Bagian 6–9 untuk memahami helper, endpoint, dan cache.

---

## Cara memakai dokumen ini

| Tujuan Anda | Baca |
|---|---|
| Paham “apa itu `app.py` dalam 3 menit” | Bagian 1 |
| Tahu urutan kode dari atas ke bawah | Bagian 2 |
| Mengerti saat server dinyalakan | Bagian 3 |
| Tahu endpoint mana yang masih di sini vs pindah | Bagian 4 |
| Menguasai alur rekomendasi (wajib) | Bagian 5 |
| Mengerti helper (keyword, caveat, summary) | Bagian 6 |
| Mengerti HTTP yang tersisa di file ini | Bagian 7 |
| Mengerti cache & flag lingkungan | Bagian 8 |
| Melanjutkan ke modul lain | Bagian 9 |

Istilah teknis ditulis apa adanya, lalu dijelaskan dengan analogi singkat.

---

## 1. Apa itu `app.py`?

**Bahasa teknis:** `app.py` adalah titik masuk Flask backend Cofind. File ini membuat objek `Flask`, mendaftarkan CORS, memanggil blueprint HTTP untuk CRUD (toko, auth, ulasan, favorit, vote, want-to-visit, admin), lalu **menyimpan pipeline rekomendasi berbasis RAG** beserta endpoint terkait.

**Bahasa mudah:** Anggap backend seperti restoran. Blueprint di folder `api/` adalah pelayan yang urus pesanan biasa (login, lihat toko, tulis ulasan). `app.py` adalah **dapur rekomendasi**: di sinilah sistem memutuskan “kafe mana yang cocok untuk belajar / kerja / keluarga”.

Satu kalimat yang aman di sidang:

> LLM tidak mengarang daftar kafe dari udara. Retrieval memilih kandidat dari ulasan di database. LLM hanya mengurutkan kandidat itu dan menyusun ringkasan, dengan kutipan yang harus ada di review asli.

### Yang ada di `app.py`

- Inisialisasi Flask, logging, CORS, migrasi tabel ringan saat startup
- Kosakata preferensi: `PILL_MAPPING`, `PILL_LABELS`, `FACILITY_ATTRIBUTE_PILLS`
- Pipeline rekomendasi: `_recommendation_pipeline_events`
- Endpoint: rekomendasi (JSON + SSE), feedback, saran pill, status LLM, health
- Status pipeline untuk `/health` (urutan akhir RRF + Response Curation)

### Yang **tidak** lagi di `app.py`

CRUD toko, login, ulasan, favorit, vote, want-to-visit, dan admin sudah pindah ke paket `api/`. Di file ini masih ada komentar pemisah kosong (`COFFEE SHOPS API ENDPOINTS`, `AUTHENTICATION`, …). Itu sisa pemisahan modul, **bukan** endpoint yang masih hidup.

```mermaid
flowchart TB
  Browser[Frontend React] --> Flask[Flask app.py]
  Flask --> BP[Blueprint api/]
  Flask --> Pipe[Pipeline rekomendasi di app.py]
  BP --> DB[(PostgreSQL Supabase)]
  Pipe --> DB
  Pipe --> Hybrid[hybrid_retrieval.py]
  Pipe --> LLMMod[llm_recommender.py]
  LLMMod --> HF[Hugging Face / Llama]
  Pipe --> Fac[facilities.json]
```

---

## 2. Peta file: baca dari atas ke bawah

File ini panjang (~5.000 baris). Jangan dibaca linier. Pakai peta ini.

| Perkiraan baris | Isi | Peran |
|---|---|---|
| 1–90 | Import + `load_dotenv()` + logging | Siapkan dependensi. `load_dotenv()` **wajib di paling atas** supaya token Hugging Face sudah ada sebelum `llm_backend` dimuat. |
| 92–208 | `Flask()`, `register_blueprints()`, CORS, `@app.after_request` | Kerangka HTTP. |
| 212–337 | Blok komentar kosong | Sisa endpoint yang sudah pindah ke `api/`. Boleh diabaikan. |
| 340–365 | Label fasilitas Google → teks Indonesia | Dipakai merangkum `facilities.json` untuk prompt/tampilan. |
| 368–530 | Utilitas LLM JSON | Membersihkan & memperbaiki JSON yang dikeluarin model. |
| 590–835 | `PILL_MAPPING` dan turunan | **Kamus preferensi.** Semua pill yang diizinkan hidup di sini. |
| 837–950 | Sinyal fasilitas vs intent | Mencocokkan label fasilitas dengan pill user. |
| 955–1118 | Profil toko + batch review | Fase 1: ambil data kandidat dari DB. |
| 1120–2414 | Matching kata, caveat, kutipan modal | Aturan “kutipan ini bukti atau keluhan?” |
| 2416–3144 | Scoring hybrid lama + evidence | **Jalur lama.** Fungsi masih ada, pipeline hidup tidak memanggilnya. Lihat §6.5. |
| 3146–3950 | Summary deterministik + LLM | Paragraf di modal rekomendasi. |
| 3958–4235 | Progress SSE + persiapan kandidat | UI progress bar + kutipan tampilan kandidat. |
| **4237–4524** | **`_recommendation_pipeline_events`** | **Jantung file. Mulai dari sini kalau ingin paham alur.** |
| 4527–4819 | Endpoint HTTP yang masih di `app.py` | Pintu masuk dari frontend. |
| 4947–4952 | `if __name__ == '__main__'` | `python app.py` untuk development. |

**Saran belajar:** buka `_recommendation_pipeline_events` (sekitar baris 4237), lalu loncat ke fungsi yang dipanggilnya. Jangan mulai dari helper keyword di tengah file.

---

## 3. Apa yang terjadi saat server dinyalakan

Urutan di bagian atas file:

1. **`load_dotenv()`** — baca `.env` (token HF, `DATABASE_URL`, flag pipeline).
2. Import modul berat (`llm_backend`, `hybrid_retrieval`, `semantic_match`, …).
3. **`configure_logging()`** — log ke stdout, nama logger `cofind.*`.
4. **`app = Flask(__name__)`** lalu **`register_blueprints(app)`**.
5. Flag lingkungan: preload embedding, mode ketat, dsb.
6. Thread daemon (opsional): preload model embedding supaya request pertama tidak menunggu load model. Default **mati** (`COFIND_SEMANTIC_PRELOAD=false`).
7. Pastikan tabel (tanpa migrasi data):
   - pastikan tabel `recommendation_feedback`
   - pastikan tabel `preference_suggestions`
8. CORS untuk `/api/*` (Vercel + Vite lokal; override `CORS_ORIGINS`).
9. Hook `after_request` menempelkan header CORS juga pada error 4xx/5xx, supaya browser tidak “gagal CORS” padahal masalahnya 401/500.

Produksi biasanya dijalankan lewat Gunicorn yang mengimpor objek `app`, bukan lewat blok `if __name__`.

---

## 4. Pembagian kerja: `app.py` vs `api/`

`register_blueprints()` di `api/__init__.py` menempelkan tujuh blueprint ke Flask yang sama. Request ke `/api/coffeeshops` **tidak** melewati pipeline rekomendasi.

| Blueprint | File | Contoh path |
|---|---|---|
| Katalog toko | `api/coffeeshop_routes.py` | `GET /api/coffeeshops` |
| Auth | `api/auth_routes.py` | `POST /api/auth/login` |
| Ulasan | `api/review_routes.py` | `POST /api/reviews` |
| Favorit | `api/favorite_routes.py` | `POST /api/favorites` |
| Vote / pros-cons | `api/vote_routes.py` | `POST /api/coffeeshops/<id>/votes` |
| Ingin dikunjungi | `api/want_to_visit_routes.py` | `POST /api/want-to-visit` |
| Admin | `api/admin_routes.py` | `GET /api/admin/shops` |

Endpoint yang **tetap di `app.py`** karena melekat pada pipeline LLM:

- `POST /api/recommend-by-preferences`
- `POST /api/recommend-by-preferences/stream`
- feedback rekomendasi
- saran pill baru
- `GET /api/llm/status`
- `GET /health`

---

## 5. Pipeline rekomendasi (inti `app.py`)

Frontend (user sudah login) mengirim pill, bukan teks bebas:

```json
{
  "preferences": ["kerja"],
  "attributes": ["wifi_kencang", "banyak_colokan_terminal"]
}
```

Batas input (`_read_recommendation_preferences`):

- konteks aktivitas: **maksimum 1** (`_MAX_ACTIVITY_PILLS`)
- atribut fasilitas: **maksimum 3** (`_MAX_ATTRIBUTE_PILLS`)
- hanya kunci yang ada di `PILL_MAPPING` yang lolos

Dua pintu HTTP memanggil generator yang **sama**:

| Endpoint | Perilaku |
|---|---|
| `POST /api/recommend-by-preferences` | Tunggu sampai selesai, kirim satu JSON. Event `progress` dibuang. |
| `POST /api/recommend-by-preferences/stream` | Server-Sent Events: `progress` tiap tahap, lalu satu `result`. Frontend memakai `fetch` + stream (bukan `EventSource`) karena butuh header `Authorization`. |

### 5.1 Tiga fase RAG

Ini yang dijalankan `_recommendation_pipeline_events`. Analoginya: perpustakaan (filter koleksi) → mesin pencari (cari yang relevan) → editor senior (pilih 0–3 dan tulis alasan).

```mermaid
flowchart TD
  A[Body: preferences + attributes] --> B{Pill ada di PILL_MAPPING?}
  B -->|tidak| E400[400 preferensi tidak dikenali]
  B -->|ya| C[Exclude toko thumbs-down user]
  C --> D[Fase 1: load profil + review Cofind]
  D --> F[Fase 2: hybrid retrieval BM25 + embedding]
  F --> G{Ada kandidat?}
  G -->|tidak| Empty[200 daftar kosong + pesan tidak jelas]
  G -->|ya| H[Fase 3: urutan skor RRF, pool 5 teratas]
  H --> I[Summary LLM + Claim Verifier per batch]
  I --> J[Response Curation: 1 sampai 3 toko lolos]
  J --> K[JSON rekomendasi]
```

#### Fase 1 — Hard filter

Fungsi: `_build_profiles_for_recommendation`, `_load_all_place_ids`.

Yang terjadi:

1. Ambil semua `place_id` dari tabel `coffee_shops`.
2. Buang toko yang user tandai **Tidak relevan** untuk set pill yang sama (`get_not_helpful_place_ids`).
3. Batch-load baris toko + ulasan Cofind (bukan scraping Google sebagai bukti peringkat).
4. Toko tanpa minimal 1 review Cofind (`REVIEW_BASED_MIN_REVIEWS = 1`) tidak masuk ranking.
5. Lampirkan sinyal komunitas (vote, top pros) dan ringkasan fasilitas dari `facilities.json` — untuk **tampilan/prompt**, bukan sebagai pengganti bukti ulasan.

**Bahasa mudah:** Kalau belum ada yang nulis ulasan di Cofind, toko itu tidak ikut lomba. Rating Google boleh tampil di kartu, tapi tidak jadi alasan utama “kenapa direkomendasikan”.

#### Fase 2 — Hybrid retrieval

Dipanggil: `retrieve_top_k(...)` dari `hybrid_retrieval.py`.

Query **dibangun dari kamus pill**, bukan dari kalimat bebas user:

- **BM25 (sparse):** token dari label + `review_keywords` di `PILL_MAPPING`. Cocok untuk kata yang memang muncul (“colokan”, “wfc”, “rapat”).
- **Embedding (dense):** kalimat intent dari label (“cocok untuk kerja, wifi kencang”). Cocok untuk parafrase (“ngerjain skripsi di sini nyaman”).
- **Kualitas toko:** porsi kecil dari rating / Overall Experience.

Penting: pill aktivitas dan pill fasilitas masing-masing punya daftar peringkat leksikal sendiri yang ikut digabung di RRF (bukan penyaring). Pengecekan “apakah toko benar-benar punya bukti” dilakukan di Fase 3 (Response Curation).

Default pool ke LLM: **7 toko** (`COFIND_RETRIEVAL_TOP_K`).

Progress UI tahap ini berlabel *“Mencari tempat yang relevan”* (`scoring`).

#### Fase 3 — Response Curation

Dipanggil: `run_batched_curation(...)` di `response_curation.py` (tanpa reranker; urutan = skor RRF).

Kandidat teratas (`COFIND_CURATION_POOL`, default 5) diproses bertahap:

1. **Precheck leksikal** (`_prepare_curation_candidate`): membangun kutipan tampilan dan membuang toko yang kutipannya menolak aktivitas yang diminta, sebelum ada panggilan LLM.
2. **Ringkasan LLM** per toko (`_generate_llm_review_summary`).
3. **Claim Verifier** (`claim_verifier.py`): kalimat yang tidak didukung kutipan ulasan dibuang, atau dipangkas bila hanya sebagian yang didukung.
4. **Seleksi** (`curate_entries`): toko lolos bila ringkasan akhir masih ada dan kutipan yang selamat mendukung kebutuhan (aktivitas, fasilitas, atau cukup kutipan bukti untuk teks bebas umum).
5. Bila kurang dari 3 toko lolos, batch berikutnya mengisi kekurangan dari pool.

Hasil akhir **1 sampai 3** toko — sistem **tidak memaksa** mengisi 3 slot. Toko yang disaring dan alasannya ada di `llm_pipeline.curation`.

Kalau LLM mati / gagal: ringkasan deterministik dari kutipan dipakai, kecuali `COFIND_DEV_LLM_STRICT=true` (lalu error 503 / RuntimeError).

#### Ringkasan untuk modal

`_generate_llm_review_summary` menulis paragraf per toko. **Tidak di-cache:** kombinasi pill berbeda harus menghasilkan teks berbeda. Jika LLM gagal parse, `_build_review_summary_deterministic` menyusun paragraf dari kutipan yang sudah ada.

Toko tanpa `modal_display_quotes` dibuang dari output.

### 5.2 Progress bar (SSE)

Tahap yang dikirim ke frontend:

| `stage` | Persen | Label di UI |
|---|---|---|
| `start` | 6 | Memahami konteks Anda |
| `profiles` | 22 | Mengumpulkan ulasan pengunjung |
| `scoring` | 48 | Mencari tempat yang relevan |
| `rerank` | 72 | Memilih yang paling cocok |
| `summary` | 88 | Menyusun rekomendasi untuk Anda |
| `done` | 100 | Rekomendasi siap |

Angka persen adalah **perkiraan porsi waktu**, bukan stopwatch akurat. Yang dijamin benar adalah *tahap mana* yang sedang berjalan.

Format SSE:

```
event: progress
data: {"stage":"scoring","percent":48,...}

event: result
data: {"status_code":200,"body":{...}}
```

### 5.3 Isi satu item rekomendasi (yang dikirim ke frontend)

Dirakit di `_build_summary_output_entry`. Intinya:

- identitas toko (`place_id`, nama)
- skor + detail cakupan pill (terbukti / belum)
- paragraf summary
- `supporting_evidence`: kutipan pendukung, caveat, rating, fasilitas
- jumlah review Cofind

Frontend menampilkan ini di modal beranda.

---

## 6. Kamus dan helper di dalam `app.py`

### 6.1 `PILL_MAPPING` — satu-satunya kosakata preferensi

Setiap kunci pill punya dua hal:

| Field | Fungsi |
|---|---|
| `facility_fields` | Petunjuk ke struktur `facilities.json` (wifi, parkir, ramah anak, …). Bukan gerbang lolos/gugur retrieval. |
| `review_keywords` | Istilah yang diharapkan muncul di ulasan. Jadi token BM25 dan frasa acuan makna. |

Dua lapis:

**Lapis 1 — konteks aktivitas** (user pilih satu):

`belajar`, `kerja`, `meeting_sosialisasi`, `keluarga`, `instagrammable`

**Lapis 2 — atribut fasilitas** (`FACILITY_ATTRIBUTE_PILLS`, user pilih sampai tiga):

`ruangan_ac`, `suasana_tenang`, `area_outdoor`, `smoking_area`, `wifi_kencang`, `banyak_colokan_terminal`, `ruang_privat`, `buka_sampai_malam_24_hours`, `musholla`, `parkir_luas`, `toilet_bersih`

Struktur kedua lapis **sengaja sama**, supaya pipeline tidak butuh `if lapis2`. Perbedaan hanya di validasi jumlah dan di gerbang “aktivitas wajib, fasilitas penguat”.

Label tampilan ada di `PILL_LABELS` dan harus selaras dengan `frontend-cofind/src/constants/reviewPills.js`.

**Bahasa mudah:** User tidak mengetik “tempat nyaman nugas”. User menekan tombol yang sudah ada di kamus. Kamus itulah yang diterjemahkan jadi kata pencarian.

### 6.2 Matching kata (bukan substring naif)

Fungsi kunci: `_matches_keyword_phrase`, `_normalize_keyword_phrase`, `_token_matches_keyword_token`.

Teks ulasan dinormalisasi lewat `slang_normalize.py` (`nongki` → `nongkrong`, `wfc` → `work from cafe`). Imbuhan Indonesia (`nya`, `nge`, `ber`, …) boleh menempel, tetapi **bukan** substring bebas: `anak` tidak boleh match di dalam `pontianak`.

Kasus khusus keluarga: `_has_semantic_family_signal` menangkap frasa seperti kebersamaan / orang sayang meski kata “keluarga” tidak tertulis.

### 6.3 Bukti vs caveat (keluhan)

`_quote_is_caveat` memutuskan apakah kutipan boleh jadi bukti kecocokan.

Tiga lapis, dari yang paling murah:

1. Frasa ketidakcocokan eksplisit (`_UNSUITABILITY_PHRASES`): “tidak cocok untuk…”, “kurang disarankan…”.
2. Verdict LLM per klausa, **jika** kutipan itu sudah dinilai pada request ini (`_quote_llm_verdict`).
3. Heuristik jendela token: kata negatif (“berisik”, “lelet”, “kotor”, …) dekat keyword preferensi (`_PREFERENCE_WEAKNESS_TOKEN_WINDOW = 6`).

Kalau caveat: kutipan masuk “catatan dari ulasan”, **bukan** alasan merekomendasikan.

**Catatan jujur untuk belajar kode:** helper `_set_clause_verdicts` dan `_candidate_quotes_for_sentiment` sudah ada, dan cache klausa di-flush di `finally` pipeline. Namun **pipeline RAG saat ini tidak mengisi verdict LLM per klausa** sebelum rerank. Lapis 2 di atas jarang terpakai; yang aktif sehari-hari adalah frasa + heuristik jendela, plus caveat yang diekstrak LLM di Fase 3 (`caveat_quote`).

### 6.4 Kutipan untuk modal

Setelah rerank, `_apply_llm_extracted_quotes` mengisi `modal_display_quotes` dengan mengutamakan ulasan **aktivitas** (bukan hanya “wifi kencang” padahal user pilih aktivitas belajar). `_collect_modal_quote_groups` memisahkan supporting vs caveat untuk UI.

`_attach_pill_coverage` menandai pill mana yang benar-benar terbukti di kutipan yang dikirim ke layar (`compute_pill_coverage` di `hybrid_retrieval.py`).

### 6.5 Fungsi scoring lama yang masih di file

Anda akan bertemu `_score_shop_by_user_reviews` (bobot 70% BM25 + 20% Overall Experience + 10% rating) dan `_build_review_based_evidence`.

**Pipeline hidup tidak memanggil fungsi itu.** Fase 2 sekarang sepenuhnya di `hybrid_retrieval.retrieve_top_k` (bobot default 45% BM25 + 45% dense + 10% kualitas).

Kenapa masih ada? Sisa jalur sebelumnya; masih berguna sebagai referensi rumus dan sebagai sumber helper yang *dipakai* (keyword match, caveat, sample quotes). Kalau Anda debug ranking hari ini, jangan mengira angka 70/20/10 itu yang menentukan urutan kandidat.

Demikian juga `_seed_search_keywords`: didefinisikan, tidak dipanggil pipeline RAG. Query token sekarang datang dari retrieval.

### 6.6 Profil toko

`_profile_from_shop_and_reviews` merangkai satu objek:

- nama, `place_id`, daftar review
- rata-rata rating user + kategori (makanan / layanan / suasana)
- `facilities_tab` (teks dari JSON fasilitas)
- `google_rating` sebagai data tampilan
- `community_signals` (vote + top pros)

`_quality_score_for_profile` memberi sinyal kualitas kecil untuk hybrid retrieval, bukan bukti konteks aktivitas.

### 6.7 JSON dari LLM yang sering rusak

Model kadang mengirim markdown ` ```json ` atau koma berlebih. `_extract_json_candidate` mengambil blok `[...]` / `{...}`. `_parse_llm_json_with_repair` mencoba `json.loads`, lalu library `json_repair`, lalu minta LLM memperbaiki sampai dua kali.

Tanpa langkah ini Fase 3 dan summary mudah gagal parse.

### 6.8 Tanpa personalisasi

Rekomendasi tidak memakai histori user (ulasan, favorit, vote) dalam bentuk apa pun: hasilnya hanya bergantung pada pill/teks kueri dan data toko. Dua user dengan kueri yang sama mendapat hasil yang sama.

---

## 7. Endpoint yang masih didefinisikan di `app.py`

Semua (kecuali `/health`) di belakang `require_authenticated_user()`.

### 7.1 Rekomendasi

`POST /api/recommend-by-preferences`  
`POST /api/recommend-by-preferences/stream`

Body JSON: `preferences`, `attributes` (lihat §5).  
Sukses: `status: success`, daftar `recommendations` 0–3 item, plus telemetry `llm_pipeline`.  
Tidak ketemu kandidat: tetap **200**, `recommendations: []`, pesan `_MANUAL_UNCLEAR_MESSAGE` (bukan 404).

### 7.2 Feedback rekomendasi

`POST /api/recommend-by-preferences/feedback`  
Body: `place_id`, `preferences`, `vote` (`helpful` | `not_helpful`), opsional `reason`, `rank_position`, `score`.

`GET /api/recommend-by-preferences/feedback`  
Query: `preferences`, opsional `place_ids`. Mengembalikan peta vote user untuk set pill itu.

`GET /api/recommend-by-preferences/feedback/summary`  
Ringkasan evaluasi (jumlah helpful vs not_helpful). Dipakai tooling/admin.

Efek ke pipeline: vote `not_helpful` membuat toko itu **tidak muncul lagi** untuk kombinasi pill yang sama (Fase 1 exclude).

### 7.3 Saran pill baru

`POST /api/preference-suggestions`  
Body: `label`, opsional `description`. Admin yang meninjau lewat blueprint admin.

### 7.4 Status LLM

`GET /api/llm/status`  
Tidak memanggil model. Hanya cek konfigurasi: backend, flag pipeline, gerbang semantik, clause sentiment.

### 7.5 Health

`GET /health`  
Cek LLM, Redis, ping worker Celery. Kode **503** jika LLM tidak tersedia (meski Flask sendiri hidup). Dipakai platform hosting / probe.

---

## 8. Cache, flag, dan log

### 8.1 Cache

Tidak ada cache penilaian rerank lagi (reranker dihapus). Cache yang masih ada: vektor embedding (Redis / `cache/semantic_embeddings.json`). Paragraf summary **tidak** di-cache supaya teks mengikuti pill yang dipilih.

### 8.2 Flag yang sering disentuh di `app.py`

| Variabel | Default | Arti |
|---|---|---|
| `COFIND_DEV_LLM_STRICT` | false | Jika true, LLM wajib hidup; ringkasan gagal = error, bukan fallback deterministik. |
| `COFIND_MODAL_QUOTE_LLM` | false | Ringkasan kutipan modal: default deterministik. |
| `COFIND_RECOMMEND_VERBOSE` | false | Log lebih ramai. |
| `COFIND_SEMANTIC_PRELOAD` | false | Load model embedding di thread saat startup. |
| `CORS_ORIGINS` | Vercel + localhost Vite | Daftar origin yang diizinkan. |
| `FLASK_RUN_PORT` / `PORT` | 5000 | Port `python app.py`. |

Flag retrieval/curation yang dibaca modul lain (tetap relevan karena dipanggil dari sini): `COFIND_RRF_K`, `COFIND_RETRIEVAL_TOP_K`, `COFIND_CURATION_POOL`, `COFIND_CLAIM_VERIFIER`, `COFIND_LLM_GROUNDING_CHECK`, `COFIND_SEMANTIC_THRESHOLD`. Detail angka ada di `docs/kalibrasi-parameter.md`.

### 8.3 Logging

Logger yang dipakai file ini: `startup`, `api`, `recommend`, `metric`, `cache` (anak dari `cofind`).

- `LOG_RECOMMEND.info` — langkah fase (aman di produksi)
- `LOG_RECOMMEND.debug` — detail per toko
- `LOG_METRIC.info` — durasi `profile_load_ms`, `hybrid_retrieval_ms`, `rerank_ms`, `llm_summary_ms`

Set `COFIND_LOG_LEVEL_RECOMMEND=DEBUG` jika sedang menelusuri kenapa toko tertentu lolos/gugur.

Di `finally` pipeline: reset budget embedding, flush cache vektor & clause sentiment ke disk. Kegagalan flush **tidak** menggagalkan response yang sudah selesai.

---

## 9. Modul yang diimpor `app.py` — lanjut belajar ke mana

`app.py` adalah orkestrator. Pekerjaan berat ada di file tetangga:

| File | Diminta `app.py` untuk |
|---|---|
| `api/` | HTTP non-rekomendasi |
| `hybrid_retrieval.py` | Fase 2: BM25 + dense + gerbang aktivitas |
| `llm_recommender.py` | Grounding kutipan, konteks aktivitas untuk prompt |
| `response_curation.py` | Fase 3: seleksi 1–3 toko berbasis bukti (bertahap dari pool RRF) |
| `claim_verifier.py` | Membuang klaim ringkasan yang tidak didukung kutipan |
| `llm_backend.py` | Panggilan chat completion ke Hugging Face |
| `semantic_match.py` | Embedding, budget encode, gerbang makna |
| `bm25_utils.py` | Indeks dan skor BM25 |
| `slang_normalize.py` | Normalisasi slang sebelum match |
| `review_utils.py` | Ambil review batch untuk ranking |
| `facilities_store.py` | Baca `frontend-cofind/src/data/facilities.json` |
| `vote_utils.py` / `pros_cons_utils.py` | Sinyal komunitas pada profil |
| `recommendation_feedback_utils.py` | Thumbs up/down + exclude |
| `preference_suggestion_utils.py` | Saran pill dari user |
| `auth_guards.py` | Wajib login |
| `db_backend.py` | Koneksi Postgres |
| `cache_paths.py` | Folder `cache/` |
| `llm_clause_sentiment.py` | Konfigurasi + flush cache klausa (verifikasi per-klausa belum ter-wire ke pipeline) |

Alur belajar yang disarankan setelah dokumen ini:

1. `PILL_MAPPING` di `app.py` (hapal lapis 1 vs lapis 2)
2. `_recommendation_pipeline_events` dari atas ke bawah
3. `retrieve_top_k` di `hybrid_retrieval.py`
4. `run_batched_curation` di `response_curation.py`
5. `_generate_llm_review_summary` + `verify_summary` (`claim_verifier.py`)

---

## 10. Checklist pemahaman

Anda paham `app.py` jika bisa menjawab ini tanpa membuka Google:

1. Mengapa rekomendasi tidak menerima teks bebas?
2. Apa beda Fase 1, 2, dan 3?
3. Mengapa hasil bisa **nol toko**, bukan selalu tiga?
4. Apa peran LLM, dan apa yang LLM **tidak** boleh lakukan?
5. Mengapa toko dengan wifi bagus bisa tidak muncul saat pill aktivitasnya “belajar”?
6. Endpoint mana yang masih di `app.py` vs sudah di `api/`?
7. Mengapa kandidat ke-4 dan ke-5 ikut diproses padahal hasil maksimal 3?

Jawaban singkat:

1. Supaya query terkontrol dan aman; kamusnya `PILL_MAPPING`.
2. Filter data → cari kandidat dari ulasan (RRF) → ringkasan LLM → Claim Verifier → Response Curation.
3. Response Curation hanya meloloskan toko berbukti; tidak ada padding.
4. Membuat ringkasan; tidak mengurutkan dan tidak boleh mengarang kafe atau kutipan.
5. Pill aktivitas butuh kutipan yang mendukung aktivitas; fasilitas saja tidak cukup untuk lolos kecuali itu yang diminta.
6. Rekomendasi/feedback/health di `app.py`; CRUD di blueprint.
7. Supaya jumlah hasil 1–3 tetap terisi bila ada toko yang gugur di curation.

---

## 11. Menjalankan lokal

```bash
# dari root repo, setelah .env terisi (DATABASE_URL, HF_API_TOKEN, …)
python app.py
```

Port default 5000. Frontend Vite biasanya di 5173 dan sudah masuk daftar CORS.

Untuk melihat tahap pipeline di log:

```bash
set COFIND_LOG_LEVEL_RECOMMEND=DEBUG
python app.py
```

(Windows PowerShell: `$env:COFIND_LOG_LEVEL_RECOMMEND="DEBUG"`.)

---

*Dokumen ini mengikuti kode `app.py` saat ditulis. Jika pipeline berubah, utamakan docstring `_recommendation_pipeline_events` dan `hybrid_retrieval.py` sebagai sumber kebenaran ranking.*
