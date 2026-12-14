# Data korpus coffee shop Pontianak

Cara korpus penelitian dibentuk (pemilihan toko) dan komposisinya (distribusi ulasan per bintang).
Skrip pengambilan data ada di `scripts/ingest/`.

## 1. Pemilihan toko

- **Target:** 50 toko di database: 15 yang sudah ada + 35 baru dari staging JSON.
- **Ulasan:** 5 ulasan Google per toko baru (batas Place Details API).
- Label "modern" tidak tersedia di Places API. Pemilihan memakai gabungan text search multi-kueri,
  filter geografis Pontianak, tier di bawah, dan audit lewat field `selection_notes` / `discovery_raw`.

| Tier | Kriteria |
|---|---|
| `hidden_gem` | Rating ≥ 4.9, 50 ≤ ulasan < 200 |
| `modern_specialty` | Rating ≥ 4.5, 50 ≤ ulasan < 400, nama specialty |
| `research_diverse` | Rating ≥ 4.3, ulasan ≥ 50, mengisi kuota variasi |

Semua kandidat wajib `total_reviews ≥ 50` (default skrip discovery). Dedupe: `place_id` tidak boleh
sudah ada di `coffee_shops`; maksimal 2 cabang per brand (kunci brand dari nama).

## 2. Alur data (JSON dulu, DB belakangan)

```bash
# 1. Discovery + enrichment (butuh GOOGLE_PLACES_API_KEY di .env)
python scripts/ingest/places/discover_pontianak_coffee.py --dry-run
python scripts/ingest/places/discover_pontianak_coffee.py --target 35 -o data/pontianak_coffee_new_staging.json

# 2. Validasi
python scripts/ingest/places/validate_pontianak_staging.py data/pontianak_coffee_new_staging.json

# 3. Migrasi DB, hanya saat siap
python scripts/ingest/places/import_pontianak_staging.py --dry-run
python scripts/ingest/places/import_pontianak_staging.py
```

Artefak: [`data/pontianak_coffee_discovery_raw.json`](../data/pontianak_coffee_discovery_raw.json)
(pool kandidat + near_miss) dan
[`data/pontianak_coffee_new_staging.json`](../data/pontianak_coffee_new_staging.json) (35 toko +
ulasan untuk impor). Modul API bersama: [`ingest/places_api.py`](../ingest/places_api.py).

**Suplemen (kekinian / prioritas nama):**

```bash
python scripts/ingest/places/append_pontianak_supplement.py --fetch-target 35
```

- Places API New `searchText` + `includedType` (`cafe`, `coffee_shop`); kueri contoh: cafe
  kekinian, coffee shop, cafe modern Pontianak.
- Tanpa `min_reviews`; ulasan Legacy memakai `reviews_sort=newest`.
- Prioritas nama: CW Coffee & Eatery, TOSS cafe, Weng Coffee, Lokale, tumbuh; sisa kuota diisi biasa.
- Hasil digabung ke `pontianak_coffee_new_staging.json` (entri lama tidak dihapus).

## 3. Distribusi ulasan per bintang

> **Usang.** Tabel di bagian ini berasal dari katalog lama (20 toko, 795 ulasan). Per 13 Desember 2026
> katalog aktif berisi 12 toko dan 1.111 ulasan. Buat ulang tabel dari basis data sebelum dikutip di
> skripsi.

Snapshot 2026-11-23. Sumber: tabel `reviews`, rating dibulatkan 1–5, hanya `review_source`
`cofind` dan `google_places` (selaras pipeline rekomendasi). Ulasan diambil dengan pembatasan
jumlah per tingkat bintang (maks 10 per bintang per toko), sehingga distribusi ini bukan
distribusi alami Google.

| Bintang | Jumlah ulasan | % |
|--:|--:|--:|
| 1 | 167 | 21.0% |
| 2 | 95 | 11.9% |
| 3 | 139 | 17.5% |
| 4 | 194 | 24.4% |
| 5 | 200 | 25.2% |
| **Total** | **795** | **100%** |

Toko dengan ≥ 1 ulasan: 20.

| Toko | ★1 | ★2 | ★3 | ★4 | ★5 | Total |
|---|--:|--:|--:|--:|--:|--:|
| Tropic di Merdeka | 10 | 10 | 10 | 10 | 10 | 50 |
| Tropic di Suprapto | 10 | 10 | 10 | 10 | 10 | 50 |
| Upz Coffee Space | 10 | 10 | 10 | 10 | 10 | 50 |
| lokale select - M Sohor | 10 | 10 | 9 | 10 | 10 | 49 |
| Toko Diantara Kopi - Pattimura, 23 | 10 | 6 | 10 | 10 | 10 | 46 |
| Lokale KHW Hasyim | 10 | 5 | 10 | 10 | 10 | 45 |
| tumbuh | 10 | 5 | 10 | 10 | 10 | 45 |
| KOKOTUKU | 10 | 4 | 10 | 10 | 10 | 44 |
| GOFFEE PONTIANAK | 10 | 3 | 10 | 10 | 10 | 43 |
| Tropic di Sepakat II | 10 | 5 | 7 | 10 | 10 | 42 |
| Haruna Cafe | 10 | 3 | 7 | 10 | 10 | 40 |
| Segitiga Coffee | 5 | 5 | 10 | 10 | 10 | 40 |
| Toko Diantara Kopi - Perdana | 10 | 5 | 4 | 10 | 10 | 39 |
| Anomali Coffee & Kitchen - Pontianak | 10 | 4 | 2 | 10 | 10 | 36 |
| Mero Cafe | 10 | 1 | 3 | 10 | 10 | 34 |
| Franco’s Cafe | 1 | 2 | 8 | 10 | 10 | 31 |
| Rice 'N Shine (RnS) | 8 | 4 | 1 | 6 | 10 | 29 |
| NUTRICULA COFFEE | 4 | 1 | 3 | 10 | 10 | 28 |
| Butu Kopi | 6 | 1 | 2 | 8 | 10 | 27 |
| House of Le Gita | 3 | 1 | 3 | 10 | 10 | 27 |

Tabel di atas adalah snapshot per 2026-11-23 dari tabel `reviews`.
