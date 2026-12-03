# Pedoman Pelabelan Aspek dan Polaritas Ulasan Coffee Shop

Versi 1.0, 1 Desember 2026. Proyek Cofind, penelitian rekomendasi coffee shop di Pontianak.

## 1. Tujuan dan tugas Anda

Anda diminta membaca ulasan pengunjung coffee shop dan menandai dua hal:

1. **Aspek apa saja yang dibicarakan** ulasan itu (dari daftar 18 aspek di bagian 5).
2. **Bagaimana penilaian ulasan terhadap setiap aspek tersebut:** positif, negatif, atau netral/campuran.

Label Anda menjadi "kunci jawaban" untuk menguji seberapa akurat sistem membaca ulasan. Karena itu yang dicari adalah **penilaian jujur menurut isi tulisan**, bukan jawaban yang menurut Anda "diharapkan".

Tidak perlu keahlian teknis. Yang dibutuhkan: memahami bahasa Indonesia sehari-hari, singkatan, dan campuran bahasa Inggris.

## 2. Berkas dan alur kerja

| Berkas | Isi | Kapan |
|---|---|---|
| `pilot.csv` | 30 ulasan, dikerjakan **semua** anotator | Tahap 1 (kalibrasi) |
| `annotator_X.csv` | Lembar kerja Anda (X = A, B, atau C), sekitar 238 baris | Tahap 2 (utama) |

Urutan kerja:

1. **Baca pedoman ini sampai selesai.**
2. **Kerjakan `pilot.csv` sendiri-sendiri**, tanpa berdiskusi. Catat bagian yang membuat Anda ragu di kolom `catatan`.
3. **Pertemuan kalibrasi.** Semua anotator membahas perbedaan hasil pilot. Pedoman dapat direvisi (menjadi versi 1.1 dan seterusnya). Pedoman versi terakhir itulah yang dipakai di tahap utama.
4. **Kerjakan `annotator_X.csv` sendiri-sendiri.** Jangan berdiskusi atau membandingkan jawaban dengan anotator lain sampai semua selesai.
5. Kirim kembali berkas Anda. Perbedaan jawaban akan diselesaikan oleh peneliti.

Perkiraan waktu: 40 sampai 60 detik per ulasan, sekitar 3 jam untuk seluruh lembar. Sebaiknya dibagi menjadi beberapa sesi (maksimal sekitar 80 ulasan per sesi, istirahat tiap 45 menit) agar ketelitian terjaga.

## 3. Cara mengisi lembar

Setiap baris adalah satu ulasan. Kolom yang sudah terisi: `item_id`, `shop_name`, `review_text`. Kolom yang Anda isi:

| Kolom | Cara mengisi |
|---|---|
| 18 kolom aspek (`hangout`, `kerja`, ... `musholla`) | **Kosong** = aspek tidak dibicarakan. **`+`** = positif. **`-`** = negatif. **`0`** = netral atau campuran. |
| `tidak_jelas` | Isi `1` hanya jika ulasan tidak dapat dipahami atau tidak menyangkut kedai (lihat bagian 7). |
| `catatan` | Opsional. Tulis alasan singkat jika Anda ragu. Sangat membantu. |

Satu ulasan boleh memiliki banyak aspek sekaligus, dan boleh tidak memiliki aspek sama sekali (semua kolom kosong). Itu hal yang wajar dan benar.

Anda tidak dapat melihat rating bintang ulasan. Itu disengaja agar penilaian Anda hanya berdasarkan teks.

## 4. Prinsip utama

1. **Nilai apa yang tertulis, bukan menebak.** Jika sebuah aspek tidak disebut atau tidak jelas tersirat, biarkan kosong.
2. **Kosong berbeda dari `0`.** Kosong berarti aspek tidak dibicarakan sama sekali. `0` hanya untuk aspek yang dibicarakan tetapi tanpa arah penilaian, atau penilaiannya bercampur.
3. **Nilai per aspek, bukan per ulasan.** Satu ulasan bisa positif untuk satu aspek dan negatif untuk aspek lain. Kalimat dengan "tapi" biasanya begitu.
4. **Jangan menyimpulkan satu aspek dari aspek lain.** "Wi-Fi kencang" mengisi `wifi_kencang`, bukan otomatis `kerja`. `kerja` baru diisi jika ulasan menyebut kegiatan kerja.
5. **Nilai kondisi yang dijelaskan ulasan saat ini.** Jika ulasan berkata "dulu enak, sekarang berisik", nilai kondisi sekarang (negatif).
6. **Jangan cari informasi di luar teks.** Jangan membuka Google Maps, mencari nama pengulas, atau melihat ulasan lain.

## 5. Daftar aspek dan definisinya

### Kegiatan (kecocokan tempat untuk suatu aktivitas)

Isi aspek ini jika ulasan menyebut aktivitasnya secara langsung atau lewat kata yang jelas menunjuk ke aktivitas itu.

| Aspek | Dimaksud | Contoh petunjuk | Bukan |
|---|---|---|---|
| `hangout` | Nongkrong santai dan ngobrol lama bersama teman | nongkrong, nongki, ngumpul, ngobrol bareng teman, hangout | rapat formal, belajar serius |
| `kerja` | Bekerja dengan laptop atau work from cafe | wfc, wfh, kerja, ngelaptop, kerja remote, kerjain deadline | sekadar mampir minum |
| `belajar` | Membaca, mengerjakan tugas, skripsi, atau belajar | nugas, belajar, baca buku, skripsian, ngerjain tugas | ngobrol santai |
| `meeting` | Pertemuan terencana berkelompok | meeting, rapat, diskusi tim, arisan, presentasi | nongkrong perorangan |
| `keluarga` | Kunjungan bersama keluarga lintas usia | keluarga, orang tua, ortu, kumpul keluarga | semata-mata nongkrong teman |
| `photogenic` | Tempat untuk berfoto atau menikmati visual interior | spot foto, instagramable, estetik, aesthetic, bagus buat foto | tempat gelap atau kumuh |

### Fasilitas dan suasana

| Aspek | Dimaksud |
|---|---|
| `wifi_kencang` | Kualitas Wi-Fi atau internet (cepat, stabil, lemot, putus, tidak ada) |
| `banyak_colokan_terminal` | Ketersediaan colokan atau stopkontak untuk mengisi daya |
| `suasana_tenang` | Ketenangan: tenang, sepi, tidak berisik, kondusif, atau sebaliknya bising dan ramai mengganggu |
| `ruangan_dingin` | Suhu ruangan: AC dingin, sejuk, adem (suhu), atau sebaliknya panas dan gerah |
| `area_outdoor` | Area luar ruangan: outdoor, semi outdoor, rooftop, teras, taman |
| `smoking_area` | Area atau aturan merokok: smoking room, boleh merokok, atau asap rokok mengganggu |
| `parkir_luas` | Parkir mobil atau motor (luas, mudah, aman, atau sempit dan susah) |
| `toilet_bersih` | Toilet, WC, atau kamar mandi (bersih, kotor, bau, tidak ada) |
| `musholla` | Musholla atau tempat salat (ada, bersih, nyaman, kecil, tidak ada) |
| `ramah_anak` | Kesesuaian untuk anak: area bermain, playground, kursi bayi, menu anak, aman untuk anak |
| `makanan_berat` | Menu makanan berat: nasi, mie, pasta, steak, rice bowl, dan sejenisnya |
| `dessert` | Dessert dan kue: cake, cheesecake, pastry, brownies, es krim, dan sejenisnya |

**Penting:** rasa kopi, pelayanan, dan harga **tidak** dilabeli pada tahap ini. Jika ulasan hanya membahas hal itu ("kopinya enak, pelayanannya ramah"), biarkan semua kolom kosong. Itu bukan `tidak_jelas`.

## 6. Aturan polaritas

| Nilai | Kapan dipakai |
|---|---|
| `+` | Ulasan menyatakan aspek itu terpenuhi, baik, atau cocok. Untuk fasilitas, menyebut fasilitas itu **ada** tanpa keluhan juga `+` ("ada musholla"). |
| `-` | Ulasan menyatakan aspek itu tidak terpenuhi, buruk, atau tidak cocok ("tidak ada colokan", "parkirnya sempit"). |
| `0` | (a) Aspek disebut tanpa penilaian ("parkiran ada di belakang gedung"). (b) Penilaian bercampur untuk **aspek yang sama** ("ada musholla tapi kecil"). |

Aturan khusus:

1. **Kalimat kontras ("tapi", "namun", "sayangnya").** Nilai setiap aspek sendiri-sendiri. "Tempatnya bagus buat foto tapi parkirnya sempit" berarti `photogenic +` dan `parkir_luas -`.
2. **Penyangkalan.** "Tidak ada colokan" berarti negatif untuk colokan. "Tidak berisik" berarti positif untuk ketenangan.
3. **Perbandingan.** "Lebih tenang dari kafe sebelah" berarti `suasana_tenang +`.
4. **Sarkasme.** Nilai maksud sebenarnya. "Wi-Fi-nya 'cepat' banget, buka satu halaman 10 menit" berarti `wifi_kencang -`.
5. **Harapan ("semoga ada colokan lagi").** Isi `-` hanya jika jelas menyiratkan kekurangan. Jika ragu, isi `0` dan jelaskan di `catatan`.
6. **Penegas dan emoji** ("banget", "bgt", jempol, tanda seru) memperkuat arah, tetapi tidak mengubah `+` atau `-` menjadi nilai lain.
7. **Dua aspek dalam satu pernyataan.** "Cocok buat nongkrong dan nugas" berarti `hangout +` dan `belajar +`.

## 7. Aspek yang mudah tertukar

| Situasi | Keputusan |
|---|---|
| "adem", "sejuk", "dingin", "AC" | `ruangan_dingin` |
| "tenang", "sepi", "tidak berisik", "kondusif", "bising" | `suasana_tenang` |
| "adem" tanpa konteks suhu atau ketenangan | `ruangan_dingin`; jika jelas bermakna damai, `suasana_tenang`. Beri `catatan`. |
| Menyebut "anak", playground, kursi bayi | `ramah_anak` |
| Menyebut "keluarga", "orang tua", "ortu" | `keluarga` |
| "Bawa anak sekeluarga" (keduanya tersebut) | `keluarga` dan `ramah_anak` |
| "Nugas", "skripsian" | `belajar` (bukan `kerja`) |
| "Wfc", "wfh", "kerja remote" | `kerja` (bukan `belajar`) |
| Wi-Fi atau colokan saja, tanpa menyebut kegiatan | Isi `wifi_kencang` atau `banyak_colokan_terminal` saja; jangan isi `kerja` |
| Menyebut area luar ruangan | `area_outdoor`; panasnya area itu tetap `area_outdoor`, bukan `ruangan_dingin` |

## 8. Kapan memakai `tidak_jelas`

Isi `1` hanya jika ulasan:

- tidak dapat dipahami (teks terpotong, simbol saja, bahasa yang tidak Anda kuasai), atau
- tidak menyangkut kedai (spam, iklan, membahas tempat lain).

Ulasan pendek seperti "mantap" atau "kopinya enak" **bukan** `tidak_jelas`. Semua kolom aspek dikosongkan saja.

## 9. Contoh berlabel

Contoh berikut buatan sendiri untuk ilustrasi dan bukan bagian dari lembar kerja Anda.

| Ulasan | Label |
|---|---|
| "Wifinya kencang, banyak colokan, enak banget buat nugas seharian." | `wifi_kencang +`, `banyak_colokan_terminal +`, `belajar +` |
| "Tempatnya bagus buat foto tapi parkirnya sempit banget." | `photogenic +`, `parkir_luas -` |
| "Ada musholla tapi kecil." | `musholla 0` |
| "Colokannya sedikit, susah cari tempat buat ngecas." | `banyak_colokan_terminal -` |
| "Tenang, nggak berisik, cocok buat baca buku." | `suasana_tenang +`, `belajar +` |
| "Sekarang kalau sore berisik banget, nggak bisa fokus kerja." | `suasana_tenang -`, `kerja -` |
| "Kopinya enak, pelayanannya ramah." | semua kosong |
| "Parkiran ada di belakang gedung." | `parkir_luas 0` |
| "AC-nya dingin banget, adem." | `ruangan_dingin +` |
| "Nggak ada area merokok, jadi asap rokok kemana-mana di dalam." | `smoking_area -` |
| "Cocok buat kumpul keluarga, anak-anak betah ada area bermain." | `keluarga +`, `ramah_anak +` |
| "Wi-Fi-nya 'cepat' banget, buka satu halaman 10 menit." | `wifi_kencang -` |

## 10. Menjaga kualitas

- Sebagian ulasan muncul **dua kali** dengan nomor berbeda. Isi seperti biasa dan **jangan** mencari jawaban sebelumnya.
- Jika ragu antara dua label, pilih yang menurut pembaca rata-rata paling mungkin, lalu jelaskan di `catatan`. Jangan membiarkan sel kosong hanya karena ragu.
- Jangan berdiskusi dengan anotator lain di tahap utama. Perbedaan pendapat itu justru data yang berguna.
- Jika bertemu kata atau dialek yang tidak dipahami, tulis di `catatan` kata itu.
- Selalu pakai pedoman versi terbaru yang dibagikan setelah kalibrasi.

## 11. Privasi dan etika

Ulasan berasal dari ulasan publik. Nama pengulas sudah dihapus dari lembar kerja. Mohon:

- tidak menyebarkan lembar kerja atau isinya,
- tidak mencoba mengenali atau mencari pengulas,
- menyimpan berkas di perangkat pribadi dan menghapusnya setelah penelitian selesai bila diminta.

## 12. Daftar periksa sebelum mengirim

- [ ] Semua baris sudah diperiksa (kolom aspek kosong untuk aspek yang tidak disebut adalah hal yang wajar).
- [ ] Isi kolom aspek hanya `+`, `-`, `0`, atau kosong. Tidak ada tulisan lain.
- [ ] `tidak_jelas` hanya berisi `1` atau kosong.
- [ ] Bagian yang meragukan sudah diberi `catatan`.
- [ ] Berkas disimpan dengan nama aslinya (`annotator_X.csv`) dalam format CSV.
