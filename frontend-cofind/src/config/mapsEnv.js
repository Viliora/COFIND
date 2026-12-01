/** Konfigurasi peta — baca env Vite di satu tempat (jangan hardcode key). */

export const GOOGLE_MAPS_API_KEY = String(import.meta.env.VITE_GOOGLE_MAPS_API_KEY || '').trim();

export const googleMapsConfigured = GOOGLE_MAPS_API_KEY.length > 0;

/** Pusat default (Pontianak) bila belum ada lokasi pengguna atau koordinat toko. */
export const DEFAULT_MAP_CENTER = { lat: -0.0263, lng: 109.3425 };
