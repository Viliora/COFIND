# Pipeline rekomendasi Cofind

Dokumen ini menjelaskan alur rekomendasi produksi setelah penyederhanaan untuk skripsi: **Query Intent Classifier → retrieval sparse/dense/hybrid (RRF) → bukti kutipan → Evidence Verifier → cross-encoder rerank → summary LLM**. Metadata fasilitas dan LLM rerank **tidak** lagi memengaruhi ranking.

## Ringkasan arsitektur

1. **Input:** pill **atau** free text (saling eksklusif di UI dan API).
2. **Free text:** `extract_search_intent` → `keywords` + `dense_query` → hybrid retrieval.
3. **Query Intent Classifier** (`query_intent_classifier.py`, deterministik, < 5 ms): memilih strategi penelusuran per kueri.
   - `sparse` (BM25 saja): kueri kaku/pasti, yaitu fasilitas, jam buka, nama toko, atau lokasi nyata tanpa ekspektasi suasana.
   - `hybrid` (BM25 + dense → RRF): ada ekspektasi suasana/aktivitas, termasuk tempat nyata + suasana, dan kasus ragu.
   - `dense` (embedding saja): kueri tanpa jangkar leksikal (token BM25 kosong).
   - Lajur tunggal dengan kandidat < `COFIND_INTENT_MIN_CANDIDATES` otomatis dilengkapi lajur lain (fallback hybrid).
4. **Fase 2:** retrieval sesuai strategi → **RRF**; jalur pill aktivitas menambah daftar leksikal aktivitas.
5. **Fase 2b: Evidence Verifier** (`evidence_verifier.py`): relevansi kutipan memakai cosine embedding (kebutuhan, kutipan) dari model + cache gerbang makna (opsional cross-encoder lewat `COFIND_EVIDENCE_RELEVANCE`); polaritas memakai aturan leksikal (`pill_aspect_sentiment`, `review_weakness`) → supporting / caveat / irrelevant. Berlaku untuk pill dan teks bebas; tanpa LLM dan tanpa tabel offline. Menggantikan ABSA IndoBERT per klausa.
6. **Fase 3:** **`ce_rerank_candidates`** (Jina cross-encoder), blend dengan skor hybrid.
7. **Pasca-ranking:** summary/modal LLM (`llm_recommender.py`) dengan grounding kutipan; **bukan** rerank LLM.

Orkestrasi utama: [`recommendation/pipeline.py`](recommendation/pipeline.py) (re-export dari [`app.py`](app.py)).

## Modul utama

| Lapisan | File |
|---------|------|
| UI pill ⇌ keyword | `frontend-cofind/src/pages/ShopList.jsx` |
| HTTP + SSE | `app.py` → `_recommendation_pipeline_events` |
| Intent free text | `free_text_intent.py` |
| Query aneh / PVQR | `free_text_query_handling.py` |
| Query Intent Classifier | `query_intent_classifier.py` |
| Retrieval RRF (sparse/dense/hybrid) | `hybrid_retrieval.py` |
| Bukti & kutipan | `recommendation/evidence.py`, `recommendation/helpers.py` |
| Evidence Verifier Fase 2b | `evidence_verifier.py` |
| Rerank Fase 3 | `cross_encoder_rerank.py`, `rerank_blend.py` |
| Summary LLM | `llm_recommender.py` |

### Env aktif (subset)

| Env | Fungsi |
|-----|--------|
| `COFIND_RRF_K`, `COFIND_RRF_POOL_SIZE`, `COFIND_RETRIEVAL_TOP_K` | Retrieval |
| `COFIND_CROSS_ENCODER`, `COFIND_CE_RERANK*`, `COFIND_CE_RERANK_WEIGHT` | Fase 3 CE |
| `COFIND_QUERY_INTENT_ROUTING`, `COFIND_INTENT_MIN_CANDIDATES` | Query Intent Classifier |
| `COFIND_EVIDENCE_VERIFIER`, `COFIND_EVIDENCE_POOL`, `COFIND_EVIDENCE_RELEVANCE`, `COFIND_EVIDENCE_MIN_SIMILARITY` | Evidence Verifier |
| `COFIND_FREE_TEXT_INTENT` | Intent LLM |
| `COFIND_BM25_BACKEND`, `COFIND_EMBEDDING_MODEL` | Dense + BM25 |

Daftar lengkap: [`.env.example`](../.env.example).

---

## Diagram alur

```mermaid
flowchart TD
  input[Pill atau free_text] --> f1[Fase1 profil ulasan]
  f1 --> qic{Query Intent Classifier}
  qic -->|kaku/pasti| sp[Sparse BM25]
  qic -->|suasana/aktivitas| hy[Hybrid BM25 plus dense RRF]
  qic -->|tanpa jangkar leksikal| de[Dense ANN]
  sp --> ev[Evidence kutipan ulasan]
  hy --> ev
  de --> ev
  ev --> ver[Fase2b Evidence Verifier embedding plus polaritas]
  ver --> ce[Fase3 cross_encoder rerank]
  ce --> out[Summary LLM plus kutipan grounded]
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

Free text: `MAX_FREE_TEXT_CHARS = 100` (validasi di intent/API). Kelas query (`negative_sentiment`, `false_presupposition`, `off_domain`, `standard`) di [`free_text_query_handling.py`](free_text_query_handling.py).

---

## Perbandingan jalur Fase 2

| | Pill | Free text |
|---|------|-----------|
| Entry | `retrieve_top_k` | `retrieve_top_k_by_text` |
| Query | PILL_MAPPING + dense aktivitas | keywords + dense_query (LLM) |
| Ranking | RRF + gerbang aktivitas | RRF |
| Metadata fasilitas | **Tidak** dipakai di ranking/evidence | — |

`metadata_support` / `metadata_gate` di respons API tetap kosong untuk kompatibilitas UI lama.

---

## Evaluasi (skripsi)

| Artefak | Peran |
|---------|--------|
| [`data/eval/eval_queries.json`](../data/eval/eval_queries.json) | Query eval dari calon pengguna (contoh: [`eval_queries.example.json`](../data/eval/eval_queries.example.json)) |
| [`data/eval/relevance_judgments.json`](../data/eval/relevance_judgments.json) | Label relevansi manual 0–3 |
| [`scripts/eval/relevance_metrics.py`](../scripts/eval/relevance_metrics.py) | nDCG@k, Recall@k, MRR@k |
| [`scripts/eval/threshold_tuning.py`](../scripts/eval/threshold_tuning.py) | Grid dev pada env ranking |
| [`scripts/eval/golden_retrieval_snapshot.py`](../scripts/eval/golden_retrieval_snapshot.py) | Snapshot Fase 2 tanpa CE/Evidence Verifier |

Kalibrasi parameter: [`docs/kalibrasi-parameter.md`](kalibrasi-parameter.md).

---

## Tes terkait

- `python -m pytest tests -q -p no:cacheprovider`
- `python -m unittest discover -s tests -p "*_checks.py"`
- `tests/test_llm_recommender.py` — grounding + format konteks (bukan LLM rerank)
- `tests/test_env_example_sync.py` — sinkron `.env.example` ↔ kode
- `free_text_rrf_checks.py` — RRF + intent mock
