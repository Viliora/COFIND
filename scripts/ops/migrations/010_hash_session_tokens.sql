-- Token sesi kini disimpan sebagai SHA-256 (hex), bukan teks asli (features/auth.py: hash_token).
-- Jalankan SEKALI, tepat setelah backend baru ter-deploy. Sesi lama tetap berlaku.
-- Jangan dijalankan dua kali: hash yang sudah di-hash tidak bisa dicocokkan lagi.
UPDATE sessions
SET token = encode(sha256(convert_to(token, 'UTF8')), 'hex')
WHERE length(token) <> 64 OR token !~ '^[0-9a-f]{64}$';
