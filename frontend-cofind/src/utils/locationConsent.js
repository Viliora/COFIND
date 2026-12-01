/**
 * Persetujuan memakai lokasi di beranda.
 * - 'granted'  : disimpan di localStorage (tidak ditanya lagi, termasuk saat meminta rekomendasi).
 * - 'declined' : disimpan di sessionStorage (tidak ditanya ulang di sesi ini; fitur rekomendasi
 *                tetap menanyakan per permintaan lewat dialog pilihan lokasi).
 */

const KEY = 'cofind:location-consent';

export const LOCATION_CONSENT_GRANTED = 'granted';
export const LOCATION_CONSENT_DECLINED = 'declined';

function safe(fn, fallback = null) {
  try {
    return fn();
  } catch {
    return fallback;
  }
}

export function readLocationConsent() {
  if (typeof window === 'undefined') return null;
  if (safe(() => window.localStorage.getItem(KEY)) === LOCATION_CONSENT_GRANTED) {
    return LOCATION_CONSENT_GRANTED;
  }
  if (safe(() => window.sessionStorage.getItem(KEY)) === LOCATION_CONSENT_DECLINED) {
    return LOCATION_CONSENT_DECLINED;
  }
  return null;
}

export function writeLocationConsent(value) {
  if (typeof window === 'undefined') return;
  safe(() => window.localStorage.removeItem(KEY));
  safe(() => window.sessionStorage.removeItem(KEY));
  if (value === LOCATION_CONSENT_GRANTED) {
    safe(() => window.localStorage.setItem(KEY, value));
  } else if (value === LOCATION_CONSENT_DECLINED) {
    safe(() => window.sessionStorage.setItem(KEY, value));
  }
}
