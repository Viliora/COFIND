# Contekan Sidang Cofind

## Alur sistem dalam 4 langkah

1. **Pahami permintaan.** Kalimat pengguna dirapikan (slang dan dialek Pontianak → kata baku, kata yang disangkal ditandai), lalu dipecah menjadi kebutuhan, misalnya "wifi kencang" dan "tidak berisik".
2. **Cari toko.** Pencarian berdasarkan kata (Postgres FTS) dan berdasarkan makna (embedding Gemini) dijalankan bersamaan, lalu digabung dengan RRF. Bila ada pill aktivitas atau fasilitas, lajur aktivitas dan lajur atribut ikut memberi suara.
3. **Periksa bukti.** Setiap kebutuhan dicek pada klausa ulasan: dipuji, dikeluhkan, atau tidak dibahas. Toko tanpa bukti dibuang; yang mendukung lebih banyak kebutuhan didahulukan.
4. **Tulis jawaban.** LLM meringkas, dan setiap kalimat wajib menunjuk ulasan sumbernya. Bila sitasi gagal dicek, dipakai teks cadangan yang disusun langsung dari data.

## Angka yang perlu diingat

- Data: **12 toko, 1.111 ulasan** di Pontianak.
- Ablasi (nDCG@7, 12 toko): **hybrid 0,78**, makna saja 0,72, kata saja 0,67.
- RRF **k = 60** (Cormack dkk., 2009). Hasil akhir: **3 rekomendasi**.
- Ambang bukti: klausa ≥ **0,85**, bukti kuat ≥ **0,92**.

## Pertanyaan yang mungkin muncul

**Kenapa hybrid, bukan satu cara saja?**
Pencarian kata tepat untuk kata spesifik seperti "colokan", tetapi meleset bila ulasan memakai kata lain. Pencarian makna kebalikannya. Hasil ukur saya: gabungan 0,78, lebih tinggi dari masing-masing.

**Kenapa digabung dengan RRF?**
Skor kedua cara punya skala berbeda, jadi tidak adil dijumlahkan langsung. RRF hanya memakai peringkat: toko yang konsisten di atas di beberapa daftar akan menang. Nilai k = 60 mengikuti Cormack dkk. (2009).

**Apakah lajur katanya BM25?**
Di produksi tidak. Yang dipakai Postgres Full-Text Search dengan `ts_rank_cd`, yang menilai seberapa rapat kata kueri muncul (*cover density*). BM25 saya pakai di eksperimen ablasi.

**Bagaimana mencegah LLM mengarang?**
LLM hanya diberi kutipan ulasan, dan setiap kalimat ringkasan wajib menyebut ID kutipan sumbernya. Sitasi itu dicek ulang tanpa LLM. Bila gagal, dipakai teks cadangan dari data.

**Bagaimana menangani negasi dan slang?**
Slang dan dialek dinormalisasi lebih dulu. Kata yang disangkal ditandai, misalnya "ga berisik" → `tidak_berisik`. Di tahap bukti, setiap klausa dinilai polaritasnya, jadi ulasan yang mengeluh tidak dihitung sebagai pendukung.

**Dari mana angka ambang 0,85 dan 0,92?**
Mekanismenya dua ambang seperti CRAG (Yan dkk., 2024). Di bawah 0,85 dianggap tidak ada bukti, di atas 0,92 bukti kuat, dan di antaranya LLM yang memutuskan. Nilainya saya tetapkan manual; kalibrasi dengan data berlabel adalah pekerjaan lanjutan.

**Apa batasan sistem ini?**
Data hanya 12 toko, ambang belum dikalibrasi, dan evaluasi memakai label buatan sendiri yang jumlahnya terbatas.

## Kalau lupa atau tidak tahu

- "Itu bagian dari langkah [1–4]. Detailnya bisa saya tunjukkan di kode."
- "Itu belum saya ukur. Saya catat sebagai pekerjaan lanjutan."

## Sebelum mulai demo

- [ ] Tempat demo sudah dipilih (laptop atau server) dan sudah dicoba di sana.
- [ ] Di laptop: Evidence Verifier saat ini **mati** di `.env`; cascade polaritas LLM **hidup**. Pastikan memang itu yang diinginkan.
- [ ] Saat membuka `.env`, langsung gulir ke bagian `COFIND_*`; jangan tampilkan baris kunci API dan `DATABASE_URL`.
- [ ] 3–4 kueri demo sudah dicoba: satu pill, satu teks bebas biasa, satu slang/negasi, satu di luar topik.
