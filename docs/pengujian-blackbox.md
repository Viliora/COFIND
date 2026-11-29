# Pengujian Blackbox Cofind

Uji dari sisi pengguna. Session **Guest**, **User**, **Admin**. Isi **Hasil Pengujian** dan **Kesimpulan** saat sudah diuji manual.

## Tabel

| No | Session | Pengujian | Test Case | Hasil Yang Diharapkan | Hasil Pengujian | Kesimpulan |
|----|---------|-----------|-----------|----------------------|-----------------|------------|
| 1 | Guest | Daftar Akun (Positif) | Mengisi seluruh field daftar dengan data valid lalu menekan Buat akun. | Akun baru tersimpan dan pengguna masuk ke aplikasi. | Sesuai Harapan | Valid |
| 2 | Guest | Daftar Akun (Negatif) | Mengosongkan field wajib atau memasukkan password kurang dari 8 karakter lalu menekan Buat akun. | Sistem menolak dan menampilkan pesan validasi. | Sesuai Harapan | Valid |
| 3 | Semua | Login (Negatif) | Memasukkan username atau password yang salah lalu menekan Masuk. | Sistem menolak login dan menampilkan pesan salah kredensial. | Sesuai Harapan | Valid |
| 4 | User | Login (Positif) | Memasukkan username dan password user yang benar lalu menekan Masuk. | Sistem berhasil login dan mengarahkan ke beranda pengguna. | Sesuai Harapan | Valid |
| 5 | Admin | Login (Positif) | Memasukkan username dan password admin yang benar lalu menekan Masuk. | Sistem berhasil login dan mengarahkan ke halaman Dashboard Admin. | Sesuai Harapan | Valid |
| 6 | User | Logout | Memilih keluar dari menu akun setelah login. | Sesi berakhir dan fitur akun tidak dapat dipakai lagi. | Sesuai Harapan | Valid |
| 7 | Guest | Jelajah Coffee Shop | Membuka beranda tanpa login dan membuka satu detail toko. | Daftar toko dan detail toko tampil dengan benar. | Sesuai Harapan | Valid |
| 8 | Guest | Pencarian Coffee Shop | Mengetik nama coffee shop di kolom pencarian Navbar pada beranda. | Saran toko muncul dan pengguna dapat membuka detail toko. | Sesuai Harapan | Valid |
| 9 | Guest | Baca Ulasan (Negatif) | Membuka bagian ulasan di detail toko tanpa login. | Sistem meminta login atau daftar untuk membaca ulasan. | Sesuai Harapan | Valid |
| 10 | User | Baca Ulasan (Positif) | Login lalu membaca ulasan di detail toko. | Daftar ulasan tampil dan dapat dibaca. | Sesuai Harapan | Valid |
| 11 | Guest | Tulis Ulasan (Negatif) | Membuka blok ulasan di detail toko tanpa login. | Sistem meminta login atau daftar. | Sesuai Harapan | Valid |
| 12 | User | Tulis Ulasan (Positif) | Memberi ulasan di detail toko lalu mengirim. | Ulasan tersimpan dan muncul di daftar ulasan toko. | Sesuai Harapan | Valid |
| 13 | User | Tulis Ulasan (Negatif) | Mengirim ulasan dengan teks kosong. | Sistem menolak dan menampilkan pesan silakan tulis pengalaman Anda. | Sesuai Harapan | Valid |
| 14 | User | Laporkan Ulasan (Positif) | Melaporkan ulasan. | Sistem menyimpan laporan dan menampilkan konfirmasi berhasil. | Sesuai Harapan | Valid |
| 15 | Guest | Favorit (Negatif) | Membuka halaman favorit tanpa login. | Sistem menampilkan bahwa login diperlukan. | Sesuai Harapan | Valid |
| 16 | User | Favorit (Positif) | Menandai coffee shop sebagai favorit lalu membuka halaman favorit. | Toko muncul di daftar favorit pengguna. | Sesuai Harapan | Valid |
| 17 | Guest | Rencana Kunjungan (Negatif) | Membuka halaman rencana kunjungan tanpa login. | Sistem menampilkan bahwa login diperlukan. | Sesuai Harapan | Valid |
| 18 | User | Rencana Kunjungan (Positif) | Menambah coffee shop ke rencana kunjungan lalu membuka halaman rencana. | Toko muncul di daftar rencana kunjungan. | Sesuai Harapan | Valid |
| 19 | Guest | Akses Admin (Negatif) | Membuka halaman admin tanpa login. | Sistem mengarahkan ke halaman masuk. | Sesuai Harapan | Valid |
| 20 | User | Akses Admin (Negatif) | Masuk sebagai user biasa lalu membuka halaman admin. | Sistem mengarahkan kembali ke beranda pengguna. | Sesuai Harapan | Valid |
| 21 | Admin | Dashboard | Membuka tab Dashboard setelah login admin. | Ringkasan metrik dan grafik admin tampil. | Sesuai Harapan | Valid |
| 22 | Admin | Kelola User (Positif) | Menambah user baru dengan data lengkap lalu menyimpan. | User baru tersimpan dan muncul di daftar user. | Sesuai Harapan | Valid |
| 23 | Admin | Kelola User (Negatif) | Menambah user dengan field wajib dikosongkan lalu menyimpan. | Sistem menolak dan menampilkan pesan field wajib. | Sesuai Harapan | Valid |
| 24 | Admin | Kelola Coffee Shop (Positif) | Menambah atau mengubah data coffee shop lalu menyimpan. | Data toko tersimpan dan tampil di katalog. | Sesuai Harapan | Valid |
| 25 | Admin | Moderasi Ulasan (Positif) | Menghapus ulasan dari panel moderasi review. | Ulasan hilang dari tampilan publik. | Sesuai Harapan | Valid |
| 26 | Admin | Moderasi Laporan (Positif) | Mengubah status laporan ulasan menjadi selesai atau ditolak. | Status laporan berubah dan tersimpan. | Sesuai Harapan | Valid |

## Cara uji

Jalankan backend dan frontend. Gunakan satu akun user dan satu akun admin. Isi kolom Hasil Pengujian dan Kesimpulan setelah setiap skenario.