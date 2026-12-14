# Arsitektur RAG Cofind menurut Huang & Huang (2026)

Dokumen ini memetakan setiap komponen Cofind ke taksonomi RAG dari survei Huang & Huang (2026).
Isinya: dasar setiap aturan, temuan audit 14 Desember 2026 (bagian yang ambigu, aturan tanpa dasar, dan
keluaran yang tidak konsisten), serta arah pengembangan. Rincian alur ada di
[recommendation-pipeline.md](recommendation-pipeline.md), nilai parameter di
[kalibrasi-parameter.md](kalibrasi-parameter.md), dan desain evaluasi di
[evaluasi-rag-dan-batasan.md](evaluasi-rag-dan-batasan.md).

**Rujukan utama**

> Huang, Y., & Huang, J. X. (2026). A Survey on Retrieval-Augmented Text Generation for Large Language
> Models. *ACM Computing Surveys*, 58(12), Article 300, 1–38. https://doi.org/10.1145/3805774

Rujuk versi terbit ini, bukan preprint arXiv 2404.10981. Isi keduanya berbeda: tabel hasil RRF MIRAGE
dan kalimat tentang hybrid sparse + dense di bagian tantangan tidak ada di versi terbit.

---

## 1. Kerangka rujukan

Survei membagi RAG menjadi empat fase dari sudut pandang retrieval (§2.2, hal. 5; Gambar 3):

| Fase | Sub-tahap | Inti menurut survei | Bagian |
|---|---|---|---|
| Pre-Retrieval | Indexing, Data Modification | Granularitas indeks sesuai tugas; membuang informasi tidak relevan atau redundan, memperkaya data | §2.2.1 hal. 5; §3 hal. 6–9 |
| Retrieval | Query Manipulation, Search & Ranking | Reformulasi, ekspansi, dan normalisasi kueri; pencarian dan peringkat awal | §2.2.2 hal. 5–6; §4 hal. 9–14 |
| Post-Retrieval | Re-Ranking, Filtering | Menilai ulang urutan; membuang dokumen di bawah standar relevansi, misalnya dengan ambang skor minimum | §2.2.3 hal. 6; §5 hal. 14–18 |
| Generation | Enhancing, Customization | Menggabungkan bukti dengan kueri disertai verifikasi akurasi; menyesuaikan keluaran dengan bukti dan preferensi pengguna | §2.2.4 hal. 6; §6 hal. 18–20 |

Bagian pendukung: strategi retrieval (§4.3, Tabel 1, hal. 12–13), kerangka evaluasi (§7, Tabel 2,
hal. 21), dan tantangan (§8, hal. 22–28).

Setiap aturan atau angka yang memengaruhi hasil diberi status:

| Status | Arti | Yang harus ada |
|---|---|---|
| **L** | Mekanisme atau nilai diambil dari paper | Sitasi paper |
| **E** | Nilai dipilih lewat eksperimen sendiri | Artefak di `data/eval/` dan korpus yang dipakai |
| **R** | Keputusan rekayasa: biaya, latensi, tampilan | Alasan singkat; bukan klaim kualitas |
| **T** | Memengaruhi hasil, tetapi belum punya dasar L atau E | Dikalibrasi, disederhanakan, atau ditulis sebagai keterbatasan |

Survei biasanya hanya membenarkan **mekanisme**, bukan **nilai**. Contohnya, §2.2.3 menyebut filtering
dengan ambang skor relevansi minimum tanpa menetapkan angkanya. Karena itu, aturan dengan mekanisme
berdasar survei tetap berstatus T bila angkanya belum diuji.

---

## 2. Peta komponen Cofind

| Fase / sub-tahap | Komponen Cofind | Modul | Dasar |
|---|---|---|---|
| Pre-Retrieval / Indexing | Vektor per kalimat ulasan (pgvector, tabel `*_sentences`); indeks teks Postgres FTS | `retrieval/embedding_store.py`, `retrieval/fts.py` | §2.2.1 hal. 5: indeks tingkat kalimat menemukan jawaban dengan tepat. §3.1 hal. 6: inverted index vs vektor dense. E: `data/eval/embedding_granularity_experiment.json`. ERRA (Cheng et al., 2023) |
| Pre-Retrieval / Data Modification | Normalisasi ulasan (slang, Melayu Pontianak); teks kanonik untuk embedding; ulasan terlalu pendek dibuang | `preprocessing/normalize.py`, `retrieval/embedding_store.py` | §2.1.1 hal. 4: normalisasi teks. §2.2.1 hal. 5: membuang informasi tidak relevan atau redundan |
| Retrieval / Query Manipulation | Guardrail input; normalisasi slang dan dialek; cakupan negasi kueri; intent LLM (reformulasi menjadi kata kunci, kebutuhan, kelas kueri); aturan orkestrator; ekspansi kueri dari leksikon | `query/guardrails.py`, `preprocessing/normalize.py`, `query/intent.py`, `query/orchestrator.py`, `query/expansion.py` | §2.2.2 hal. 5: reformulasi, ekspansi, normalisasi. §4.1 hal. 9 |
| Retrieval / Search & Ranking | Lajur BM25/FTS, dense (rata-rata berbobot *k* kalimat terdekat per toko), aktivitas, dan atribut, digabung dengan RRF (*k* = 60, seri dirata-rata) | `retrieval/hybrid.py` | §4.2 hal. 10. §8.1 hal. 22: BM25 kuat untuk kata kunci persis, model neural kuat saat kata berbeda; pilihannya trade-off. Cormack et al. (2009); Robertson & Zaragoza (2009) |
| Post-Retrieval / Filtering | Evidence Verifier: cosine ≥ ambang ditambah polaritas leksikal, hasilnya supporting / caveat / irrelevant; bukti per kebutuhan tingkat klausa; precheck penolakan aktivitas; curation membuang toko tanpa bukti | `generation/evidence_verifier.py`, `generation/need_evidence.py`, `generation/curation.py` | §2.2.3 hal. 6: ambang skor relevansi minimum. §5.2 hal. 17–18: CRAG memecah dokumen menjadi *knowledge strips*; FILCO menyaring per kalimat dengan *string matching* dan *lexical overlap* |
| Post-Retrieval / Re-Ranking | Urutan akhir maksimal 3 toko menurut jumlah kebutuhan yang didukung; bila seri, urutan RRF | `generation/curation.py` (`run_batched_curation`) | §5.1 hal. 14–16: re-ranking pointwise tanpa pelatihan. Lihat temuan A1 |
| Generation / Enhancing | Ringkasan LLM yang setiap kalimatnya wajib merujuk ID klausa; cek sitasi deterministik; cek kutipan verbatim (grounding); retry sekali bila banyak kalimat dibuang | `recommendation/summary.py`, `generation/need_evidence.py`, `generation/grounding.py` | §2.2.4 hal. 6: verifikasi akurasi isi. §6.1 hal. 18: *enhancing with feedback*. ALCE (Gao et al., 2023) |
| Generation / Customization | Kalimat pembuka sesuai kebutuhan; guard cakupan kebutuhan ("belum ada ulasan soal X"); pesan khusus per kelas kueri | `recommendation/quotes.py`, `generation/need_evidence.py`, `query/edge_cases.py` | §2.2.4 hal. 6: keluaran diselaraskan dengan bukti dan preferensi pengguna. §6.2 hal. 19 |
| Evaluasi | nDCG@k, Recall, MRR dari label manual; RAGAS Faithfulness, Response Relevancy, Context Relevance; validasi manusia; cakupan kebutuhan | `scripts/eval/` | §7 Tabel 2 hal. 21: RAGAS, ARES, RGB; metrik Precision, Recall, MRR, NDCG |

Yang tidak dimiliki Cofind dan alasannya:

- **Re-ranker terlatih (cross-encoder).** §5.1 hal. 16 menyebut cross-encoder akurat tetapi mahal karena setiap dokumen dinilai satu per satu. Di CPU latensinya tidak dapat diterima, dan melatihnya butuh data berlabel.
- **Re-ranking LLM listwise.** §5.1 hal. 16 menyebut cara ini peka terhadap urutan masukan. Cara ini juga menambah satu panggilan LLM per request.

---

## 3. Strategi retrieval (Tabel 1, hal. 12–13)

Cofind memakai strategi **Basic** (*retrieve-then-read*, satu kali retrieval) dengan beberapa **titik
keputusan berbasis aturan**, ciri strategi **Conditional**:

| Titik keputusan | Perilaku | Modul |
|---|---|---|
| Kelas kueri `off_domain` / `policy_violation` | Berhenti sebelum retrieval, kirim pesan penjelasan | `query/edge_cases.py` |
| Kelas kueri `false_presupposition` | Kebutuhan dilonggarkan sebelum retrieval (paling banyak 3) | `query/edge_cases.py`, `recommendation/pipeline.py` |
| Toko gugur di curation | Kandidat berikutnya dibaca dari daftar RRF yang sama; tidak ada retrieval ulang | `generation/curation.py` |
| Banyak kalimat ringkasan dibuang | Ringkasan di-retry sekali dengan umpan balik; ini umpan balik di fase Generation, bukan retrieval ulang | `recommendation/summary.py` |

Strategi Iterative, Recursive, dan Adaptive tidak dipakai. Kueri Cofind bersifat *single-hop* atas
katalog kecil, sedangkan menurut Tabel 1 ketiga strategi itu menambah biaya dan latensi.

Konsekuensi yang ditegaskan survei: efektivitas strategi Conditional bergantung sepenuhnya pada akurasi
modul pengambil keputusan (hal. 13). Karena itu klasifikasi kueri harus dievaluasi tersendiri (temuan C1).

---

## 4. Temuan audit (14 Desember 2026)

Nomor baris mengacu ke working tree saat audit.

### 4.1 Ambigu: dokumen, telemetri, dan kode tidak sepakat

| ID | Temuan | Lokasi | Tindakan |
|---|---|---|---|
| A1 | Dokumen dan telemetri menyebut "urutan akhir = skor RRF, tanpa reranker" (`rerank_backend = 'rrf'`). Padahal curation mengurutkan ulang hasil menurut jumlah kebutuhan yang didukung. Re-ranking ini juga parsial: toko dipilih menurut urutan RRF, dan pengurutan ulang hanya terjadi di antara ≤ 3 toko yang lolos. Toko peringkat 4 yang mendukung semua kebutuhan tidak dipertimbangkan bila toko 1–3 lolos. | `generation/curation.py:322-325`, `recommendation/pipeline.py:1038` | Dokumen sudah diperbaiki. Kode: beri label telemetri sendiri (mis. `need_coverage_sort`) dan sebut sebagai re-ranking pointwise berbasis aturan (§5.1) |
| A2 | Dokumen menyebut teks bebas hanya memakai lajur BM25 + dense dan metadata fasilitas tidak ikut ranking. Kode menambah lajur atribut untuk pill maupun teks bebas. Untuk `buka_24_jam`, lajur ini juga membaca jam buka profil. | `retrieval/hybrid.py:1355-1376`, `:1551-1556` | Dokumen sudah diperbaiki |
| A3 | Claim Verifier disebut "opsional untuk evaluasi" dan juga "dihapus 13 Desember 2026". | `recommendation-pipeline.md` | Sudah diperbaiki |
| A4 | Aturan hiperbola (orkestrator) menghitung skor kualitas bertingkat dari rating Google: 1,0 / 0,65 / 0,35, dan 0,5 bila tanpa rating. Skor ini tidak pernah dipakai karena `COFIND_RETRIEVAL_QUALITY_WEIGHT=0`. Bila suatu saat diaktifkan, toko tanpa rating (0,5) justru mengalahkan toko yang diketahui berating rendah (0,35). | `query/orchestrator.py:351-379`, `retrieval/hybrid.py:138-145` | Hapus bias rating dari aturan hiperbola, atau tulis eksplisit sebagai nonaktif |
| A5 | Bagian C `kalibrasi-parameter.md` terpotong, dan bagian D hilang saat dokumen dipangkas. | `kalibrasi-parameter.md` | Sudah diisi ulang dengan parameter yang berlaku |
| A6 | Ada tiga angka untuk satu konsep, yaitu "kandidat yang diperiksa setelah retrieval": `COFIND_RETRIEVAL_TOP_K` (kode 7, `.env.example` 7, produksi 5), `COFIND_EVIDENCE_POOL` 6, dan `COFIND_CURATION_POOL` 5. Dengan TOP_K 5, pool verifier berukuran 6 tidak pernah penuh. | `retrieval/hybrid.py:118-119`, `generation/evidence_verifier.py:51-57`, `generation/curation.py:53-59` | Turunkan dari satu nilai (pool verifier = pool curation ≤ TOP_K), atau tulis relasinya |
| A7 | Ukuran korpus berbeda di tiga dokumen: 20 toko / ~930 ulasan (`evaluasi-rag-dan-batasan.md`), 20 toko / 795 ulasan (`data-korpus.md`, snapshot 23 November 2026), dan 12 toko / 1.111 ulasan di basis data per 13 Desember 2026. | dokumen terkait | Dua dokumen pertama sudah diberi catatan. Tabel per toko di `data-korpus.md` perlu dibuat ulang dari basis data |
| A8 | `COFIND_SEMANTIC_SCORE_CAP` (0,6) hanya muncul di laporan konfigurasi dan tidak dipakai di perhitungan mana pun. | `retrieval/dense.py:128-129`, `:186` | Hapus, atau tandai usang |
| A9 | `kalibrasi-parameter.md` menyebut `COFIND_COVERAGE_*` tidak dibaca jalur RAG. Padahal `COFIND_COVERAGE_SEMANTIC_MIN` (0,65) dipakai saat menyusun bukti, untuk menentukan pill yang tercakup. | `recommendation/stats.py:154`, dipanggil dari `recommendation/pipeline.py:453` | Dokumen sudah diperbaiki |

### 4.2 Aturan tanpa dasar paper atau eksperimen

**Ambang kemiripan.** Enam ambang berada di ruang embedding yang sama (Gemini, 768 dimensi), tetapi
dipilih terpisah dan tidak saling dikaitkan:

| Ambang | Nilai | Lokasi | Status |
|---|---|---|---|
| Relevansi kutipan (gerbang makna, Evidence Verifier) | 0,82 | `retrieval/dense.py:113-117` | T. Kode sendiri menyebutnya belum dikalibrasi |
| Klausa kebutuhan / bukti kuat | 0,85 / 0,92 | `generation/need_evidence.py:104-109` | E lemah: diuji pada gold set kebutuhan berstatus `draft_claude`, yang belum diverifikasi manusia |
| Sitasi kalimat ringkasan | 0,72 | `generation/need_evidence.py:1188-1189` | T |
| Cakupan semantik (statistik) | 0,65 | `recommendation/stats.py:16-22` | T |
| Batas skor semantik | 0,6 | `retrieval/dense.py:128-129` | Tidak dipakai (A8) |

**Aturan lain:**

| Aturan | Nilai | Lokasi | Status | Arah |
|---|---|---|---|---|
| Jendela negasi | 3 token (lajur atribut), 6 token (deteksi keluhan), 2 kata isi (kueri) | `retrieval/hybrid.py:1591`, `generation/weakness.py:22`, `preprocessing/normalize.py:521` | T: tiga nilai untuk satu konsep | Satukan menjadi satu aturan cakupan ala NegEx (Chapman et al., 2001) dan ConText (Harkema et al., 2009): negasi berlaku sampai batas klausa atau kata penutup |
| Leksikon polaritas pujian/keluhan | daftar buatan | `generation/aspect_sentiment.py`, `generation/weakness.py` | R: metode berbasis leksikon punya dasar (Taboada et al., 2011), isi daftarnya buatan penulis | Tulis sebagai pendekatan berbasis leksikon beserta keterbatasan cakupannya |
| Aturan orkestrator (vibe, 3 persona, hiperbola dengan rating ≥ 4,5) | `data/query_interpretation_rules.json` | `query/orchestrator.py` | R: mekanismenya reformulasi/ekspansi (§2.2.2), aturannya buatan penulis | Ukur frekuensi aktif lewat telemetri `orchestrator`; pertahankan hanya aturan yang punya tes |
| Bobot dan batas ekspansi kueri | 0,5 / 25 istilah / 5 per pill | `query/expansion.py` | T: mekanisme L (§2.2.2), nilai belum diuji | Ablasi on/off dan beberapa bobot dengan label yang sudah ada |
| Generalisasi butuh ≥ 2 ulasan; retry bila > 1/3 kalimat dibuang | 2; 1/3 | `generation/need_evidence.py:1344-1357`, `recommendation/summary.py:302-313` | R: aturan kejujuran ringkasan | Cukup dinyatakan |
| Batas tampilan dan biaya | `MAX_REC` 3, pool curation 5, kebutuhan longgar maks. 3, kandidat per kebutuhan 3, kutipan min. 4 kata, klausa panjang 14 kata | `recommendation/pipeline.py`, `generation/need_evidence.py`, `recommendation/text.py` | R | Kumpulkan di satu tabel konstanta rekayasa |
| Pool RRF 50, ANN top-K 300, ulasan dense maks. 20 | 50 / 300 / 20 | `retrieval/hybrid.py` | R: pada 12 toko nilainya tidak berpengaruh (semua toko muat; 12 × 5 = 60 baris < 300; 20 ulasan hanya di jalur cadangan) | Tulis bahwa nilai ini tidak berpengaruh pada skala korpus sekarang |

**Aturan yang sudah berdasar:**

| Aturan | Status | Bukti |
|---|---|---|
| Indeks per kalimat | L + E | §2.2.1 hal. 5; ERRA. nDCG@7: per kalimat 0,793, per ulasan 0,660, per klausa 0,738 |
| RRF, *k* = 60 | L + E | Cormack et al. (2009); `kalibrasi-parameter.md` §H |
| Seri RRF dirata-rata | E | `kalibrasi-parameter.md` §H |
| Dense: rata-rata berbobot 5 kalimat teratas | E | `data/eval/dense_aggregate_ablation.json` |
| Selalu hybrid | L | §8.1 hal. 22 (trade-off). Hybrid vs dense saja **tidak berbeda signifikan** (p = 0,12, §H), jadi alasannya ketahanan terhadap dua jenis kueri, bukan keunggulan skor |

### 4.3 Sumber keluaran yang tidak konsisten

| ID | Gejala | Penyebab | Lokasi | Arah |
|---|---|---|---|---|
| C1 | Kueri yang sama ditangani berbeda, tergantung LLM aktif atau tidak | Kelas kueri diambil dari LLM bila tersedia. Tanpa LLM dipakai heuristik yang tidak pernah menghasilkan `false_presupposition` atau `policy_violation` | `query/edge_cases.py:166-184`, `:267-272` | Sertakan `query_class_source` di setiap evaluasi; ukur kesepakatan LLM vs heuristik pada kueri uji yang ada; tulis sebagai keterbatasan |
| C2 | Lajur dense berganti granularitas tanpa tanda di respons | Jalur utama memakai pgvector per kalimat dengan *k* terdekat per toko. Jalur cadangan dipakai bila ANN gagal atau kosong, atau bila `COFIND_EMBEDDING_STORE=cache` seperti di `.env.example`. Jalur ini memakai vektor per ulasan utuh, dan hanya ≤ 20 ulasan per toko yang dipilih lebih dulu secara leksikal | `retrieval/hybrid.py:507-532`, `:855-882`; `retrieval/dense.py:631-700` | Samakan `.env.example` dengan produksi; catat `dense.fallback` di laporan evaluasi; jangan campur hasil dua jalur dalam satu tabel |
| C3 | Lajur sparse berbeda antara instalasi baru dan produksi | Default kode `COFIND_BM25_UNIT=review` (BM25 di memori per ulasan, jumlah 3 teratas). Produksi memakai `shop` + Postgres FTS. `.env.example` tidak menulis keduanya | `retrieval/hybrid.py:122-135`, `.env.example` | Tulis kedua variabel di `.env.example`; setiap artefak evaluasi mencatat backend-nya |
| C4 | Toko yang direkomendasikan bisa berubah antar-run | Verdict kebutuhan dari LLM menentukan lolos-tidaknya toko di curation. Data hanya mengoreksi LLM bila kemiripan ≥ 0,92 atau tidak ada kandidat. Di rentang 0,85–0,92 keputusan sepenuhnya milik LLM | `generation/need_evidence.py:670-685`, `generation/curation.py:140-143` | Ukur stabilitas Jaccard antar-run (metrik sudah didefinisikan) pada kueri evaluasi, beberapa run per kueri |
| C5 | Isi dan gaya ringkasan berbeda antar-run | Ringkasan dari LLM (temperature 0,1–0,2) atau dari fallback deterministik bila LLM gagal atau retry habis | `recommendation/summary_prompt.py:417`, `recommendation/summary.py` | Temperature tidak diubah. Laporkan `summary_fallback_count` per run; hitung RAGAS terpisah untuk ringkasan LLM dan fallback |
| C6 | Skor RRF yang persis seri dipecah oleh urutan muat profil | Dengan dua lajur, seri persis sering terjadi. Contoh: toko A peringkat 1 di BM25 dan 2 di dense, toko B sebaliknya. Fusi dan pengurutan tidak punya kunci pemecah seri yang bermakna | `retrieval/hybrid.py:1098-1122`, `:1435-1440` | Tambah pemecah seri deterministik yang bisa dijelaskan, mis. skor dense mentah lalu `place_id` |

---

## 5. Arah pengembangan

Prioritas berurutan, dan tidak ada yang butuh pelabelan baru.

1. **Dokumen selaras dengan kode.** A2, A3, A5, A7, A9, dan bagian dokumen A1 selesai 14 Desember 2026.
2. **Perubahan kode kecil dan deterministik.**
   - Label telemetri re-ranking (A1).
   - Hapus bias rating hiperbola (A4).
   - Satukan pool kandidat (A6).
   - Hapus `COFIND_SEMANTIC_SCORE_CAP` (A8).
   - Pemecah seri RRF (C6).
   - Samakan `.env.example` dengan produksi (C2, C3).
   - Satu aturan cakupan negasi (§4.2).
3. **Kalibrasi ambang dengan label yang sudah ada.**
   - Untuk setiap pasangan (kueri, toko) berlabel di `data/eval/relevance_judgments_manual.json`, ambil kemiripan kalimat tertinggi.
   - Pilih ambang yang paling memisahkan pasangan relevan dari yang tidak relevan, misalnya dengan indeks Youden (Youden, 1950) pada kurva ROC. Laporkan AUC-nya.
   - Hanya pasangan pada toko aktif yang dipakai (`scripts/eval/active_shops.py`), karena label disusun saat katalog masih 20 toko.
4. **Evaluasi sesuai §7 dan §8.2 survei dengan data yang ada.**
   - *Noise robustness* (Tabel 2, RGB): proporsi kutipan `irrelevant` yang dibuang Evidence Verifier, dan kalimat yang dibuang cek sitasi. Telemetrinya sudah ada.
   - *Negative rejection* (Tabel 2; §8.2 hal. 25): kueri di luar domain, tidak masuk akal, dan berpresuposisi keliru dari tes yang ada (`tests/query/test_pipeline_early_exits.py`, `pengujian-blackbox.md`). Jalankan dengan LLM hidup dan mati (C1).
   - Stabilitas: Jaccard antar-run (C4, C5).
5. **Yang sengaja tidak ditambah:**
   - Strategi Iterative, Recursive, atau Adaptive (Tabel 1).
   - Re-ranker terlatih.
   - Re-ranking LLM listwise.

   Alasannya ada di §2 dan §3 dokumen ini.

---

## 6. Pustaka pendukung

- Chapman, W. W., Bridewell, W., Hanbury, P., Cooper, G. F., & Buchanan, B. G. (2001). A simple algorithm for identifying negated findings and diseases in discharge summaries. *Journal of Biomedical Informatics*, 34(5), 301–310.
- Chen, J., Lin, H., Han, X., & Sun, L. (2024). Benchmarking large language models in retrieval-augmented generation. *AAAI 2024* (RGB).
- Cheng, H., Wang, S., Lu, W., Zhang, W., Zhou, M., Lu, K., & Liao, H. (2023). Explainable recommendation with personalized review retrieval and aspect learning. *ACL 2023* (ERRA).
- Cormack, G. V., Clarke, C. L. A., & Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. *SIGIR 2009*.
- Es, S., James, J., Espinosa Anke, L., & Schockaert, S. (2024). RAGAs: Automated evaluation of retrieval augmented generation. *EACL 2024 (demo)*.
- Gao, T., Yen, H., Yu, J., & Chen, D. (2023). Enabling large language models to generate text with citations. *EMNLP 2023* (ALCE).
- Harkema, H., Dowling, J. N., Thornblade, T., & Chapman, W. W. (2009). ConText: An algorithm for determining negation, experiencer, and temporal status from clinical reports. *Journal of Biomedical Informatics*, 42(5), 839–851.
- Huang, Y., & Huang, J. X. (2026). Lihat rujukan utama di atas.
- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
- Taboada, M., Brooke, J., Tofiloski, M., Voll, K., & Stede, M. (2011). Lexicon-based methods for sentiment analysis. *Computational Linguistics*, 37(2), 267–307.
- Wang, Z., Araki, J., Jiang, Z., Parvez, M. R., & Neubig, G. (2023). Learning to filter context for retrieval-augmented generation. arXiv:2311.08377 (FILCO).
- Yan, S.-Q., Gu, J.-C., Zhu, Y., & Ling, Z.-H. (2024). Corrective retrieval augmented generation. arXiv:2401.15884 (CRAG).
- Youden, W. J. (1950). Index for rating diagnostic tests. *Cancer*, 3(1), 32–35.
