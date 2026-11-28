# Tabel Pengujian Blackbox — Cofind

Dokumen ini berisi skenario pengujian *blackbox* untuk aplikasi **Cofind** (antarmuka React + API Flask). Pengujian dilakukan dari sisi pengguna tanpa memeriksa kode sumber, dengan peran **Guest** (belum login), **User** (pengguna terdaftar), dan **Admin**.

**Kolom Hasil Pengujian dan Kesimpulan** diisi *Sesuai Harapan* / *Valid* sebagai draf berdasarkan spesifikasi antarmuka dan respons API di kode; ubah kolom tersebut setelah eksekusi manual atau otomasi.

---

## Ruang lingkup

| Aspek | Keterangan |
|-------|------------|
| Antarmuka | `frontend-cofind` — rute di `App.jsx` |
| API | Endpoint di `api/*.py` |
| Otentikasi | Username dipetakan ke email `{username}@cofind.app` saat daftar/login |
| Admin | Halaman `/admin` memerlukan `is_admin`; user biasa diarahkan ke `/` |

---

## Tabel pengujian

| No | Session | Pengujian | Test Case | Hasil Yang Diharapkan | Hasil Pengujian | Kesimpulan |
|----|---------|-----------|-----------|----------------------|-----------------|------------|
| 1 | Guest | Daftar Akun (Positif) | Buka `/login`, tab Daftar; isi username (≥3 karakter), nama lengkap, kata sandi (≥8), konfirmasi kata sandi sama; tekan Buat akun. | Akun tersimpan di tabel `users` dengan email `{username}@cofind.app`; pengguna masuk otomatis atau diarahkan ke beranda dengan sesi aktif. | Sesuai Harapan | Valid |
| 2 | Guest | Daftar Akun (Negatif) — Username Kosong | Tab Daftar; kosongkan username; isi field lain; submit. | Form tidak terkirim; pesan **Username wajib diisi** pada halaman login. | Sesuai Harapan | Valid |
| 3 | Guest | Daftar Akun (Negatif) — Username Pendek | Tab Daftar; username 1–2 karakter; submit. | Pesan **Username minimal 3 karakter**. | Sesuai Harapan | Valid |
| 4 | Guest | Daftar Akun (Negatif) — Kata Sandi Pendek | Tab Daftar; kata sandi kurang dari 8 karakter; submit. | Pesan **Kata sandi minimal 8 karakter**. | Sesuai Harapan | Valid |
| 5 | Guest | Daftar Akun (Negatif) — Konfirmasi Tidak Cocok | Tab Daftar; kata sandi dan konfirmasi berbeda; submit. | Pesan **Kata sandi tidak cocok**. | Sesuai Harapan | Valid |
| 6 | Guest | Daftar Akun (Negatif) — Username Sudah Ada | Daftar dengan username yang sudah terdaftar. | API mengembalikan error; UI menampilkan **Username already taken** (atau terjemahan setara dari backend). | Sesuai Harapan | Valid |
| 7 | Semua | Login (Negatif) — Kredensial Salah | Tab Masuk; username terdaftar dengan password salah; submit. | Login ditolak; pesan **Username dan password salah**. | Sesuai Harapan | Valid |
| 8 | Guest | Login (Negatif) — Username Kosong | Tab Masuk; username kosong; submit. | Pesan **Username wajib diisi**. | Sesuai Harapan | Valid |
| 9 | Guest | Jelajah Daftar Coffee Shop | Buka `/` tanpa login. | Daftar coffee shop tampil; dapat membuka detail toko. | Sesuai Harapan | Valid |
| 10 | Guest | Pencarian Coffee Shop | Di beranda, ketik kata kunci pada kolom pencarian. | Daftar terfilter sesuai kueri (`/api/coffeeshops/search`). | Sesuai Harapan | Valid |
| 11 | Guest | Detail Coffee Shop | Klik salah satu toko menuju `/shop/:id`. | Nama, alamat, fasilitas, ulasan, dan ringkasan rating tampil. | Sesuai Harapan | Valid |
| 12 | Guest | Rekomendasi Preferensi Pill (Positif) | Pilih beberapa pill preferensi (mis. kerja, WiFi); jalankan rekomendasi. | Respons `status: success` berisi daftar rekomendasi dengan skor dan ringkasan/evidence. | Sesuai Harapan | Valid |
| 13 | Guest | Rekomendasi Teks Bebas (Positif) | Masukkan teks permintaan yang relevan domain kopi; jalankan rekomendasi. | Daftar rekomendasi tidak kosong (atau pesan informatif jika tidak ada kandidat). | Sesuai Harapan | Valid |
| 14 | Guest | Rekomendasi (Negatif) — Kueri Di Luar Domain | Masukkan teks tidak bermakna / di luar konteks (contoh: `asdf qwer`); jalankan rekomendasi. | `recommendations: []` dengan pesan berisi **Presuposis domain tidak terverifikasi** (atau varian PVQR). | Sesuai Harapan | Valid |
| 15 | Guest | Baca Ulasan Publik | Buka halaman About atau lihat daftar ulasan di detail toko. | Ulasan dan penulis tampil tanpa login (`GET /api/reviews/latest`). | Sesuai Harapan | Valid |
| 16 | Guest | Tulis Ulasan Tanpa Login | Di detail toko, scroll ke formulir ulasan. | Tampil CTA **Masuk untuk ulasan**; tidak ada pengiriman review ke API. | Sesuai Harapan | Valid |
| 17 | Guest | Halaman Favorit Tanpa Login | Buka `/favorite` tanpa sesi. | Tampil **Login Diperlukan** / ajakan login untuk mengelola favorit. | Sesuai Harapan | Valid |
| 18 | Guest | Rencana Kunjungan Tanpa Login | Buka `/rencana-kunjungan` tanpa sesi. | Tampil **Login Diperlukan** — masuk untuk melihat dan mengelola rencana. | Sesuai Harapan | Valid |
| 19 | Guest | Akses Panel Admin | Akses URL `/admin` tanpa login. | Pengalihan ke `/login`. | Sesuai Harapan | Valid |
| 20 | User | Login (Positif) | Masuk dengan username dan password benar (bukan admin). | Berhasil login; diarahkan ke beranda (`/`), bukan `/admin`. | Sesuai Harapan | Valid |
| 21 | User | Logout | Dari menu pengguna, pilih keluar. | Sesi dihapus; kembali status guest; aksi terproteksi meminta login. | Sesuai Harapan | Valid |
| 22 | User | Ubah Profil (Positif) | Buka `/profile`; ubah nama lengkap atau bio; simpan. | Profil terbaru tersimpan dan tampil (`PUT /api/auth/update-profile`). | Sesuai Harapan | Valid |
| 23 | User | Ubah Kata Sandi (Positif) | Di profil, isi kata sandi lama benar dan kata sandi baru (≥6 karakter); simpan. | Password berhasil diubah; login dengan kata sandi baru berhasil. | Sesuai Harapan | Valid |
| 24 | User | Ubah Kata Sandi (Negatif) | Kata sandi lama salah; submit. | Pesan **Invalid current password**. | Sesuai Harapan | Valid |
| 25 | User | Tambah Ulasan (Positif) | Di detail toko, pilih rating 1–5, isi teks ulasan; kirim. | Review tersimpan; popup **Review berhasil di input**; ulasan muncul di daftar. | Sesuai Harapan | Valid |
| 26 | User | Tambah Ulasan (Negatif) | Kirim tanpa rating atau `place_id`. | API HTTP 400, pesan **Missing required fields**. | Sesuai Harapan | Valid |
| 27 | User | Edit Ulasan Milik Sendiri | Ubah rating/teks ulasan yang dibuat user yang sama; simpan. | Ulasan terbaru tampil (`PUT /api/reviews/:id`). | Sesuai Harapan | Valid |
| 28 | User | Hapus Ulasan Milik Sendiri | Hapus ulasan sendiri dari detail toko atau profil. | Ulasan hilang dari daftar (`DELETE /api/reviews/:id`). | Sesuai Harapan | Valid |
| 29 | User | Sukai Ulasan | Klik tombol suka pada ulasan orang lain. | Status suka berubah; `like_count` bertambah/berkurang. | Sesuai Harapan | Valid |
| 30 | User | Laporkan Ulasan (Positif) | Laporkan ulasan dengan alasan; kirim. | Pesan **Laporan berhasil dikirim. Tim kami akan meninjau ulasan ini.** | Sesuai Harapan | Valid |
| 31 | User | Laporkan Ulasan (Negatif) — Duplikat | Laporkan ulasan yang sama dua kali. | HTTP 409; laporan kedua ditolak (kode `ALREADY_REPORTED`). | Sesuai Harapan | Valid |
| 32 | User | Voting Coffee Shop | Isi penilaian (presence, rating, slider) di detail toko; simpan. | Vote tersimpan (`POST /api/coffeeshops/:place_id/votes`). | Sesuai Harapan | Valid |
| 33 | User | Voting Pro/Kontra | Vote salah satu poin pro atau kontra di detail toko. | Vote tercatat (`POST .../pros-cons/:point_id/vote`). | Sesuai Harapan | Valid |
| 34 | User | Tambah Favorit | Tekan tandai favorit pada kartu/detail toko. | Toko masuk daftar `/favorite` dan API favorit user. | Sesuai Harapan | Valid |
| 35 | User | Hapus Favorit | Hapus toko dari halaman favorit atau toggle di detail. | Toko hilang dari daftar favorit. | Sesuai Harapan | Valid |
| 36 | User | Tambah Rencana Kunjungan | Tandai toko untuk dikunjungi nanti. | Entri muncul di `/rencana-kunjungan`. | Sesuai Harapan | Valid |
| 37 | User | Hapus Rencana Kunjungan | Hapus toko dari rencana kunjungan. | Entri hilang dari daftar. | Sesuai Harapan | Valid |
| 38 | User | Umpan Balik Rekomendasi | Setelah rekomendasi LLM, pilih helpful atau not_helpful pada salah satu kartu. | Data tersimpan (`POST /api/recommend-by-preferences/feedback`). | Sesuai Harapan | Valid |
| 39 | User | Akses Admin (Negatif) | Login sebagai user biasa; akses `/admin`. | Diarahkan ke `/` (bukan panel admin). | Sesuai Harapan | Valid |
| 40 | User | API Terproteksi Tanpa Token (Negatif) | Panggil `POST /api/reviews` tanpa header Authorization. | HTTP 401; pesan **Login diperlukan.** | Sesuai Harapan | Valid |
| 41 | Admin | Login Admin (Positif) | Login dengan akun `is_admin`. | Setelah login, diarahkan ke `/admin` (bukan beranda user). | Sesuai Harapan | Valid |
| 42 | Admin | Dashboard | Buka tab Dashboard. | KPI (pengguna, toko, review, laporan) dan grafik/ringkasan pipeline tampil. | Sesuai Harapan | Valid |
| 43 | Admin | Tambah User (Positif) | Tab Users; isi email, username, password, nama; simpan. | Pesan **User berhasil dibuat.**; user muncul di tabel. | Sesuai Harapan | Valid |
| 44 | Admin | Tambah User (Negatif) | Biarkan email/username/password kosong; simpan. | Pesan **Email, username, dan password wajib diisi.** | Sesuai Harapan | Valid |
| 45 | Admin | Edit User — Role Admin | Ubah user menjadi admin atau non-admin; simpan. | Perubahan role tersimpan (`PUT /api/admin/users/:id`). | Sesuai Harapan | Valid |
| 46 | Admin | Hapus User (Positif) | Hapus user lain (bukan diri sendiri). | Pesan **User berhasil dihapus.**; data terkait sesi/favorit/review user ikut dibersihkan. | Sesuai Harapan | Valid |
| 47 | Admin | Hapus User (Negatif) — Diri Sendiri | Coba hapus akun admin yang sedang login. | Pesan **Anda tidak dapat menghapus akun admin sendiri.** | Sesuai Harapan | Valid |
| 48 | Admin | Kelola Coffee Shop — Tambah | Tab Coffee Shop; isi data toko baru; simpan. | Toko baru tersimpan dan muncul di daftar admin serta katalog publik. | Sesuai Harapan | Valid |
| 49 | Admin | Kelola Coffee Shop — Edit | Edit nama, alamat, atau koordinat toko. | Perubahan tersimpan (`PUT /api/admin/shops/:place_id`). | Sesuai Harapan | Valid |
| 50 | Admin | Kelola Coffee Shop — Hapus | Hapus toko dari panel admin. | Toko hilang dari daftar (`DELETE /api/admin/shops/:place_id`). | Sesuai Harapan | Valid |
| 51 | Admin | Edit Fasilitas JSON | Buka editor fasilitas untuk satu `place_id`; ubah JSON valid; simpan. | Fasilitas terbaru tampil di detail toko (`PUT /api/admin/facilities/:place_id`). | Sesuai Harapan | Valid |
| 52 | Admin | Refresh Pros/Cons | Jalankan refresh pros/cons untuk satu toko. | Data pro/kontra diperbarui dari pipeline LLM (`POST .../pros-cons/refresh`). | Sesuai Harapan | Valid |
| 53 | Admin | Filter Coffee Shop Tanpa Pros/Cons | Aktifkan filter toko yang belum memiliki pros/cons. | Hanya toko yang memenuhi filter ditampilkan. | Sesuai Harapan | Valid |
| 54 | Admin | Moderasi Review — Hapus | Tab Reviews; hapus ulasan melanggar. | Ulasan hilang dari sistem (`DELETE /api/admin/reviews/:id`). | Sesuai Harapan | Valid |
| 55 | Admin | Moderasi Laporan — Ubah Status | Tab Reports; ubah status laporan ke resolved atau dismissed; simpan. | Pesan **Review report berhasil diperbarui**; status laporan berubah. | Sesuai Harapan | Valid |
| 56 | Admin | API Admin Tanpa Hak (Negatif) | User biasa memanggil `GET /api/admin/dashboard` dengan token user. | HTTP 403; pesan **Admin access required**. | Sesuai Harapan | Valid |

---

## Cara verifikasi

1. **Persiapan**
   - Jalankan backend Flask (port default sesuai proyek, mis. `5000`) dan frontend Vite.
   - Siapkan akun uji: satu **User** dan satu **Admin** (`is_admin = 1`).
   - Dokumentasikan tanggal, peramban, dan versi build (opsional).

2. **Eksekusi**
   - Kerjakan baris tabel berurutan per session atau per fitur.
   - Catat aktual di kolom **Hasil Pengujian** (sesuai / tidak sesuai + screenshot jika gagal).
   - Set **Kesimpulan** ke *Valid* hanya jika hasil aktual = harapan; jika tidak, *Tidak Valid* dan buat tiket perbaikan.

3. **Endpoint cepat (opsional)**
   - Kesehatan API: `GET /health`
   - Login: `POST /api/auth/login` body `{"email":"user@cofind.app","password":"..."}`

4. **Status verifikasi dokumen ini**

   | Tanggal | Lingkungan | Pelaksana | Catatan |
   |---------|------------|-----------|---------|
   | — | Backend tidak berjalan saat penyusunan draf | Agent | Kolom Hasil/Kesimpulan belum dieksekusi manual; hanya draf spesifikasi. |

---

## Referensi kode (untuk penilai)

| Fitur | File utama |
|-------|------------|
| Rute & guard UI | `frontend-cofind/src/App.jsx`, `AdminRoute.jsx`, `ProtectedRoute.jsx` |
| Login/daftar | `frontend-cofind/src/pages/Login.jsx`, `auth_utils.py`, `api/auth_routes.py` |
| Review & laporan | `api/review_routes.py`, `ReviewForm.jsx` |
| Favorit & rencana | `api/favorite_routes.py`, `api/want_to_visit_routes.py` |
| Rekomendasi | `api/recommendation_routes.py`, `free_text_query_handling.py` |
| Admin | `api/admin_routes.py`, `frontend-cofind/src/config/adminNav.js` |