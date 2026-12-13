/**
 * Pencatat event penggunaan (klik rute, buka detail toko, dst.) ke POST /api/events.
 *
 * Aturan: tidak pernah melempar error dan tidak pernah menunda UI. Event diantrekan
 * sebentar lalu dikirim sekaligus; saat tab disembunyikan / ditutup antrean langsung
 * dikirim dengan `keepalive` agar klik yang membuka tab baru tidak hilang.
 * Hanya kirim id dan angka: jangan pernah teks bebas pengguna.
 */
import { API_BASE } from '../config/apiBase';
import { authService } from './authService';

const ANON_ID_KEY = 'cofind_anon_id';
const APP_OPEN_SENT_KEY = 'cofind_app_open_sent';
const FLUSH_DELAY_MS = 2000;
const MAX_BATCH = 20;

let queue = [];
let timer = null;
let listenersAttached = false;

function randomId() {
  try {
    if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  } catch {
    // jatuh ke id acak sederhana di bawah
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

/** Id acak per browser (bukan data pribadi) agar kunjungan tamu bisa dikelompokkan. */
function getAnonId() {
  try {
    let id = localStorage.getItem(ANON_ID_KEY);
    if (!id) {
      id = randomId();
      localStorage.setItem(ANON_ID_KEY, id);
    }
    return id;
  } catch {
    return null;
  }
}

export function flushEvents() {
  if (timer) {
    clearTimeout(timer);
    timer = null;
  }
  while (queue.length > 0) {
    const events = queue.splice(0, MAX_BATCH);
    try {
      fetch(`${API_BASE}/api/events`, {
        method: 'POST',
        headers: authService.getAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ anon_id: getAnonId(), events }),
        keepalive: true,
      }).catch(() => {});
    } catch {
      // telemetri tidak boleh mengganggu halaman
    }
  }
}

function attachFlushListeners() {
  if (listenersAttached || typeof window === 'undefined') return;
  listenersAttached = true;
  window.addEventListener('pagehide', flushEvents);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushEvents();
  });
}

/**
 * @param {string} name  salah satu nama event di allow-list backend (features/events.py)
 * @param {{place_id?: string, run_id?: string, [prop: string]: string|number|boolean}} data
 */
export function trackEvent(name, data = {}) {
  try {
    const { place_id: placeId, run_id: runId, ...props } = data || {};
    const event = { name };
    if (placeId) event.place_id = String(placeId);
    if (runId) event.run_id = String(runId);
    if (Object.keys(props).length > 0) event.props = props;
    queue.push(event);
    attachFlushListeners();
    if (queue.length >= MAX_BATCH) flushEvents();
    else if (!timer) timer = setTimeout(flushEvents, FLUSH_DELAY_MS);
  } catch {
    // abaikan
  }
}

/** Satu `app_open` per sesi browser; halaman admin tidak dihitung sebagai pemakaian. */
export function trackAppOpenOnce() {
  try {
    const path = window.location.pathname;
    if (path.startsWith('/admin') || sessionStorage.getItem(APP_OPEN_SENT_KEY)) return;
    sessionStorage.setItem(APP_OPEN_SENT_KEY, '1');
    trackEvent('app_open', { path });
  } catch {
    // abaikan
  }
}
