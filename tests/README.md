# Tes backend

Tes dikelompokkan per tahap metode rekomendasi. Semua berjalan tanpa API berbayar
(LLM dan embedding dipalsukan); sebagian tes `retrieval/` dan `app/` membaca DB bila
`DATABASE_URL` tersedia, tetapi tidak menulis.

```bash
.venv/Scripts/python.exe -m pytest tests/ -q -p no:cacheprovider        # semua
.venv/Scripts/python.exe -m pytest tests/retrieval -q -p no:cacheprovider   # satu tahap
```

| Folder | Tahap metode | Isi utama |
|---|---|---|
| `preprocessing/` | Normalisasi teks | slang + dialek Melayu Pontianak, normalisasi teks ulasan |
| `query/` | Pemahaman kueri | guardrail teks bebas, orchestrator, early-exit pipeline, pill → teks retrieval, batas pill |
| `retrieval/` | Retrieval hybrid | BM25 level ulasan, dense (agregasi top-k, chunk, klausa), RRF + lajur, FTS, cache profil/probe |
| `generation/` | Generasi jawaban | need-evidence, claim/evidence verifier, kurasi 1–3 toko, span bukti ringkasan, kutipan |
| `evaluation/` | Evaluasi Bab 4 | toko aktif, need gold, RAGAS, skema `eval_queries.json` |
| `app/` | Aplikasi | karakterisasi API (route, guard admin, JSON/SSE), wiring modul rekomendasi |

`conftest.py` menaruh root repo di `sys.path` dan mengabaikan tuning `COFIND_*` dari `.env`
lokal agar hasil tes sama di semua mesin.

Jaring pengaman tambahan untuk refactor: `scripts/eval/check_golden.py --full`
(golden snapshot retrieval + pipeline).
