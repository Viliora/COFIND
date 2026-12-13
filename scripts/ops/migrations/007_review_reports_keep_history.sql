-- Riwayat moderasi tidak ikut hilang saat ulasannya dihapus.
-- Sebelum: review_reports.review_id NOT NULL + FK ON DELETE CASCADE, sehingga menghapus ulasan
-- (oleh admin, oleh penulisnya, atau ikut terhapus bersama akun) juga menghapus laporannya.
-- Sesudah: laporan menyimpan cuplikan ulasan, dan review_id menjadi NULL saat ulasan dihapus.
-- Kode membaca cuplikan lewat COALESCE(r.x, rr.x_snapshot) di api/admin_routes.py.
-- Jalankan: python scripts/ops/run_pgvector_migration.py 007_review_reports_keep_history.sql
-- (runner memecah per titik koma; jangan pakai blok DO $$ di file ini)

ALTER TABLE public.review_reports ADD COLUMN IF NOT EXISTS review_text_snapshot TEXT;
ALTER TABLE public.review_reports ADD COLUMN IF NOT EXISTS review_rating_snapshot DOUBLE PRECISION;
ALTER TABLE public.review_reports ADD COLUMN IF NOT EXISTS review_place_id_snapshot TEXT;

UPDATE public.review_reports rr
SET review_text_snapshot = COALESCE(rr.review_text_snapshot, r.review_text),
    review_rating_snapshot = COALESCE(rr.review_rating_snapshot, r.rating),
    review_place_id_snapshot = COALESCE(rr.review_place_id_snapshot, r.place_id)
FROM public.reviews r
WHERE r.id = rr.review_id;

ALTER TABLE public.review_reports ALTER COLUMN review_id DROP NOT NULL;

ALTER TABLE public.review_reports DROP CONSTRAINT IF EXISTS review_reports_review_id_fkey;
ALTER TABLE public.review_reports
    ADD CONSTRAINT review_reports_review_id_fkey
    FOREIGN KEY (review_id) REFERENCES public.reviews(id) ON DELETE SET NULL;
