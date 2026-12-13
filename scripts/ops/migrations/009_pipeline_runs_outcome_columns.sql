-- Kolom hasil akhir pipeline rekomendasi (dipakai core/telemetry.py).
-- Sebelumnya dibuat saat aplikasi start; sekarang lewat migrasi ini.
ALTER TABLE recommendation_pipeline_runs ADD COLUMN IF NOT EXISTS input_mode TEXT;
ALTER TABLE recommendation_pipeline_runs ADD COLUMN IF NOT EXISTS query_text TEXT;
ALTER TABLE recommendation_pipeline_runs ADD COLUMN IF NOT EXISTS outcome_reason TEXT;
ALTER TABLE recommendation_pipeline_runs ADD COLUMN IF NOT EXISTS delivered_place_ids TEXT;
