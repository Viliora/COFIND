# Cofind

Rekomendasi coffee shop di Pontianak berbasis ulasan. Pengguna memilih *pill* (mis. "kerja/WFC",
"tempat tenang") atau mengetik teks bebas; sistem mencari toko lewat **hybrid retrieval**
(BM25 + embedding Gemini, digabung dengan RRF), lalu LLM menulis ringkasan yang setiap klaimnya
diperiksa terhadap kutipan ulasan.

## Alur metode → folder

| Tahap | Folder | File kunci |
|---|---|---|
| Endpoint | `api/` | `recommendation_routes.py` (`POST /api/recommend-by-preferences`, versi SSE) |
| Orkestrasi pipeline | `recommendation/` | `pipeline.py` (`recommendation_pipeline_events`) |
| Prapemrosesan teks | `preprocessing/` | `normalize.py` (slang + dialek Pontianak), `review_text.py` |
| Pemahaman kueri | `query/` | `orchestrator.py` (vibe, persona, dialek), `intent.py` (intent teks bebas), `guardrails.py`, `edge_cases.py`, `expansion.py`, `pills.py` |
| Fase 1: profil toko | `recommendation/`, `retrieval/` | `profiles._build_profiles_for_recommendation`, `profile_cache.py` |
| Fase 2: sparse | `retrieval/` | `bm25.py` (BM25 per ulasan), `fts.py` (opsi Postgres FTS) |
| Fase 2: dense | `retrieval/` | `dense.py`, `embedding.py` (Gemini), `embedding_store.py` (pgvector) |
| Fase 2: hybrid | `retrieval/` | `hybrid.py` (`retrieve_top_k`, `reciprocal_rank_fusion`, k = 60) |
| Fase 3: bukti | `generation/`, `recommendation/` | `need_evidence.py`, `evidence_verifier.py`, `recommendation/evidence.py` |
| Fase 3: ringkasan | `generation/`, `recommendation/` | `llm.py` (Gemini), `summary.py`, `summary_prompt.py`, `summary_parse.py` |
| Fase 3: cek sitasi | `generation/` | `need_evidence.py` (`check_sentence_citations`) |
| Fase 3: kurasi respons | `generation/`, `recommendation/` | `curation.py`, `recommendation/response.py` |

## Peta folder

```
app.py, tasks.py, celery_app.py   titik masuk (Flask, tugas Celery)
api/              endpoint Flask per area (rekomendasi, toko, ulasan, akun, admin)
recommendation/   orkestrasi pipeline rekomendasi
  pipeline.py       alur Fase 1-3 (generator event SSE)
  config.py, text.py, llm_io.py              dasar: flag env, utilitas teks, panggilan LLM
  profiles.py                                Fase 1: profil toko
  quotes.py, evidence.py                     Fase 2: kutipan dan bukti per toko
  summary_prompt.py, summary_parse.py, summary.py   Fase 3: ringkasan LLM
  response.py                                Fase 3: rakit respons, kurasi, progress
preprocessing/    normalisasi teks
query/            pemahaman kueri dan leksikon pill
retrieval/        BM25, embedding, hybrid RRF
generation/       LLM, bukti, verifikasi klaim, kurasi
features/         fitur aplikasi: akun, favorit, vote, ulasan, fasilitas, katalog
ingest/           pengambilan data: Google Places API, scraper Google Maps, SearchApi/SerpApi
core/             infrastruktur: env, logging, DB, Redis, cache vektor, telemetri
scripts/
  ingest/         menjalankan pengambilan data
  ops/            backfill, migrasi, refresh
  eval/           evaluasi Bab 4 (relevansi, ablation, RAGAS, kesepakatan juri)
  demo_bab4/      mencetak tiap tahap metode per subbab Bab 4
tests/            tes per tahap metode: preprocessing/, query/, retrieval/, generation/,
                  evaluation/, app/ (lihat tests/README.md)
data/             leksikon, kamus slang, label relevansi, hasil evaluasi
docs/             dokumentasi teknis (arsitektur, runbook, kalibrasi, evaluasi)
frontend-cofind/  React + Vite
```

## Peta folder frontend

Setiap halaman besar hanya *merakit*: state dan pemanggilan API ada di hook, tampilan
dipecah per bagian halaman.

```
frontend-cofind/src/
  App.jsx                 routing (beranda, detail, favorit, rencana kunjungan, profil, admin)
  pages/
    ShopList.jsx          Beranda: katalog + panel preferensi rekomendasi
    home/
      catalog.js            fungsi murni: urutan, Featured, Top Rated, statistik, radius
      useCatalog.js         muat katalog (cache lokal lalu API)
      useUserLocation.js    geolokasi + persetujuan lokasi
      useRecommendationFlow.js   pill/kata kunci -> OK -> stream rekomendasi -> modal
      sections/, modals/    blok tampilan Beranda
    ShopDetail.jsx        detail coffee shop
    detail/
      normalizeShop.js      fungsi murni: payload backend -> objek shop
      useShopDetail.js, useSavedToggles.js, useShopRatings.js, useNotification.js
      sections/, modals/
    Admin.jsx             panel admin
    admin/                hook per area (dashboard, user, toko, ulasan) + sections/, modals/
  components/             komponen bersama (kartu toko, peta, modal rekomendasi, ui/, admin/)
  services/               klien API: auth, admin, stream SSE rekomendasi, cache katalog
  context/                AuthContext (sesi login)
  constants/, config/, utils/   pill, label fasilitas, alamat API, utilitas tampilan
```

## Menjalankan

**Prasyarat:** Python 3.13, Node 22, database PostgreSQL 17 dengan ekstensi pgvector
(dipakai lewat Supabase), dan kunci API Google AI Studio (Gemini). Redis hanya perlu bila
embedding ulasan baru diproses di latar belakang (`COFIND_EMBEDDING_ASYNC=true`).

**Env minimal backend** (`.env`, contoh lengkap di `.env.example`):

| Variabel | Isi |
|---|---|
| `DATABASE_URL` | connection string Postgres/Supabase |
| `GEMINI_API_KEY` | kunci Google AI Studio |
| `CORS_ORIGINS` | alamat frontend yang diizinkan (bawaan sudah mencakup `localhost:5173`) |

Frontend membaca `VITE_API_BASE` dari `frontend-cofind/.env` bila backend tidak di
`localhost:5000` (lihat `frontend-cofind/.env.example`).

**Database baru:** jalankan [`scripts/ops/schema.sql`](scripts/ops/schema.sql) di database kosong.
File bernomor di `scripts/ops/migrations/` adalah riwayat perubahan, bukan langkah setup.

```powershell
pip install -r requirements.txt
copy .env.example .env      # isi kredensial; jangan commit .env
python app.py               # backend di http://localhost:5000

# opsional, hanya bila COFIND_EMBEDDING_ASYNC=true (di Windows pakai --pool=solo)
celery -A celery_app.celery_app worker --loglevel=info --pool=solo

cd frontend-cofind
npm install
npm run dev                 # frontend di http://localhost:5173
```

Modul pengambilan data dijalankan sebagai modul, mis. `python -m ingest.sync_places --limit 10`.
Langkah operasional lengkap ada di [`docs/runbook-operasional.md`](docs/runbook-operasional.md);
daftar env produksi di [`docs/checklist-env-produksi.md`](docs/checklist-env-produksi.md);
skenario uji manual di [`docs/pengujian-blackbox.md`](docs/pengujian-blackbox.md).

## Tes

```powershell
pip install -r requirements-dev.txt
python -m pytest tests/ -q                 # tes per tahap metode (tests/README.md)

cd frontend-cofind
npm run build
npx vitest run                             # termasuk snapshot halaman Admin, Beranda, Detail
```

## Dokumen

- [`PANDUAN_APP_PY.md`](PANDUAN_APP_PY.md): penjelasan alur dari request sampai respons
- [`docs/arsitektur-rag.md`](docs/arsitektur-rag.md): pemetaan komponen ke taksonomi RAG Huang & Huang (2026), status dasar tiap aturan, dan arah pengembangan
- [`docs/recommendation-pipeline.md`](docs/recommendation-pipeline.md): pipeline rekomendasi (Fase 1–3, RRF, bukti per kebutuhan)
- [`docs/infrastruktur-data.md`](docs/infrastruktur-data.md): cache, vektor pgvector, dan sparse FTS
- [`docs/data-korpus.md`](docs/data-korpus.md): pemilihan toko dan distribusi ulasan
- [`docs/evaluasi-rag-dan-batasan.md`](docs/evaluasi-rag-dan-batasan.md): rancangan evaluasi, batasan, dan landasan akademik
- [`docs/kalibrasi-parameter.md`](docs/kalibrasi-parameter.md): dasar nilai parameter
- [`scripts/eval/README.md`](scripts/eval/README.md): cara mereproduksi angka evaluasi
