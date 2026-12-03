// Cache katalog coffee shop di localStorage (stale-while-revalidate).
// Beranda menampilkan katalog tersimpan seketika, lalu menyegarkannya dari server di latar belakang.

const STORAGE_KEY = 'cofind_catalog_v1';
const MAX_STALE_MS = 24 * 60 * 60 * 1000;

export function readCatalogCache() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const entry = JSON.parse(raw);
    const result = entry?.result;
    if (!entry?.at || Date.now() - entry.at > MAX_STALE_MS) return null;
    if (result?.status !== 'success' || !Array.isArray(result.data) || !result.data.length) return null;
    return result;
  } catch {
    return null;
  }
}

export function writeCatalogCache(result) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ at: Date.now(), result }));
  } catch {
    // Kuota penuh / mode privat: abaikan, cache hanyalah optimasi.
  }
}

export function clearCatalogCache() {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // abaikan
  }
}
