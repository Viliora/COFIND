# Skrip evaluasi (Bab 4)

Setiap skrip di sini menghasilkan angka yang dikutip di Bab 4 atau menjadi jaring pengaman
refactor. Data masukan dan hasil ada di [`data/eval/`](../../data/eval/). Jalankan dari root repo.

| Skrip | Menghasilkan | Dikutip di |
|---|---|---|
| `relevance_metrics.py` | nDCG@k, Recall@k, MRR@k terhadap label relevansi | Bab 4.9 |
| `dense_vs_hybrid_ablation.py` | BM25 vs dense vs hybrid (`dense_vs_hybrid_ablation_12shops.json`) | Bab 4.9 |
| `dense_aggregate_ablation.py` | Ablation agregasi skor dense (`dense_aggregate_ablation.json`) | Tabel 4.19a |
| `embedding_granularity_experiment.py` | Satuan embedding ulasan vs kalimat vs klausa, lajur dense saja (`embedding_granularity_experiment.json`) | Bab 4 |
| `need_coverage_eval.py` | Akurasi verdict per kebutuhan (`need_gold.json`) | Bab 4.5 |
| `export_ragas_dataset.py`, `ragas_eval.py` | Faithfulness dan Response Relevancy (RAGAS) | `docs/evaluasi-rag-dan-batasan.md` |
| `judge_human_agreement.py` | Kesepakatan penilai LLM dengan manusia | `docs/evaluasi-rag-dan-batasan.md` |
| `check_golden.py` | Perbandingan perilaku sekarang vs snapshot (jaring pengaman) | `tests/README.md` |

Pembantu: `active_shops.py` (toko aktif), `eval_queries_io.py` (muat `eval_queries.json`),
`activity_gate_ablation.py` (pustaka bersama kedua ablation; juga bisa dijalankan sendiri),
`build_need_gold_sheet.py` (pemuat korpus dan gold untuk `need_coverage_eval.py`),
`ragas_dataset.py` dan `ragas_gemini.py` (RAGAS), `golden_retrieval_snapshot.py`,
`golden_pipeline_snapshot.py`, `compare_golden_snapshots.py` (dipanggil `check_golden.py`).

## Perintah

```powershell
# Peringkat: nDCG / Recall / MRR
python scripts/eval/relevance_metrics.py --judgments data/eval/relevance_judgments_manual.json --run-retrieval

# Ablation
python scripts/eval/dense_vs_hybrid_ablation.py --k 7 30
python scripts/eval/dense_aggregate_ablation.py
python scripts/eval/embedding_granularity_experiment.py

# Cakupan kebutuhan (verdict LLM di-cache di data/eval/need_llm_cache.json)
python scripts/eval/need_coverage_eval.py --with-llm --verified-only

# Jaring pengaman refactor
python scripts/eval/check_golden.py --full
```

## RAGAS

Versi **0.4.3**, penilai Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL` atau `COFIND_RAGAS_GEMINI_MODEL`).
Dependensi hanya di [`requirements-dev.txt`](../../requirements-dev.txt); tidak memengaruhi deploy.

```powershell
pip install -r requirements-dev.txt

# Smoke test pada dataset sintetis (default)
python scripts/eval/ragas_eval.py --use-ragas

# Export dari kueri uji (DB + pipeline), lalu nilai
python scripts/eval/export_ragas_dataset.py --dry-run
python scripts/eval/export_ragas_dataset.py --limit 18
python scripts/eval/ragas_eval.py --dataset data/eval/ragas_cases.jsonl --use-ragas
```

Hasil yang dikutip skripsi: `data/eval/ragas_report_faithfulness_10q.json` (10 kueri,
set kueri `ragas_faithfulness_10q.json`). Filter baris dengan `export_error` atau `response`
kosong sebelum interpretasi.

| Kolom dataset | Keterangan |
|---|---|
| `user_input` / `question` | Kebutuhan pengguna |
| `contexts` / `retrieved_contexts` | Kutipan ulasan yang dilihat verifier |
| `response` / `answer` | Keluaran yang tampil ke pengguna |
| `ground_truth` / `reference` | Referensi naratif (hanya metrik context precision/recall) |

Skor RAGAS Faithfulness adalah penilai LLM; bandingkan dengan pemeriksaan sitasi deterministik
(`generation/need_evidence.check_sentence_citations`), jangan anggap definisinya identik.

## Label dan data

Label relevansi manual (169 pasangan) dan set gold kebutuhan sudah final di `data/eval/`.
Skrip pembuat label relevansi dan lembar validasi tidak dipertahankan; riwayatnya ada di tag
`skripsi-bab4` dan di git history.
