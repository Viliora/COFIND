# Audit Modul, Fungsi, Nilai Variabel, dan Keselarasan: Preprocessing sampai Generation

> **Tanggal:** 14 Desember 2026
> **Jenis:** catatan internal untuk pemilik proyek, bukan untuk diserahkan
> **Kode:** tidak ada yang diubah oleh audit ini
> **Rujukan arsitektur:** [arsitektur-rag.md](arsitektur-rag.md) (Huang & Huang, 2026, *ACM Computing Surveys* 58(12))

Keadaan saat audit:

- Tes otomatis: **366 lulus, 0 gagal** (`.venv/Scripts/python.exe -m pytest -q`).
- Cascade polaritas (`generation/polarity_judge.py` dan suntingan di `evidence_verifier.py`, `need_evidence.py`, `response.py`) **belum di-commit**. Kodenya ada di laptop, belum tentu ada di server.
- Cakupan: 47 modul di `preprocessing/`, `query/`, `retrieval/`, `recommendation/`, `generation/`. Lima file `__init__.py` tidak dihitung. `core/`, `scripts/`, ingest, dan frontend di luar cakupan.
- Angka desimal ditulis dengan koma (0,85). Di `.env` dan kode ditulis dengan titik (`0.85`).

---

## 1. Kesimpulan

1. **Arah arsitektur sudah benar dan punya dasar pustaka.** Kueri dipahami, dicari lewat 4 lajur, digabung dengan RRF, buktinya diverifikasi, lalu ringkasan LLM wajib bersitasi. Ini urutan *pre-retrieval → retrieval → post-retrieval → generation* pada survei (Huang & Huang, 2026, §2.2).
2. **Masalah terbesar bukan logika yang salah, tetapi aturan yang sama ditulis di banyak tempat.** Negasi diatur di 6 modul, polaritas punya 4 mekanisme, definisi "kalimat" ada 2, nama pill ditulis di 5 tempat. Akibatnya kalimat yang sama bisa dinilai berbeda di tahap yang berbeda.
3. **Pengaturan sistem tidak seragam.** Ada 5 sumber nilai (kode, `.env.example`, checklist produksi, `.env` lokal, `.env.demo.local`) dan isinya berbeda (§10).
4. **Ambang (threshold) memakai mekanisme yang ada dasarnya, tetapi angkanya belum dikalibrasi** pada data 12 toko.
5. Dari 47 modul: **26 Baik, 7 Dokumentasi, 6 Perbaiki, 4 Gabung, 4 Hapus** (sebagian fungsi). Tidak ada yang wajib diubah sebelum demo.

## 2. Yang perlu diputuskan malam ini (tanpa mengubah kode)

1. **Pilih tempat demo, lalu latih di tempat yang sama.**

   | | Server produksi | Laptop (`.env` lokal) |
   |---|---|---|
   | Cascade polaritas (baru) | Tidak ada, kecuali Anda men-deploy langsung dari laptop | Hidup (`COFIND_POLARITY_LLM` tidak diisi, bawaannya `true`) |
   | Evidence Verifier (Fase 2b) | Hidup (menurut checklist produksi) | **Mati** (`COFIND_EVIDENCE_VERIFIER=false`) |

   Bila ragu dengan cascade, tambahkan `COFIND_POLARITY_LLM=false` di `.env`. Tahap LLM polaritas tidak berjalan; hanya kamus yang dipakai.
2. **Jangan tampilkan `.env.demo.local` sebagai konfigurasi yang sedang berjalan** sebelum angkanya disamakan. File itu menulis TOP_K 7, pool 45, verifier hidup; `.env` yang benar-benar dipakai bernilai 5, 20, verifier mati.
3. **Siapkan tiga jawaban jujur untuk penguji:**
   - "Lajur kata di produksi memakai Postgres FTS `ts_rank_cd` (*cover density*), bukan BM25. BM25 dipakai di eksperimen ablasi."
   - "Ambang memakai mekanisme dua ambang seperti CRAG. Angkanya ditetapkan manual; kalibrasi menjadi pekerjaan lanjutan."
   - "Pengurutan ulang di akhir hanya mengurutkan 3 toko yang sudah lolos. Urutan utamanya dari RRF."

---

## 3. Cara membaca tabel

| Penilaian | Artinya | Kapan dikerjakan |
|---|---|---|
| **Baik** | Benar dan cukup jelas. Pertahankan. | — |
| **Dokumentasi** | Perilakunya benar, tetapi nama, docstring, atau dokumen menyesatkan. Cukup perbaiki tulisan; hasil sistem tidak berubah. | Kapan saja |
| **Perbaiki** | Perilaku perlu diubah atau diukur ulang. | Setelah sidang |
| **Gabung** | Aturan atau fungsi yang sama ada juga di modul lain. Satukan ke satu sumber. | Setelah sidang |
| **Hapus** | Ada kode mati: fungsi yang tidak pernah dipanggil aplikasi. Yang dihapus hanya fungsi yang disebut, bukan seluruh modul. | Setelah sidang |

Kode dasar nilai (sama dengan [arsitektur-rag.md §1](arsitektur-rag.md)):

| Kode | Artinya |
|---|---|
| **L** | Literatur: metode atau nilainya berasal dari paper. |
| **E** | Eksperimen: diukur sendiri di repo ini. |
| **R** | Rekayasa: pilihan teknis yang wajar (biaya, kecepatan, tampilan), bukan klaim ilmiah. |
| **T** | Tanpa dasar: angka dipilih manual tanpa pengukuran. Perlu kalibrasi atau penjelasan. |

---

## 4. Glosarium

| Istilah | Penjelasan sederhana |
|---|---|
| Preprocessing, normalisasi | Merapikan teks sebelum dipakai: huruf kecil, buang emoji dan tautan, "enakkkk" → "enak", "bgt" → "banget", dialek Pontianak → kata baku. |
| Token | Satu potong kata setelah kalimat dipecah. |
| Negasi | Kata penyangkal ("tidak", "gak", "belum", "tanpa") beserta kata yang disangkalnya. |
| Jendela negasi | Berapa kata setelah "tidak" yang ikut dianggap disangkal. |
| Embedding | Kalimat yang diubah menjadi deretan angka (vektor). Kalimat yang maknanya mirip punya angka yang berdekatan. |
| Cosine similarity | Ukuran kemiripan dua embedding, dari 0 (tidak mirip) sampai 1 (sama). |
| Dense, lajur makna | Pencarian berdasarkan makna. Bisa menemukan "internet lancar" untuk kueri "wifi kencang". |
| Sparse, lajur kata | Pencarian berdasarkan kata yang sama persis. |
| BM25 | Rumus klasik skor pencarian kata: seberapa sering kata kueri muncul, dikoreksi panjang dokumen (Robertson & Zaragoza, 2009). |
| Postgres FTS, `ts_rank_cd` | Pencarian teks bawaan PostgreSQL. `ts_rank_cd` memberi skor menurut seberapa rapat kata-kata kueri muncul berdekatan (*cover density*; Clarke dkk., 2000). Tujuannya mirip BM25, rumusnya berbeda. |
| pgvector | Tambahan PostgreSQL untuk menyimpan dan mencari embedding. |
| Lajur (lane) | Satu daftar peringkat toko dari satu sudut pandang: kata, makna, aktivitas, atau atribut. |
| RRF | *Reciprocal Rank Fusion*: penggabung beberapa daftar peringkat. Skor toko = jumlah 1/(k + peringkatnya) di tiap lajur. Toko yang konsisten di atas pada banyak lajur menang (Cormack dkk., 2009). |
| k = 60 pada RRF | Peredam. Makin besar k, makin kecil selisih skor antara peringkat 1 dan peringkat 2. |
| Seri (ties) | Dua toko dengan skor sama persis. |
| top-k, pool | Ambil k teratas; kumpulan kandidat yang diperiksa lebih lanjut. |
| Need (kebutuhan) | Satu permintaan pengguna hasil pemecahan kueri, misalnya "wifi kencang" atau "tidak berisik". |
| Klausa | Potongan kalimat ulasan, dipecah di titik, "tapi", "namun", dan sejenisnya. |
| Verdict (putusan) | Hasil penilaian per need: didukung ulasan, dikeluhkan ulasan, atau tidak ada bukti. |
| Polaritas | Arah opini: positif (memuji) atau negatif (mengeluh). |
| Leksikon, kamus | Daftar kata atau frasa yang ditulis tangan, misalnya daftar kata keluhan. |
| Cascade | Rantai tahap: tahap murah dulu, tahap mahal hanya untuk yang masih meragukan. |
| LLM | Model bahasa besar; di sini Gemini. |
| Temperature | Tingkat "acak" jawaban LLM. 0 berarti paling konsisten. |
| Sitasi | Setiap kalimat ringkasan wajib menunjuk ID kutipan ulasan yang mendukungnya. |
| Grounding | Memastikan jawaban LLM hanya berasal dari data yang diberikan, bukan karangan. |
| Fallback | Jalur cadangan bila tahap utama gagal, misalnya LLM error → teks deterministik. |
| Deterministik | Input sama selalu menghasilkan output sama. |
| Telemetri | Catatan angka internal (waktu, jumlah) untuk melacak masalah. |
| Env var | Pengaturan di file `.env` yang dibaca saat aplikasi jalan, misalnya `COFIND_RRF_K=60`. |
| Docstring | Teks penjelasan di awal modul atau fungsi Python, di antara `"""`. |
| Kode mati | Fungsi yang ada di file tetapi tidak pernah dipanggil aplikasi. |
| Ablasi | Eksperimen mematikan satu komponen untuk melihat dampaknya. |
| nDCG | Nilai 0–1 untuk kualitas urutan; tinggi bila toko yang relevan ada di posisi atas. |
| Kalibrasi | Menentukan nilai ambang dari data berlabel, bukan ditebak. |

---

## 5. Tahap A — Preprocessing (merapikan teks)

| Modul | Artinya | Penilaian | Insight dan tindakan |
|---|---|---|---|
| [normalize.py](../preprocessing/normalize.py) (586 baris) | Merapikan teks ulasan dan kueri: huruf kecil, buang emoji/URL, "enakkkk" → "enak", slang dan dialek Pontianak → kata baku, menandai kata yang disangkal ("ga berisik" → `tidak_berisik`). | **Baik** | Ada dua keluaran yang sengaja berbeda: `normalize_for_embedding` (tahap 1–4, teks tetap alami untuk model makna) dan `normalize_for_sparse` (tahap 1–6, untuk pencarian kata). Pilihan ini tepat. Modul ini sebaiknya jadi **satu-satunya** sumber daftar negasi (§9 no. 1). 10 dari 29 fungsi tanpa docstring. |
| [review_text.py](../preprocessing/review_text.py) (99) | Menyiapkan teks ulasan yang sudah dirapikan saat data dimasukkan, sehingga saat ada permintaan aplikasi cukup membaca kolom database. | **Baik** | Dihitung sekali saat ingest: cepat dan konsisten. `bm25_tokens_for_review` juga didefinisikan di `retrieval/bm25.py` (gabung). |
| [token_match.py](../preprocessing/token_match.py) (90) | Mencocokkan kata dengan imbuhan ringan ("colokannya" cocok dengan "colokan"). Juga berisi daftar potongan kata keluhan (`buruk`, `jelek`, `kotor`, `berisik`, `mahal`, ...). | **Baik** | Sengaja bukan stemmer penuh (R): stemmer penuh sering merusak slang. Daftar kata keluhannya adalah salah satu dari 4 mekanisme polaritas (§9 no. 2). |

## 6. Tahap B — Query (memahami permintaan)

| Modul | Artinya | Penilaian | Insight dan tindakan |
|---|---|---|---|
| [pills.py](../query/pills.py) (405) | Daftar tombol pilihan (pill) aktivitas dan fasilitas beserta kata kuncinya. | **Baik** | Hanya konfigurasi. Nama pill juga ditulis di 4 tempat lain (§9 no. 9). |
| [pill_lexicon.py](../query/pill_lexicon.py) (117) | Satu pintu untuk mengambil kata kunci pill dari memori, tanpa LLM atau database. | **Baik** | Pola "satu pintu" ini contoh yang baik; tiru untuk negasi dan polaritas. |
| [pill_aliases.py](../query/pill_aliases.py) (29) | Menerjemahkan nama pill lama ke nama baru setelah pergantian nama. | **Baik** | Hapus nanti, bila sudah pasti frontend dan data tidak lagi mengirim nama lama. |
| [activity_lexicon.py](../query/activity_lexicon.py) (129) | Memuat kamus aktivitas (kerja, belajar, nongkrong, ...) dari `data/lexicon/activity_lexicon.json`. | **Baik** | 9 dari 13 fungsi tanpa docstring. `review_keywords_for_activity_pill` hanya dipakai tes. |
| [guardrails.py](../query/guardrails.py) (196) | Pagar pengaman teks bebas: menilai risiko, membungkus kueri agar tidak dibaca LLM sebagai perintah, memoderasi keluaran. | **Baik** | Modul ini juga menyimpan `FREE_TEXT_INTENT_SYSTEM_PROMPT` (prompt pemecah intent). Tempat yang lebih wajar adalah `intent.py`. |
| [intent.py](../query/intent.py) (331) | Memakai LLM untuk memecah kalimat bebas menjadi daftar need dan kata kunci. | **Dokumentasi** | Docstring masih menulis "opsional, pelengkap pill", padahal ini jalur utama teks bebas. Bawaan fungsi `max_tokens=300`, tetapi pipeline selalu mengirim 700; bawaan yang tidak pernah dipakai menyesatkan pembaca. `is_valid_free_text_query` dipakai skrip demo Bab 4, jadi pertahankan. Batas kueri 100 karakter (R). |
| [edge_cases.py](../query/edge_cases.py) (405) | Menangani kueri tidak biasa: kalimat negatif ("yang tidak berisik"), presuposisi palsu ("kafe yang ada kolam renangnya"), di luar domain ("resep nasi goreng"). | **Dokumentasi** | `classify_query_heuristic` punya label `false_presupposition` dan `policy`, tetapi aturannya tidak pernah menghasilkan keduanya; dua kasus itu hanya dikenali LLM. Tulis begitu di skripsi. `_content_tokens` juga ada di `need_evidence.py` (gabung). |
| [expansion.py](../query/expansion.py) (259) | Menambah sinonim dan slang ke kueri ("wifi" → "internet") supaya ulasan yang memakai kata lain tetap ditemukan. | **Dokumentasi** | Bobot sinonim 0,5 hanya berlaku di BM25 memori (mode ablasi). Di produksi (Postgres FTS) sinonim digabung dengan OR **tanpa bobot**, jadi setara dengan kata asli. Jelaskan di skripsi atau terapkan bobot nanti. Bawaan kode `COFIND_QUERY_EXPANSION=false`, produksi `true`. 14 dari 20 fungsi tanpa docstring. |
| [orchestrator.py](../query/orchestrator.py) (379) | Menerjemahkan bahasa tidak harfiah: suasana ("aesthetic"); 3 persona ("anak nugas" → wifi kencang + colokan, "anti pegal" → ruangan dingin + tenang, "perokok tapi mau AC" → smoking area + ruangan dingin); hiperbola ("nendang parah" → rating Google ≥ 4,5). | **Perbaiki** | Aturan hiperbola **tidak berpengaruh** karena bobot kualitas = 0. Tingkat 1,0 / 0,65 / 0,35 / 0,5 di `quality_by_place_for_orchestration` juga tidak berpengaruh (T). Pilih: hapus, atau aktifkan lalu ukur. Persona adalah aturan desain (R); sebut begitu di skripsi, bukan hasil data. |

## 7. Tahap C — Retrieval (mencari toko)

| Modul | Artinya | Penilaian | Insight dan tindakan |
|---|---|---|---|
| [hybrid.py](../retrieval/hybrid.py) (1.854 baris, 84 fungsi) | Jantung pencarian: menjalankan 4 lajur (kata, makna, aktivitas, atribut), menggabungkannya dengan RRF k = 60, lalu mengurutkan toko. Juga mengurutkan ulasan yang masuk ke prompt. | **Perbaiki** | RRF dan k = 60 berdasar pustaka (L). Tiga catatan: (1) urutan ulasan untuk prompt memakai rumus lain, 0,7 × makna + 0,3 × kata ([baris 613](../retrieval/hybrid.py#L613)), tanpa dasar (T); (2) toko yang skornya persis sama tetap pada urutan muat data ([baris 1435–1440](../retrieval/hybrid.py#L1435)), jadi bisa berubah bila urutan database berubah; tambahkan pemecah seri tetap; (3) 84 fungsi dalam satu file; pecah setelah sidang. |
| [fts.py](../retrieval/fts.py) (92) | Lajur kata di produksi: skor dari Postgres Full-Text Search, satu dokumen per toko. | **Dokumentasi** | **Penting untuk sidang.** Docstring menulis "Skor BM25/sparse", padahal `ts_rank_cd` bukan BM25; rumusnya *cover density* (Clarke dkk., 2000). Di skripsi sebut "lajur leksikal (Postgres FTS, `ts_rank_cd`)". |
| [bm25.py](../retrieval/bm25.py) (376) | BM25 di memori (pustaka `rank_bm25`, k1 = 1,5 dan b = 0,75 bawaan). Dipakai bila `COFIND_BM25_BACKEND=memory`. | **Hapus** (sebagian) | Pertahankan untuk ablasi. Hapus `build_bm25_index` dan `normalize_bm25_scores` (tidak dipanggil). |
| [dense.py](../retrieval/dense.py) (859) | Lajur makna: memecah ulasan menjadi kalimat, menghitung kemiripan makna, dan menyediakan ambang "relevan menurut makna" (0,82). | **Baik** | Satuan kalimat punya eksperimen sendiri (E, `scripts/eval/embedding_granularity_experiment.py`). Hapus `semantic_score_cap` 0,6 (hanya dilaporkan, tidak memengaruhi skor) dan `cache_stats` (tidak dipanggil). `split_sentences` dan `split_clauses` dipakai modul lain; pindahkan ke `preprocessing/` (§9 no. 3). 22 dari 40 fungsi tanpa docstring. |
| [embedding.py](../retrieval/embedding.py) (114) | Memanggil Gemini `gemini-embedding-001` dengan 768 dimensi. | **Baik** | 768 dimensi lebih hemat dari ukuran penuh (R). Kelima fungsinya tanpa docstring. |
| [embedding_store.py](../retrieval/embedding_store.py) (555) | Menyimpan embedding kalimat ulasan di Supabase pgvector. | **Baik** | Bawaan kode `cache`, produksi `pgvector` (§10). |
| [search_store.py](../retrieval/search_store.py) (216) | Membuat kolom teks gabungan per toko untuk FTS (`review_document_text`, `review_tsv`). | **Baik** | — |
| [metadata_prior.py](../retrieval/metadata_prior.py) (294) | Dulu: nilai awal dari data fasilitas Google, ditambah penalti bila ulasan membantah. Sekarang metadata tidak dipakai untuk ranking. | **Gabung** | Yang masih dipakai hanya `_phrase_unnegated` (oleh `aspect_sentiment`) dan `_NEGATION_PREFIXES` (oleh `weakness`). Pindahkan keduanya ke `preprocessing/normalize.py`, hapus sisanya. `facility_pill_negative_in_review` tidak dipanggil; angka penalti 0,6 / 1,0 tidak berpengaruh. |
| [modes.py](../retrieval/modes.py) (48) | Konstanta mode pencarian. | **Dokumentasi** | Nama `intent_min_candidates` adalah sisa router yang sudah dihapus. Ganti nama agar tidak menyiratkan router masih ada. |
| [profile_cache.py](../retrieval/profile_cache.py) (134) | Menyimpan profil semua toko di memori selama 600 detik. | **Baik** | Untuk 12 toko, cache sederhana sudah tepat (R). |

## 8. Tahap D, E, F — Bukti, Generation, dan Orkestrasi

### D. Data toko, bukti, dan kutipan

| Modul | Artinya | Penilaian | Insight dan tindakan |
|---|---|---|---|
| [profiles.py](../recommendation/profiles.py) (424) | Fase 1: memuat profil toko (ulasan, rating, fasilitas). | **Hapus** (sebagian) | Hapus 3 fungsi kualitas yang tidak dipanggil: `_vote_reaction_unit_score`, `_combined_shop_rating_signal`, `_quality_score_for_profile`. |
| [evidence.py](../recommendation/evidence.py) (1.146) | Bukti Fase 2: kutipan per toko berdasarkan kata kunci, makna, dan fasilitas; menjalankan Evidence Verifier. | **Gabung** | Sistem bukti lama (per pill dan kata kunci) berjalan berdampingan dengan sistem baru per need (`generation/need_evidence.py`). Dua sumber bukti berisiko tidak sinkron: kutipan di pop-up dan bukti untuk putusan dihitung terpisah. Setelah sidang, jadikan need evidence satu-satunya sumber. |
| [quotes.py](../recommendation/quotes.py) (948) | Mengelompokkan kutipan untuk pop-up detail toko dan memberi tanda putusan. Juga berisi 2 panggilan LLM: kalimat pembuka (temperature 0,2) dan ringkasan pop-up (temperature 0,4). | **Perbaiki** | Panggilan LLM seharusnya ada di `generation/`. Ringkasan pop-up tidak dicek sitasinya; sudah dimatikan (`COFIND_MODAL_QUOTE_LLM=false`), jadi aman untuk demo, tetapi hapus setelah sidang. |
| [quote_snippet.py](../recommendation/quote_snippet.py) (254) | Memotong kutipan agar panjangnya seragam (maksimal 280 karakter). | **Baik** | Selaras dengan potongan konteks LLM ringkasan, yang juga 280. |
| [stats.py](../recommendation/stats.py) (179) | Statistik kata kunci dan makna untuk tampilan bukti di UI. Bukan skor ranking. | **Baik** | Ambang `COFIND_COVERAGE_SEMANTIC_MIN` = 0,65 (T) berbeda dari ambang lain; hanya memengaruhi tampilan. |
| [text.py](../recommendation/text.py) (314) | Alat teks: rapikan spasi, potong kutipan, cocokkan frasa. | **Hapus** (sebagian) | `_seed_search_keywords` tidak dipanggil. |

### E. Generation (menilai bukti dan menulis jawaban)

| Modul | Artinya | Penilaian | Insight dan tindakan |
|---|---|---|---|
| [need_evidence.py](../generation/need_evidence.py) (1.593 baris, 65 fungsi) | Untuk tiap need: mencari klausa ulasan yang maknanya mirip (≥ 0,85), menentukan polaritasnya, menghitung putusan dari data, lalu menggabungkannya dengan putusan LLM. | **Perbaiki** | Aturan gabung putusan sudah baik dan mudah dijelaskan ([baris 737–746](../generation/need_evidence.py#L737)): putusan LLM dipakai, kecuali (a) tidak valid → pakai putusan data; (b) LLM bilang "tidak ada" padahal ada bukti kuat ≥ 0,92 → pakai data; (c) LLM bilang "ada" tetapi tidak ada kandidat → "tidak ada". Polanya mirip dua ambang CRAG (Yan dkk., 2024). Yang perlu diperbaiki: angka 0,85 / 0,92 / 0,72 belum dikalibrasi (T), dan file terlalu besar. |
| [polarity_judge.py](../generation/polarity_judge.py) (222, **baru, belum di-commit**) | Tahap kedua cascade polaritas. Kamus menilai dulu; klausa yang dinilai positif diperiksa ulang LLM (temperature 0). LLM hanya boleh menurunkan: positif → keluhan, atau positif → tidak membahas. | **Baik** | Desainnya aman: hasil negatif dari kamus final, LLM tidak bisa menciptakan dukungan baru, dan bila LLM gagal atau timeout semua label kamus dipakai. Risikonya: menambah 1–2 panggilan LLM per permintaan (lebih lambat, memakan kuota) dan belum dicoba dalam demo langsung (§2). |
| [evidence_verifier.py](../generation/evidence_verifier.py) (303) | Fase 2b: memilah kutipan menjadi mendukung, catatan (*caveat*), atau tidak relevan, memakai kemiripan makna (≥ 0,82) dan aturan polaritas; sekarang ditambah cascade LLM. | **Baik** | Ambang 0,82 belum dikalibrasi (T). **Di `.env` lokal modul ini dimatikan**, di checklist produksi hidup (§10). |
| [aspect_sentiment.py](../generation/aspect_sentiment.py) (273) | Menilai apakah ulasan memuji atau mengeluhkan aspek pill tertentu (misalnya "wifi lemot" untuk pill wifi). | **Gabung** | Punya daftar penyangkal sendiri (`_DENIAL_PREFIXES`) dan daftar keluhan per pill sendiri. Salah satu dari 4 mekanisme polaritas (§9 no. 2). |
| [weakness.py](../generation/weakness.py) (180) | Mendeteksi keluhan di sekitar kata kunci preferensi (jendela 6 kata). | **Gabung** | Jendela 6 kata berbeda dari jendela lain (1, 2, 3) tanpa alasan tertulis (T). 10 dari 11 fungsi tanpa docstring. |
| [curation.py](../generation/curation.py) (338) | Fase 3: memeriksa kandidat per kelompok sampai 3 toko lolos, lalu mengurutkan ulang menurut jumlah need yang didukung; bila seri, urutan RRF dipakai ([baris 322–325](../generation/curation.py#L322)). | **Perbaiki** | Penyaringan sesuai survei §5.2 (L). Pengurutan ulang hanya bekerja pada 3 toko yang sudah lolos, jadi tidak bisa mengubah siapa yang masuk, dan urutan akhirnya belum pernah diukur dengan nDCG (Opsi B, §13). `_quote_text` kembar dengan `faithfulness_context.py`. |
| [faithfulness_context.py](../generation/faithfulness_context.py) (59) | Menyusun potongan kutipan yang dilihat LLM ringkasan (maksimal 12 potongan × 280 karakter). | **Baik** | Gabung `_quote_text` dengan `curation.py`. |
| [grounding.py](../generation/grounding.py) (160) | Konfigurasi pipeline dan blok konteks aktivitas untuk prompt. | **Dokumentasi** | Docstring "Lapisan LLM ... (summary, grounding)" menyesatkan: modul ini tidak memanggil LLM. |
| [coverage.py](../generation/coverage.py) (93) | Sinyal apakah pill terpenuhi dari data selain kutipan (misalnya jam buka). | **Hapus** (sebagian) | `pills_covered_by_opening_hours` tidak dipanggil. |
| [llm.py](../generation/llm.py) (521) | Satu-satunya pintu ke Gemini: batas waktu 45 detik, 1 kali coba ulang, maksimal 900 token, temperature bawaan 0,2. | **Baik** | Satu pintu itu bagus. Hapus `get_last_llm_provider` (tidak dipanggil). 22 dari 31 fungsi tanpa docstring. |
| [llm_io.py](../recommendation/llm_io.py) (142) | Memanggil LLM untuk pipeline dan memperbaiki JSON keluaran yang rusak. | **Baik** | — |
| [summary.py](../recommendation/summary.py) (639) | Ringkasan per toko: memanggil LLM, mengecek sitasi, dan memakai teks deterministik bila gagal. | **Baik** | Inti grounding (survei §2.2.4). Letaknya di `recommendation/`, padahal ini tahap generation (§9 no. 10). |
| [summary_prompt.py](../recommendation/summary_prompt.py) (451) | Prompt ringkasan; temperature 0,1 (Gemini atau JSON ketat) atau 0,2. | **Baik** | Sesuai keputusan Anda: jangan diubah. |
| [summary_parse.py](../recommendation/summary_parse.py) (568) | Membaca dan memvalidasi keluaran LLM ringkasan. | **Baik** | — |
| [summary_evidence_spans.py](../recommendation/summary_evidence_spans.py) (370) | Mencocokkan potongan ringkasan ke kutipan ulasan berdasarkan kata, untuk tautan bukti di UI. | **Perbaiki** | Setiap kalimat ringkasan sekarang sudah membawa ID klausa (sitasi), jadi pencocokan kata ini kemungkinan berlebih. Cek dulu apakah UI masih membutuhkannya; bila tidak, hapus. 14 dari 19 fungsi tanpa docstring. |

### F. Orkestrasi

| Modul | Artinya | Penilaian | Insight dan tindakan |
|---|---|---|---|
| [pipeline.py](../recommendation/pipeline.py) (1.124) | Mengatur urutan Fase 1–3 dan mengirim progres ke frontend. Maksimal 3 rekomendasi. | **Dokumentasi** | Docstring masih menyebut "Fase 1 — Hard filter" yang sudah tidak ada. Telemetri `rerank_backend = 'rrf'` ([baris 1038](../recommendation/pipeline.py#L1038)), padahal tahap akhir adalah pengurutan ulang menurut need. |
| [response.py](../recommendation/response.py) (627) | Merakit jawaban per toko, menjalankan need evidence dan cascade polaritas, mengirim progres. | **Baik** | — |
| [request_prefs.py](../recommendation/request_prefs.py) (38) | Membaca isi permintaan: maksimal 1 pill aktivitas dan 3 pill fasilitas. | **Baik** | Batas tampilan (R). |
| [config.py](../recommendation/config.py) (93) | Flag dan konstanta bersama. | **Baik** | Ringkasan minimal 120 karakter dan 2 kalimat, maksimal 480 token (R). |

---

## 9. Keselarasan antar modul

| No. | Temuan | Di mana | Dampaknya | Saran (setelah sidang) |
|---|---|---|---|---|
| 1 | **Negasi diatur di 6 modul** dengan jendela berbeda: kata isi pertama (normalisasi), 2 kata isi (kueri), 3 kata (lajur atribut), 6 kata (deteksi keluhan). Beberapa modul menambah kata penyangkal sendiri di atas `NEGATOR_FORMS`. | `normalize.py`, `hybrid._ATTR_NEGATORS`, `metadata_prior._NEGATION_PREFIXES`, `aspect_sentiment._DENIAL_PREFIXES`, `need_evidence._NEGATION_TOKENS`, `weakness` | Untuk kalimat yang sama, satu tahap bisa menganggap kata kunci disangkal sementara tahap lain tidak, tergantung jarak kata dan daftar yang dipakai. | Satu modul negasi gaya NegEx (Chapman dkk., 2001): satu daftar pemicu, satu aturan jendela. Modul lain memanggilnya. |
| 2 | **Polaritas punya 4 mekanisme**, ditambah LLM di atasnya. | `token_match` (daftar keluhan), `weakness`, `aspect_sentiment`, `need_evidence.clause_polarity`, lalu `polarity_judge` | Kutipan yang sama bisa berlabel "keluhan" di pop-up tetapi "mendukung" di putusan need. | Satu fungsi polaritas klausa; cascade LLM (sudah dimulai) di atasnya. |
| 3 | **Dua definisi "kalimat".** Contoh "Jl. Gajah Mada dekat": `hybrid` memecahnya menjadi "Jl." dan "Gajah Mada dekat"; `dense` membuang "Jl" dan menyisakan "Gajah Mada dekat". | `hybrid._SENTENCE_SPLIT_RE`, `dense.split_sentences` (masing-masing juga punya pemecah klausa) | Satuan bukti di lajur makna tidak sama persis dengan satuan di urutan ulasan. | Satu pemecah di `preprocessing/`. **Perlu embedding ulang**, karena satuan kalimat di pgvector ikut berubah. |
| 4 | **Dua cara menggabungkan skor.** Toko memakai RRF; urutan ulasan untuk prompt memakai 0,7 × makna + 0,3 × kata. | `hybrid.py` | Dua aturan berbeda untuk pertanyaan yang sama ("mana yang paling relevan"); yang kedua tanpa dasar. | Pakai RRF juga untuk ulasan, atau tulis alasannya. |
| 5 | **Dua sistem bukti**: lama (per pill dan kata kunci) dan baru (per need). | `recommendation/evidence.py`, `generation/need_evidence.py` | Bukti di pop-up dan bukti putusan dihitung terpisah, jadi bisa tidak sama. Cascade polaritas juga harus dipanggil di keduanya (2 panggilan LLM). | Satu sumber: need evidence. |
| 6 | **Fungsi kembar**: nama sama, isi disalin. | `_quote_text` (curation, faithfulness_context); `review_text` (hybrid, metadata_prior); `_content_tokens` (edge_cases, need_evidence); `bm25_tokens_for_review` (review_text, bm25) | Perbaikan di satu salinan tidak ikut ke salinan lain. | Satu definisi; modul lain mengimpornya. |
| 7 | **Nama "BM25" dipakai untuk FTS.** | Docstring `fts.py`, `retrieval/__init__.py`, `expansion.py`; env `COFIND_BM25_*` | Penguji bisa bertanya "k1 dan b berapa?", padahal produksi tidak memakai BM25. | Sebut "lajur leksikal". Nama env boleh tetap, karena mengganti nama env berisiko. |
| 8 | **Lima sumber pengaturan dengan nilai berbeda.** | §10 | Sistem di laptop, di server, dan yang tertulis di dokumen bisa berbeda. | Satu tabel acuan; samakan `.env.example` dan `.env.demo.local` dengan produksi. |
| 9 | **Nama pill ditulis di 5 tempat.** | `query/pills.py`, `data/lexicon/query_expansion.json`, `data/query_interpretation_rules.json`, `generation/aspect_sentiment.py`, frontend (`reviewPills.js`, `facilityLabelsId.js`, `facilityPillIcons.jsx`) | Menambah atau mengganti nama pill berarti mengubah 5 tempat; mudah terlewat. | Daftar periksa "cara menambah pill", atau satu file sumber. |
| 10 | **Kode di folder yang tidak sesuai tahapnya.** | Profil (Fase 1) di `recommendation/`; prompt intent di `guardrails.py`; panggilan LLM di `quotes.py`; ringkasan LLM (`summary*.py`) di `recommendation/`; pemecah kalimat di `dense.py` | Sulit menunjukkan "tahap X ada di mana" saat ditanya; susunan folder tidak cocok dengan 4 fase survei. | Pindahkan sesuai peta di [arsitektur-rag.md §2](arsitektur-rag.md). |
| 11 | **Temperature LLM berbeda per tugas**: 0 (intent, polaritas), 0,1 atau 0,2 (ringkasan), 0,2 (kalimat pembuka), 0,4 (ringkasan pop-up, mati). | `intent.py`, `polarity_judge.py`, `summary_prompt.py`, `quotes.py` | Kecil. Tugas ekstraksi dengan 0 sudah tepat. | Tulis alasan per tugas di dokumen. |
| 12 | **Docstring tidak sesuai kode.** | `intent.py` ("opsional"), `grounding.py` ("Lapisan LLM"), `pipeline.py` ("Hard filter"), `fts.py` dan `retrieval/__init__.py` ("BM25") | Pembaca, termasuk penguji yang membuka kode, mendapat gambaran yang salah. | Perbaiki tulisan. Aman: perilaku tidak berubah. |

## 10. Pengaturan yang tidak seragam

| Variabel | Bawaan kode | `.env.example` | Checklist produksi | `.env` lokal | `.env.demo.local` |
|---|---|---|---|---|---|
| `COFIND_RETRIEVAL_TOP_K` | 7 | 7 | 5 | 5 | **7** |
| `COFIND_RRF_POOL_SIZE` | 50 | 50 | 20 | 20 | **45** |
| `COFIND_BM25_BACKEND` | memory | memory | postgres | postgres | postgres |
| `COFIND_BM25_UNIT` | review | shop | shop | shop | shop |
| `COFIND_EMBEDDING_STORE` | cache | cache | pgvector | pgvector | pgvector |
| `COFIND_QUERY_EXPANSION` | false | (dikomentari) | true | true | true |
| `COFIND_EVIDENCE_VERIFIER` | true | true | true | **false** | true |
| `COFIND_POLARITY_LLM` | true | true | (belum ada) | (tidak diisi → true) | (tidak diisi → true) |

Cara membacanya:

- **Bawaan kode dan `.env.example` menggambarkan sistem lain**: BM25 di memori dan cache, bukan Postgres FTS dan pgvector. Orang yang menjalankan aplikasi dari `.env.example` mendapat sistem yang berbeda dari produksi.
- **`.env` lokal sama dengan produksi, kecuali Evidence Verifier dimatikan.** Bila demo dijalankan di laptop, Fase 2b tidak berjalan.
- **`.env.demo.local`** (versi tersamar untuk ditampilkan) berbeda dari `.env` di tiga baris yang ditebalkan.
- Dengan 12 toko, pool 20, 45, atau 50 kemungkinan tidak mengubah hasil karena semuanya lebih besar dari jumlah toko. TOP_K 5 atau 7 mengubah jumlah toko cadangan yang diperiksa kurasi bila ada toko yang gugur.

## 11. Nilai variabel

| Variabel | Nilai | Artinya | Dasar | Penilaian |
|---|---|---|---|---|
| `COFIND_RRF_K` | 60 | Peredam RRF | L + E (Cormack dkk., 2009; `kalibrasi-parameter.md` §H) | Baik |
| `COFIND_RRF_TIES` | average | Toko seri dalam satu lajur mendapat peringkat rata-rata | R | Baik |
| `COFIND_RRF_POOL_SIZE` | 50 (kode), 20 (produksi) | Kandidat per lajur yang ikut digabung | R | Samakan (§10) |
| `COFIND_RETRIEVAL_TOP_K` | 7 (kode), 5 (produksi) | Toko yang diteruskan ke kurasi | R | Samakan (§10) |
| `COFIND_DENSE_TOP_K` | 5 | 5 kalimat termirip per toko dipakai untuk skor makna | R | Baik |
| `COFIND_DENSE_MIN_SIM` | 0 | Tanpa batas bawah di lajur makna; RRF yang menyaring | R (keputusan tanpa batas bawah) | Baik |
| `COFIND_ANN_TOP_K` | 300 | Kalimat terdekat yang diambil dari pgvector | R | Baik |
| `COFIND_SEMANTIC_THRESHOLD` | 0,82 | Ambang "relevan menurut makna" di Evidence Verifier | T | Perbaiki: kalibrasi |
| `COFIND_SEMANTIC_SCORE_CAP` | 0,6 | Tidak memengaruhi apa pun; hanya dilaporkan | — | Hapus |
| `COFIND_NEED_CLAUSE_MIN_SIM` | 0,85 | Klausa minimal semirip ini untuk menjadi kandidat bukti need | T (mekanisme L: CRAG) | Perbaiki: kalibrasi |
| `COFIND_NEED_STRONG_SIM` | 0,92 | Bukti dianggap kuat; boleh membatalkan "tidak ada" dari LLM | T (mekanisme L: CRAG) | Perbaiki: kalibrasi |
| `COFIND_CITATION_MIN_SIM` | 0,72 | Kalimat ringkasan dianggap didukung kutipan bila semirip ini (saat tidak ada kata isi yang sama) | T | Perbaiki: kalibrasi |
| `COFIND_COVERAGE_SEMANTIC_MIN` | 0,65 | Ambang statistik cakupan untuk tampilan UI | T | Dokumentasi (tidak memengaruhi ranking) |
| `COFIND_NEED_MAX`, `COFIND_NEED_TOPK` | 6, 8 | Maksimal need per kueri; 8 ulasan teratas per need yang dipecah menjadi klausa | R | Baik |
| `MAX_CANDIDATES_PER_NEED` | 3 | Maksimal 3 kutipan bukti per need yang disimpan untuk prompt dan putusan; bila ada keluhan, 1 tempat disisakan untuknya | R | Baik |
| `_DENSE_WEIGHT`, `_LEXICAL_WEIGHT` | 0,7 dan 0,3 | Campuran skor untuk urutan ulasan di prompt | T | Perbaiki (§9 no. 4) |
| Bobot ekspansi | 0,5 | Bobot sinonim; hanya berlaku di BM25 memori | T, tidak aktif di produksi | Dokumentasi |
| Batas ekspansi | 25 istilah, 5 per pill, minimal 3 huruf | Supaya kueri tidak membengkak | R | Baik |
| BM25 k1, b | 1,5 dan 0,75 | Bawaan `rank_bm25`; hanya untuk ablasi | L (Robertson & Zaragoza, 2009) | Baik |
| `COFIND_BM25_REVIEW_TOP_N` | 3 | Saat BM25 per ulasan: 3 ulasan teratas per toko | R | Baik (tidak dipakai produksi) |
| Bobot kualitas (rating Google) | 0 | Rating tidak ikut ranking; ranking murni dari ulasan | R (keputusan desain) | Baik; hapus kode yang tidak berpengaruh |
| Tingkat kualitas orkestrator | 1,0 / 0,65 / 0,35 / 0,5 | Tidak berpengaruh karena bobot kualitas 0 | T | Hapus |
| Hiperbola → rating ≥ 4,5 | 4,5 | Tidak berpengaruh karena bobot kualitas 0 | T | Perbaiki atau hapus |
| Penalti kontradiksi metadata | 0,6 / 1,0 | Tidak berpengaruh; metadata tidak dipakai | T | Hapus |
| Jendela negasi | 1, 2, 3, 6 | §9 no. 1 | T | Gabung |
| `ATTRIBUTE_HIT_CAP` | 3 | 3 ulasan yang mendukung sudah dianggap cakupan penuh satu atribut (skor 1) | R | Baik |
| `_LONG_CLAUSE_WORDS` | 14 | Klausa lebih dari 14 kata dianggap panjang | R | Baik |
| `_MIN_SEGMENT_TOKENS`, `_MAX_SEGMENT_CHARS` | 2, 350 | Potongan kalimat terlalu pendek dibuang, terlalu panjang dipotong | R | Baik |
| `MAX_FREE_TEXT_CHARS` | 100 | Panjang maksimal kueri teks bebas | R | Baik |
| `COFIND_POLARITY_LLM_MAX_ITEMS` | 40 | Maksimal klausa yang diperiksa LLM per panggilan; sisanya tetap label kamus | R | Baik |
| LLM: batas waktu, coba ulang, token, temperature | 45 detik, 1, 900, 0,2 | Bawaan semua panggilan Gemini | R | Baik |
| `MAX_REC` | 3 | Jumlah rekomendasi yang ditampilkan | R | Baik |
| Syarat ringkasan | minimal 120 karakter dan 2 kalimat, maksimal 480 token | Ringkasan dianggap layak | R | Baik |
| Konteks LLM ringkasan | 12 potongan × 280 karakter | Berapa banyak kutipan yang dilihat LLM | R | Baik |
| Cache profil | 600 detik | Profil toko disegarkan tiap 10 menit | R | Baik |

## 12. Fungsi: kode mati, docstring, dan ukuran file

### Kode mati dan fungsi khusus tes

Diperiksa dengan mencari nama fungsi di seluruh file `.py` proyek, di luar definisinya sendiri.

| Fungsi | Modul | Dipakai oleh | Saran |
|---|---|---|---|
| `build_bm25_index`, `normalize_bm25_scores` | `retrieval/bm25.py` | tidak ada | Hapus |
| `cache_stats` | `retrieval/dense.py` | tidak ada | Hapus |
| `facility_pill_negative_in_review` | `retrieval/metadata_prior.py` | tidak ada | Hapus |
| `_vote_reaction_unit_score`, `_combined_shop_rating_signal`, `_quality_score_for_profile` | `recommendation/profiles.py` | tidak ada | Hapus |
| `_seed_search_keywords` | `recommendation/text.py` | tidak ada | Hapus |
| `pills_covered_by_opening_hours` | `generation/coverage.py` | tidak ada | Hapus |
| `get_last_llm_provider` | `generation/llm.py` | tidak ada | Hapus |
| `score_shops_bm25` | `retrieval/bm25.py` | tes saja | Pertahankan bila ablasi BM25 per ulasan masih dilaporkan |
| `review_keywords_for_activity_pill` | `query/activity_lexicon.py` | tes saja | Hapus bersama tesnya, atau pindahkan ke tes |
| `pill_expansion_phrases_ram` | `query/expansion.py` | tes saja | Sama seperti di atas |
| `reload_query_expansion_cache`, `clear_llm_probe_cache` | `query/expansion.py`, `generation/llm.py` | tes saja | Baik: alat bantu tes untuk mengosongkan cache |
| `is_valid_free_text_query` | `query/intent.py` | skrip demo Bab 4 dan tes | Pertahankan |

Totalnya 10 fungsi mati. Menghapusnya tidak mengubah hasil apa pun.

### Docstring

Jumlah fungsi termasuk fungsi kecil di dalam fungsi lain.

| Tahap | Fungsi | Tanpa docstring | Paling banyak tanpa docstring |
|---|---|---|---|
| Preprocessing | 41 | 17 (41%) | `normalize.py` (10) |
| Query | 73 | 43 (59%) | `expansion.py` (14) |
| Retrieval | 197 | 98 (50%) | `hybrid.py` (35), `dense.py` (22) |
| Recommendation | 257 | 78 (30%) | `summary_evidence_spans.py` (14), `evidence.py` (11) |
| Generation | 161 | 82 (51%) | `need_evidence.py` (26), `llm.py` (22) |
| **Total** | **729** | **318 (44%)** | |

Menambah docstring tidak mengubah perilaku. Mulailah dari fungsi yang paling mungkin ditanyakan penguji: lajur dan RRF di `hybrid.py`, lalu putusan need di `need_evidence.py`.

### File terlalu besar

| File | Baris | Saran pemecahan (setelah sidang) |
|---|---|---|
| `retrieval/hybrid.py` | 1.854 | lajur, fusi RRF, urutan ulasan untuk prompt |
| `generation/need_evidence.py` | 1.593 | pencarian klausa, polaritas, putusan, cek sitasi |
| `recommendation/evidence.py` | 1.146 | menyusut sendiri bila sistem bukti lama dilebur (§9 no. 5) |
| `recommendation/pipeline.py` | 1.124 | sudah terbagi per fase dalam fungsi; cukup perbaiki docstring |

## 13. Urutan pekerjaan setelah sidang

Diurutkan dari risiko paling kecil.

| Urutan | Tindakan | Risiko | Bagian |
|---|---|---|---|
| 1 | Perbaiki docstring dan dokumen yang menyesatkan | Nol | §9 no. 12, §12 |
| 2 | Samakan `.env.example`, `.env.demo.local`, dan checklist produksi | Nol untuk kode | §10 |
| 3 | Hapus 10 fungsi mati | Sangat kecil; 366 tes menjadi pengaman | §12 |
| 4 | Satukan fungsi kembar | Kecil | §9 no. 6 |
| 5 | Satukan negasi dan polaritas | Sedang: hasil bisa bergeser, jalankan ulang evaluasi | §9 no. 1–2 |
| 6 | Kalibrasi ambang 0,82 / 0,85 / 0,92 / 0,72 dengan label yang sudah ada (toko yang masih aktif), tanpa melabel ulang | Sedang | §11 |
| 7 | Opsi B: pengurutan ulang atas kelima kandidat, lalu ukur nDCG@3 urutan akhir | Sedang | [arsitektur-rag.md](arsitektur-rag.md) |
| 8 | Satukan pemecah kalimat (perlu embedding ulang); pecah `hybrid.py` dan `need_evidence.py` | Besar | §9 no. 3, §12 |

---

## Pustaka yang disebut

- Chapman, W. W., Bridewell, W., Hanbury, P., Cooper, G. F., & Buchanan, B. G. (2001). A simple algorithm for identifying negated findings and diseases in discharge summaries. *Journal of Biomedical Informatics*, 34(5), 301–310.
- Clarke, C. L. A., Cormack, G. V., & Tudhope, E. A. (2000). Relevance ranking for one to three term queries. *Information Processing & Management*, 36(2), 291–311.
- Cormack, G. V., Clarke, C. L. A., & Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. *SIGIR 2009*.
- Huang, Y., & Huang, J. X. (2026). A survey on retrieval-augmented text generation for large language models. *ACM Computing Surveys*, 58(12), Art. 300, 1–38. https://doi.org/10.1145/3805774
- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
- Yan, S.-Q., Gu, J.-C., Zhu, Y., & Ling, Z.-H. (2024). Corrective retrieval augmented generation. arXiv:2401.15884.
