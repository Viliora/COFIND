# Landasan Akademik Metrik Evaluasi Cofind

Versi 1.0, 2 Desember 2026. Melengkapi `docs/evaluasi-rag-dan-batasan.md`.

Setiap rujukan di bawah diperiksa lewat pencarian (judul, penulis, venue, tahun, halaman bila ada) kecuali yang ditandai **[belum diverifikasi]**. Kolom "batas klaim" menyatakan apa yang **tidak** didukung rujukan itu, agar skripsi tidak mengutip lebih dari yang sebenarnya dikatakan.

## 1. Pemetaan metrik ke landasan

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

### C. Routing strategi pencarian (Query Intent Classifier)

| Metrik | Landasan | Batas klaim |
|---|---|---|
| **Akurasi routing** pada kueri berlabel; **latensi dan kualitas** routed vs selalu-hybrid | Jeong dkk. (2024), Adaptive-RAG (NAACL): memilih strategi retrieval menurut kerumitan kueri menghemat sumber daya tanpa mengorbankan akurasi | Adaptive-RAG memakai klasifier yang dilatih untuk kerumitan kueri pada QA; sistem Anda berbasis aturan dengan label buatan sendiri. Gagasan routing didukung, bukan metode atau angkanya |

### D. Kualitas jawaban RAG (reference-free)

| Metrik | Landasan | Batas klaim |
|---|---|---|
| **Faithfulness, Answer Relevance, Context Relevance** | Es dkk. (2024), RAGAs | Divalidasi pada WikiEval berbahasa Inggris dengan `gpt-3.5-turbo-16k`; tidak otomatis berlaku untuk Gemini dan teks Indonesia. Context Relevance versi library berbeda dari paper (lihat catatan pada `evaluasi-rag-dan-batasan.md`) |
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

## 2. Daftar pustaka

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
