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
| Pemahaman kueri | `query/` | `intent.py` (intent teks bebas), `guardrails.py`, `edge_cases.py`, `expansion.py`, `pills.py` |
| Fase 1: profil toko | `recommendation/`, `retrieval/` | `profiles._build_profiles_for_recommendation`, `profile_cache.py` |
| Fase 2: sparse | `retrieval/` | `bm25.py` (BM25 per ulasan), `fts.py` (opsi Postgres FTS) |
| Fase 2: dense | `retrieval/` | `dense.py`, `embedding.py` (Gemini), `embedding_store.py` (pgvector) |
| Fase 2: hybrid | `retrieval/` | `hybrid.py` (`retrieve_top_k`, `reciprocal_rank_fusion`, k = 60) |
| Fase 3: bukti | `generation/`, `recommendation/` | `need_evidence.py`, `evidence_verifier.py`, `recommendation/evidence.py` |
| Fase 3: ringkasan | `generation/`, `recommendation/` | `llm.py` (Gemini/HF), `summary.py`, `summary_prompt.py`, `summary_parse.py` |
| Fase 3: verifikasi klaim | `generation/` | `claim_verifier.py` (`verify_summary`) |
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
tests/            tes unit + karakterisasi API
data/             leksikon, kamus slang, label relevansi, hasil evaluasi
docs/             dokumentasi teknis (arsitektur, runbook, kalibrasi, Bab 4)
frontend-cofind/  React + Vite
```

Nama file sebelum refactor (yang dikutip di laporan) dipetakan ke lokasi baru di
[`docs/refactor/peta-nama-file.md`](docs/refactor/peta-nama-file.md).

## Menjalankan

```powershell
pip install -r requirements.txt
copy .env.example .env      # isi kredensial; jangan commit .env
python app.py               # backend di http://localhost:5000

cd frontend-cofind
npm install
npm run dev                 # frontend di http://localhost:5173
```

Modul pengambilan data dijalankan sebagai modul, mis. `python -m ingest.sync_places --limit 10`.
Langkah operasional lengkap ada di [`docs/runbook-operasional.md`](docs/runbook-operasional.md).

## Tes

```powershell
pip install -r requirements-dev.txt
python -m pytest tests/ -q                 # tes unit + karakterisasi
python scripts/eval/check_golden.py        # peringkat retrieval sama dengan baseline
python scripts/eval/check_golden.py --full # + respons pipeline penuh (LLM di-stub)

cd frontend-cofind
npm run build
npx vitest run
```

## Dokumen

- [`PANDUAN_APP_PY.md`](PANDUAN_APP_PY.md): penjelasan alur dari request sampai respons
- [`docs/arsitektur-rekomendasi.md`](docs/arsitektur-rekomendasi.md): arsitektur pipeline
- [`docs/BAB-4-hasil-dan-implementasi.md`](docs/BAB-4-hasil-dan-implementasi.md): hasil dan implementasi
- [`docs/kalibrasi-parameter.md`](docs/kalibrasi-parameter.md): dasar nilai parameter
- [`scripts/eval/README.md`](scripts/eval/README.md): cara mereproduksi angka evaluasi
