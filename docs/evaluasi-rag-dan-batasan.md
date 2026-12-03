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
5. **Cakupan data terbatas.** Data terdiri atas 20 coffee shop di Pontianak dengan sekitar 930 ulasan bersisi teks yang diambil dengan pembatasan jumlah per tingkat bintang. Hasil tidak digeneralisasi ke kota atau domain lain.
6. **Kueri uji terbatas.** Evaluasi menggunakan 20 kueri (10 berbasis pill, 10 teks bebas) yang disusun peneliti, bukan kueri pengguna nyata.
7. **Bahasa.** Prompt penilai RAGAS berbahasa Inggris sedangkan data berbahasa Indonesia dengan ragam informal dan dialek lokal; hal ini dapat memengaruhi ketelitian penilai.
8. **Context Relevance cenderung jenuh**, karena konteks yang dinilai sudah melalui penyaringan sistem. Metrik ini dilaporkan, tetapi tidak dijadikan dasar utama kesimpulan kualitas retrieval.

## 4. Daftar pustaka

Terverifikasi (judul, penulis, venue):

- Es, S., James, J., Espinosa Anke, L., & Schockaert, S. (2024). RAGAs: Automated Evaluation of Retrieval Augmented Generation. *Proceedings of the 18th Conference of the European Chapter of the ACL: System Demonstrations*, 150–158. https://aclanthology.org/2024.eacl-demo.16
- Saad-Falcon, J., Khattab, O., Potts, C., & Zaharia, M. (2024). ARES: An Automated Evaluation Framework for Retrieval-Augmented Generation Systems. *Proceedings of NAACL 2024 (Long Papers)*, 338–354. https://aclanthology.org/2024.naacl-long.20
- Zheng, L., et al. (2023). Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena. *NeurIPS 2023, Datasets and Benchmarks Track*. https://arxiv.org/abs/2306.05685
- Verga, P., et al. (2024). Replacing Judges with Juries: Evaluating LLM Generations with a Panel of Diverse Models. *arXiv:2404.18796*. https://arxiv.org/abs/2404.18796

Belum diverifikasi di sesi ini (cek DOI dan halaman sebelum dikutip):

- Landis, J. R., & Koch, G. G. (1977). The Measurement of Observer Agreement for Categorical Data. *Biometrics*, 33(1), 159–174.
- Pontiki, M., et al. (2014). SemEval-2014 Task 4: Aspect Based Sentiment Analysis. *Proceedings of SemEval 2014*.
