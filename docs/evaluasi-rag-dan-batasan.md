# Rancangan Evaluasi RAG Cofind dan Batasan Penelitian

Versi 1.0, 2 Desember 2026.

Dokumen ini menggantikan rencana pelabelan aspek per ulasan (300 ulasan × 18 aspek), yang tidak realistis secara tenaga. Evaluasi dipusatkan pada **kualitas keluaran RAG**, yang memang menjadi pokok penelitian, dengan metrik tanpa jawaban acuan (reference-free) dan validasi manusia berukuran kecil.

## 1. Prinsip

1. **Tidak membuat kunci jawaban manusia berskala besar.** RAGAS dirancang khusus untuk menilai pipeline RAG tanpa anotasi kebenaran buatan manusia (Es et al., 2024).
2. **Penilai LLM tidak dipercaya begitu saja.** Kesepakatannya dengan manusia diperiksa pada subsampel kecil, mengikuti praktik LLM-as-a-judge (Zheng et al., 2023) dan gagasan ARES bahwa sedikit label manusia cukup untuk mengoreksi dan mengkalibrasi penilai otomatis (Saad-Falcon et al., 2024).
3. **Ketidakpastian dilaporkan**, bukan hanya rata-rata: simpangan antar-run dan selang kepercayaan.

## 2. Rancangan evaluasi

### 2.1 Metrik RAGAS reference-free (otomatis)

| Metrik | Yang diukur | Masukan | Status di repo |
|---|---|---|---|
| Faithfulness | Klaim di jawaban didukung oleh konteks (kutipan ulasan) | kueri, jawaban, konteks | Sudah berjalan |
| Response Relevancy | Jawaban menjawab kebutuhan kueri | kueri, jawaban | Sudah berjalan |
| Context Relevance | Kutipan yang diambil relevan dengan kueri | kueri, konteks | Sudah berjalan, tetapi jenuh (selalu 1,0) |
| Context Utilization (opsional) | Kutipan yang diambil benar-benar terpakai dalam jawaban | kueri, jawaban, konteks | Tersedia di `ragas.metrics.collections` |
| Response Groundedness (opsional) | Pembanding kedua untuk Faithfulness, dua penilai | jawaban, konteks | Tersedia di `ragas.metrics.collections` |

Context Utilization disarankan sebagai pelengkap karena Context Relevance jenuh pada data ini (konteks sudah difilter sistem sehingga hampir selalu relevan).

**Data uji:** 20 kueri (10 pill + 10 teks bebas) dari `data/eval/eval_queries.json`, satu rekomendasi teratas per kueri.

**Prosedur:** penilai Gemini (versi model dicatat), suhu 0, **3 kali run**. Laporkan rata-rata, simpangan baku antar-run, dan selang kepercayaan 95% dengan bootstrap atas kueri.

### 2.2 Validasi penilai LLM oleh manusia (kecil)

- **Sampel:** 40 pasangan (kueri, jawaban, konteks), diambil dari hasil 2.1. Tidak ada pelabelan aspek per ulasan.
- **Penilai:** 2 orang (peneliti dan satu orang lain). Keduanya menilai ke-40 pasangan tanpa melihat skor LLM.
- **Pertanyaan per pasangan (skala ya / sebagian / tidak):**
  1. Apakah semua pernyataan di jawaban didukung kutipan? (padanan Faithfulness)
  2. Apakah jawaban sesuai dengan kebutuhan di kueri? (padanan Response Relevancy)
  3. Apakah kutipan-kutipan relevan dengan kueri? (padanan Context Relevance)
- **Waktu:** sekitar 1,5–2 menit per pasangan, jadi sekitar 1–1,5 jam per orang.
- **Analisis:**
  - Kesepakatan antar-manusia: Cohen's κ (berbobot, karena skala ordinal).
  - Kesepakatan penilai LLM terhadap manusia: korelasi Spearman antara skor RAGAS dan skor manusia, serta κ setelah skor RAGAS dibagi tiga kelas dengan ambang yang ditetapkan sebelum melihat data.
  - Interpretasi κ memakai rentang Landis & Koch (1977); κ ≥ 0,6 dianggap memadai.
- **Keterbatasan ukuran:** 40 pasangan cukup untuk menunjukkan arah dan besarnya kesepakatan, tetapi tidak cukup untuk koreksi statistik ala ARES/PPI, yang memakai sekitar 150 anotasi atau lebih. Karena itu hasilnya dilaporkan sebagai validasi deskriptif.

### 2.3 Jika tidak ada penilai manusia sama sekali

Ganti 2.2 dengan **panel dua atau tiga LLM dari keluarga berbeda** (misalnya Gemini dan satu model lain) yang menilai sampel yang sama. Laporkan kesepakatan antar-penilai LLM. Pendekatan panel terbukti mengurangi bias satu model penilai (Verga et al., 2024). Ini **lebih lemah** daripada validasi manusia dan harus disebut sebagai batasan.

### 2.4 Prasyarat teknis sebelum dijalankan

1. Tiap kutipan dalam konteks diberi awalan nama toko. Tanpa ini Faithfulness tidak stabil, karena penilai menolak setiap klaim yang menyebut nama toko.
2. Ekspor ulang dataset dengan `--include-free-text` agar ke-20 kueri tercakup.
3. Tambahkan opsi jumlah run dan ringkasan statistik ke `scripts/eval/ragas_eval.py`.

## 3. Batasan penelitian (siap disesuaikan ke naskah)

1. **Evaluasi keluaran bersifat reference-free.** Kualitas jawaban dan konteks dinilai dengan metrik RAGAS (Faithfulness, Response Relevancy, Context Relevance) yang menggunakan model bahasa besar sebagai penilai, tanpa jawaban acuan buatan manusia (Es et al., 2024). Akibatnya, skor mengukur konsistensi jawaban terhadap konteks dan kueri, bukan kebenaran faktual terhadap kondisi kedai.
2. **Validitas penilai LLM diperiksa pada subsampel kecil.** Kesepakatan penilai LLM dengan penilaian manusia diuji pada 40 pasangan kueri–jawaban oleh dua penilai. Ukuran ini memadai untuk validasi deskriptif tetapi tidak untuk koreksi statistik penuh sebagaimana kerangka ARES yang menggunakan sekitar 150 anotasi atau lebih (Saad-Falcon et al., 2024).
3. **Penilai LLM dapat bias dan tidak sepenuhnya stabil.** Penilai LLM diketahui memiliki bias posisi, panjang jawaban, dan kecenderungan memihak keluaran sejenis (Zheng et al., 2023). Untuk mengurangi dampaknya, penilaian dijalankan tiga kali dengan suhu 0, serta dilaporkan rata-rata dan simpangannya.
4. **Sistem tidak mengklaim melakukan Aspect-Based Sentiment Analysis.** Penentuan polaritas kutipan dilakukan dengan aturan leksikon dan rating bintang, dan akurasinya tidak dievaluasi sebagai tugas ABSA. Evaluasi ABSA memerlukan korpus berlabel aspek dan polaritas buatan manusia (Pontiki et al., 2014), yang berada di luar cakupan penelitian ini.
5. **Cakupan data terbatas.** Katalog aktif per 13 Desember 2026 terdiri atas 12 coffee shop di Pontianak dengan 1.111 ulasan, yang diambil dengan pembatasan jumlah per tingkat bintang. Sebagian artefak evaluasi (label relevansi, sebagian ablasi) disusun saat katalog masih memuat 20 toko; label untuk toko yang sudah dihapus disaring saat dimuat (`scripts/eval/active_shops.py`). Hasil tidak digeneralisasi ke kota atau domain lain.
6. **Kueri uji terbatas.** Evaluasi menggunakan 20 kueri (10 berbasis pill, 10 teks bebas) yang disusun peneliti, bukan kueri pengguna nyata.
7. **Bahasa.** Prompt penilai RAGAS berbahasa Inggris sedangkan data berbahasa Indonesia dengan ragam informal dan dialek lokal; hal ini dapat memengaruhi ketelitian penilai.
8. **Context Relevance cenderung jenuh**, karena konteks yang dinilai sudah melalui penyaringan sistem. Metrik ini dilaporkan, tetapi tidak dijadikan dasar utama kesimpulan kualitas retrieval.

## 4. Landasan akademik per metrik

Setiap rujukan di bawah diperiksa lewat pencarian (judul, penulis, venue, tahun, halaman bila ada) kecuali yang ditandai **[belum diverifikasi]**. Kolom "batas klaim" menyatakan apa yang **tidak** didukung rujukan itu, agar skripsi tidak mengutip lebih dari yang sebenarnya dikatakan.

### A. Kualitas retrieval

| Metrik | Fungsi | Landasan | Batas klaim |
|---|---|---|---|
| **nDCG@k** | Kualitas urutan dengan relevansi bertingkat (0–3) | Järvelin & Kekäläinen (2002) | Rujukan mendefinisikan ukurannya, bukan menjamin penilaian relevansi Anda benar |
| **Recall@k, MRR@k** | Cakupan dan posisi hasil relevan pertama | Manning, Raghavan & Schütze (2008) **[belum diverifikasi]** | Sama |
| **Uji signifikansi antar-varian** | Menentukan selisih nDCG nyata atau kebetulan | Smucker, Allan & Carterette (2007): uji t berpasangan, bootstrap, dan randomization umumnya sepakat; Wilcoxon dan uji tanda kurang andal | Dikaji pada koleksi TREC dengan puluhan kueri; set Anda hanya 20 kueri, jadi daya ujinya rendah |

### B. Komponen yang diablasi

| Komponen | Landasan | Batas klaim |
|---|---|---|
| **BM25** (jalur sparse) | Robertson & Zaragoza (2009) | Rujukan teoretis, bukan bukti BM25 unggul di domain ulasan |
| **BM25 sebagai pembanding kuat** | Thakur dkk. (2021), BEIR: BM25 adalah baseline zero-shot yang tangguh, retriever padat sering tidak lebih baik di luar domain latih | Mendukung temuan Anda (BM25 ≈ hybrid pada 20 kueri), tetapi BEIR memakai korpus bahasa Inggris |
| **Reciprocal Rank Fusion** | Cormack, Clarke & Büttcher (2009), SIGIR | Nilai k = 60 yang Anda pakai dilaporkan sebagai bawaan baik di literatur lanjutan; **periksa langsung di paper sebelum mengutip angkanya** |
| **Cross-encoder reranking** | Nogueira & Cho (2019): BERT sebagai reranker tahap kedua | Hasilnya pada MS MARCO dan TREC-CAR (Inggris). Tidak membuktikan manfaat pada 20 toko berbahasa Indonesia, jadi ablation Anda sendiri tetap diperlukan |

### C. Routing strategi pencarian (dihapus)

Sistem tidak memakai router strategi per kueri; pipeline selalu memakai hybrid, sehingga Adaptive-RAG (Jeong dkk., 2024) bukan dasar klaim. Perbandingan sparse/dense/hybrid tetap tercakup oleh ablasi retrieval.

### D. Kualitas jawaban RAG (reference-free)

| Metrik | Landasan | Batas klaim |
|---|---|---|
| **Faithfulness, Answer Relevance, Context Relevance** | Es dkk. (2024), RAGAs | Divalidasi pada WikiEval berbahasa Inggris dengan `gpt-3.5-turbo-16k`; tidak otomatis berlaku untuk Gemini dan teks Indonesia. Context Relevance versi library berbeda dari paper (lihat bagian 2) |
| **Penilai LLM dan validasinya terhadap manusia** | Zheng dkk. (2023): penilai LLM kuat sepakat >80% dengan preferensi manusia, setara antar-manusia, dengan bias posisi, panjang, dan memihak diri sendiri. Saad-Falcon dkk. (2024), ARES: sedikit label manusia (sekitar 150) cukup untuk mengkalibrasi penilai. Verga dkk. (2024): panel beberapa model mengurangi bias satu penilai | Zheng meneliti perbandingan jawaban chatbot; ARES membutuhkan sekitar 150 anotasi, lebih banyak dari 40 pasangan Anda |
| **Kerangka metrik RAG secara umum** | Yu dkk. (2024), survei evaluasi RAG (arXiv): evaluasi harus memisahkan retrieval dan generasi, dan metrik retrieval klasik tidak cukup | Survei, bukan bukti empiris atas sistem Anda |

### E. Dukungan sumber dan atribusi jawaban

| Metrik | Landasan | Batas klaim |
|---|---|---|
| **Tingkat kutipan terverifikasi; cakupan tautan bukti pada ringkasan** | Gao dkk. (2023), ALCE (EMNLP): mengukur apakah klaim didukung kutipan (citation recall dan precision). Rashkin dkk. (2023), AIS (Computational Linguistics): kerangka "dapat dikaitkan ke sumber teridentifikasi" yang dinilai manusia | Keduanya mendefinisikan konsep; metrik cakupan tautan buatan Anda yang bersifat deterministik adalah turunan, bukan metrik baku |
| **Pemecahan jawaban menjadi pernyataan dan verifikasi per pernyataan** (dasar Faithfulness) | Min dkk. (2023), FActScore (EMNLP): skor = proporsi pernyataan atomik yang didukung sumber | FActScore menilai presisi faktual, bukan recall, dan tidak mengukur relevansi terhadap kebutuhan pengguna |

### F. Validasi oleh manusia

| Metrik | Landasan | Batas klaim |
|---|---|---|
| **Cohen's κ berbobot, Krippendorff's α** untuk kesepakatan antar-penilai | Artstein & Poesio (2008), Computational Linguistics: telaah koefisien kesepakatan (κ, π, α) dan argumen koefisien berbobot untuk skala ordinal | Menjelaskan koefisien dan cara memilih; ambang "memadai" bersifat konvensi |
| **Rentang interpretasi κ** | Landis & Koch (1977), *Biometrics* 33(1):159–174 **[belum diverifikasi]** | Pedoman konvensional, bukan aturan statistik |

### G. Evaluasi sistem rekomendasi dan pengalaman pengguna

| Metrik | Landasan | Batas klaim |
|---|---|---|
| **Memilih metrik menurut tugas pengguna; memakai beberapa metrik, tidak satu angka** | Herlocker dkk. (2004), ACM TOIS: tugas pengguna, jenis data, dan metrik harus dicocokkan, dan metrik dalam kelas yang sama berkorelasi kuat sedangkan antar-kelas tidak | Dibangun untuk collaborative filtering; prinsipnya berlaku umum, metriknya tidak sepenuhnya |
| **Persepsi kualitas, kepuasan, dan pengalaman pengguna** (untuk umpan balik "Membantu / Tidak membantu" dan uji pengguna) | Knijnenburg dkk. (2012), UMUAI: akurasi saja tidak menangkap pengalaman pengguna; persepsi kualitas dan variasi menjadi mediator utama | Kerangka berbasis kuesioner dan model struktural pada jumlah responden besar; 7 suara umpan balik di sistem Anda belum cukup untuk kesimpulan |
| **Kualitas penjelasan rekomendasi** (efektivitas vs kepuasan) | Tintarev & Masthoff (2012), UMUAI: efektivitas penjelasan (membantu keputusan yang baik) berbeda dari kepuasan, dan keduanya perlu diukur | Penelitian pada film dan kamera dengan penjelasan berbasis fitur, bukan ringkasan dari ulasan |

### H. Efisiensi (latensi, token, biaya)
Tidak ada rujukan terverifikasi yang spesifik untuk ambang latensi. Motivasi efisiensi sebagai trade-off dengan akurasi dapat merujuk Adaptive-RAG (Jeong dkk., 2024). Laporkan latensi (p50, p95) dan token sebagai **metrik rekayasa deskriptif**, bukan metrik yang divalidasi literatur.

### I. Metrik buatan sendiri tanpa rujukan baku
Tuliskan secara terbuka sebagai metrik deskriptif: **cakupan pill** (`coverage_ratio`), **stabilitas keluaran** (Jaccard tiga rekomendasi teratas antar-run), dan **tingkat fallback atau galat**. Landasannya hanya prinsip umum Herlocker dkk. (2004) bahwa metrik harus mencerminkan tugas pengguna.

## 5. Daftar pustaka

**Terverifikasi**
- Järvelin, K., & Kekäläinen, J. (2002). Cumulated gain-based evaluation of IR techniques. *ACM Transactions on Information Systems*, 20(4), 422–446. https://doi.org/10.1145/582415.582418
- Smucker, M. D., Allan, J., & Carterette, B. (2007). A comparison of statistical significance tests for information retrieval evaluation. *Proceedings of CIKM 2007*, 623–632. https://doi.org/10.1145/1321440.1321528
- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389. https://doi.org/10.1561/1500000019
- Thakur, N., Reimers, N., Rücklé, A., Srivastava, A., & Gurevych, I. (2021). BEIR: A heterogeneous benchmark for zero-shot evaluation of information retrieval models. *NeurIPS 2021, Datasets and Benchmarks Track*. https://arxiv.org/abs/2104.08663
- Cormack, G. V., Clarke, C. L. A., & Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. *Proceedings of SIGIR 2009*, 758–759. https://doi.org/10.1145/1571941.1572114
- Nogueira, R., & Cho, K. (2019). Passage re-ranking with BERT. *arXiv:1901.04085*. https://arxiv.org/abs/1901.04085
- Jeong, S., Baek, J., Cho, S., Hwang, S. J., & Park, J. C. (2024). Adaptive-RAG: Learning to adapt retrieval-augmented large language models through question complexity. *Proceedings of NAACL 2024 (Long Papers)*, 7036–7050. https://aclanthology.org/2024.naacl-long.389
- Es, S., James, J., Espinosa Anke, L., & Schockaert, S. (2024). RAGAs: Automated evaluation of retrieval augmented generation. *Proceedings of EACL 2024: System Demonstrations*, 150–158. https://aclanthology.org/2024.eacl-demo.16
- Zheng, L., et al. (2023). Judging LLM-as-a-judge with MT-Bench and Chatbot Arena. *NeurIPS 2023, Datasets and Benchmarks Track*. https://arxiv.org/abs/2306.05685
- Saad-Falcon, J., Khattab, O., Potts, C., & Zaharia, M. (2024). ARES: An automated evaluation framework for retrieval-augmented generation systems. *Proceedings of NAACL 2024 (Long Papers)*, 338–354. https://aclanthology.org/2024.naacl-long.20
- Verga, P., et al. (2024). Replacing judges with juries: Evaluating LLM generations with a panel of diverse models. *arXiv:2404.18796*. https://arxiv.org/abs/2404.18796
- Yu, H., Gan, A., Zhang, K., Tong, S., Liu, Q., & Liu, Z. (2024). Evaluation of retrieval-augmented generation: A survey. *arXiv:2405.07437*. https://arxiv.org/abs/2405.07437
- Gao, T., Yen, H., Yu, J., & Chen, D. (2023). Enabling large language models to generate text with citations. *Proceedings of EMNLP 2023*, 6465–6488. https://aclanthology.org/2023.emnlp-main.398
- Rashkin, H., et al. (2023). Measuring attribution in natural language generation models. *Computational Linguistics*, 49(4), 777–840. https://doi.org/10.1162/coli_a_00486
- Min, S., Krishna, K., Lyu, X., et al. (2023). FActScore: Fine-grained atomic evaluation of factual precision in long form text generation. *Proceedings of EMNLP 2023*, 12076–12100. https://aclanthology.org/2023.emnlp-main.741
- Artstein, R., & Poesio, M. (2008). Inter-coder agreement for computational linguistics. *Computational Linguistics*, 34(4), 555–596. https://doi.org/10.1162/coli.07-034-R2
- Herlocker, J. L., Konstan, J. A., Terveen, L. G., & Riedl, J. T. (2004). Evaluating collaborative filtering recommender systems. *ACM Transactions on Information Systems*, 22(1), 5–53. https://doi.org/10.1145/963770.963772
- Knijnenburg, B. P., Willemsen, M. C., Gantner, Z., Soncu, H., & Newell, C. (2012). Explaining the user experience of recommender systems. *User Modeling and User-Adapted Interaction*, 22(4–5), 441–504. https://doi.org/10.1007/s11257-011-9118-4
- Tintarev, N., & Masthoff, J. (2012). Evaluating the effectiveness of explanations for recommender systems. *User Modeling and User-Adapted Interaction*, 22(4–5), 399–439. https://doi.org/10.1007/s11257-011-9117-5

**Belum diverifikasi (periksa DOI, halaman, dan isi sebelum dikutip)**
- Manning, C. D., Raghavan, P., & Schütze, H. (2008). *Introduction to Information Retrieval*. Cambridge University Press.
- Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. *Biometrics*, 33(1), 159–174.
- Pontiki, M., et al. (2014). SemEval-2014 Task 4: Aspect Based Sentiment Analysis. *Proceedings of SemEval 2014*.
