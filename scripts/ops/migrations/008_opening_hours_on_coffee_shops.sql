-- Pindahkan jam operasional ke coffee_shops (1:1 teks tampilan), hapus tabel opening_hours.
-- Aman dijalankan ulang: kolom IF NOT EXISTS, backfill hanya jika opening_hours masih ada.

ALTER TABLE coffee_shops
  ADD COLUMN IF NOT EXISTS opening_hours_display text NOT NULL DEFAULT '';

DO $$
BEGIN
  IF to_regclass('public.opening_hours') IS NOT NULL THEN
    UPDATE coffee_shops c
    SET opening_hours_display = COALESCE(NULLIF(TRIM(o.hours_display), ''), '')
    FROM opening_hours o
    WHERE c.place_id = o.place_id;

    DROP TABLE opening_hours;
  END IF;
END $$;
