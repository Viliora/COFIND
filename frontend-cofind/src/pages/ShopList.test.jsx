// @vitest-environment jsdom
/**
 * Karakterisasi Beranda (ShopList): memuat katalog (fetch, cache, error), modal login,
 * pill + kata kunci, OK -> pilihan lokasi -> stream rekomendasi (sukses, kosong, error,
 * gagal jaringan, tanpa token), sesi rekomendasi terakhir, persetujuan lokasi, See more,
 * dan status offline. HTML + urutan panggilan (fetch, stream, geolokasi, cache) per langkah
 * dikunci di snapshot sebagai jaring pengaman refactor.
 */
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { saveLastRecommendationSession } from '../utils/lastRecommendationSession';
import ShopList from './ShopList';

const calls = [];
const env = {
  auth: { loading: false, user: null },
  token: 'tok',
  cachedCatalog: null,
  recent: false,
  streamQueue: [],
  geo: [],
};

vi.mock('../services/eventTracker', () => ({ trackEvent: vi.fn(), trackAppOpenOnce: vi.fn(), flushEvents: vi.fn() }));
vi.mock('../context/authContext', () => ({ useAuth: () => env.auth }));
vi.mock('../services/authService', () => ({ authService: { getToken: () => env.token } }));
vi.mock('../services/catalogCache', () => ({
  readCatalogCache: () => env.cachedCatalog,
  writeCatalogCache: (result) => calls.push(`writeCatalogCache ${result.data.length}`),
}));
vi.mock('../services/recommendationStream', () => ({
  streamRecommendations: async ({ onProgress, ...args }) => {
    calls.push(`stream ${JSON.stringify(args)}`);
    onProgress({ stage: 'retrieval', percent: 40 });
    const next = env.streamQueue.shift();
    if (next instanceof Error) throw next;
    return typeof next === 'function' ? next() : next;
  },
}));
vi.mock('../utils/imagePreloader', () => ({
  preloadFeaturedImages: async (shops) => calls.push(`preload ${shops.length}`),
}));
vi.mock('../utils/recentlyViewed', () => ({
  getRecentlyViewedWithDetails: (all) => (env.recent ? all.slice(0, 2) : []),
}));

const propsJson = (props) =>
  JSON.stringify(props, (key, value) => (typeof value === 'function' ? `fn:${key}` : value));

vi.mock('../components/ui/LazyFadeIn', () => ({
  default: ({ children, ...props }) => <div data-stub="lazy" data-props={propsJson(props)}>{children}</div>,
}));
vi.mock('../components/ui/PageLoadingShell', () => ({
  default: (props) => <div data-stub="loading-shell" data-props={propsJson(props)} />,
}));
vi.mock('../components/HeroSwiper', () => ({
  default: ({ coffeeShops }) => <div data-stub="hero">{coffeeShops.map((s) => s.place_id).join(',')}</div>,
}));
vi.mock('../components/CoffeeShopCard', async (importOriginal) => ({
  ...(await importOriginal()),
  default: ({ shop }) => <div data-stub="card">{`${shop.place_id}:${shop.name}`}</div>,
}));
vi.mock('../components/CoffeeShopMap', () => ({
  default: (props) => (
    <div data-stub="map" data-props={propsJson({ ...props, coffeeShops: props.coffeeShops.length })}>
      <button type="button" onClick={props.getCurrentLocation}>stub-lokasi-peta</button>
      <button type="button" onClick={() => props.setRadiusMeters(5000)}>stub-radius-5km</button>
    </div>
  ),
}));
vi.mock('../components/RecommendationProgressOverlay', () => ({
  default: (props) => <div data-stub="overlay" data-props={propsJson(props)} />,
}));
vi.mock('../components/RecommendationModal', () => ({
  default: (props) => (
    <div data-stub="rec-modal" data-props={propsJson({ ...props, shopsByKey: Object.keys(props.shopsByKey) })}>
      <button type="button" onClick={props.onClose}>stub-tutup-rekomendasi</button>
    </div>
  ),
}));

function shop(i, rating, reviews, extra = {}) {
  return {
    place_id: `p${i}`,
    name: `Kopi ${i}`,
    address: `Jl. ${i}`,
    rating,
    total_reviews: reviews,
    latitude: -0.03 + i * 0.001,
    longitude: 109.33,
    ...extra,
  };
}

const SHOPS = [
  shop(1, 4.8, 300),
  shop(2, 4.5, 120),
  shop(3, 4.2, 900),
  shop(4, 3.9, 50),
  shop(5, 4.9, 10, { address: '' }),
  shop(6, 4.6, 120),
  shop(7, 0, 0, { latitude: null }),
  shop(8, 4.1, 40),
  shop(9, 4.0, 15),
  shop(10, 3.5, 5),
  shop(11, 4.7, 70),
  shop(12, 4.4, 33, { user_ratings_total: 99, total_reviews: undefined }),
];

const CATALOG = {
  status: 'success',
  data: SHOPS,
  catalog_stats: { total_shops: 12, avg_rating: 4.35, top_rated: 5, total_cofind_reviews: 1234 },
};

let fetchResult;
let root;
let container;
const steps = [];

// Timer palsu: toast 3,2 detik, preload 100 ms, dan timeout katalog 45 detik hanya maju
// lewat flush(ms), sehingga hasil tiap langkah tidak bergantung pada kecepatan mesin.
async function flush(ms = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

function record(step) {
  steps.push({ step, title: document.title, calls: calls.splice(0), html: container.innerHTML });
}

function buttonByText(text) {
  const buttons = [...document.querySelectorAll('button')];
  const found =
    buttons.find((b) => b.textContent.trim() === text) || buttons.find((b) => b.textContent.includes(text));
  if (!found) throw new Error(`tombol "${text}" tidak ditemukan`);
  return found;
}

async function click(el) {
  await act(async () => {
    el.click();
  });
  await flush();
}

async function typeInto(el, value) {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, value);
  await act(async () => {
    el.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await flush();
}

async function renderPage() {
  await act(async () => {
    root.render(
      <MemoryRouter>
        <ShopList />
      </MemoryRouter>,
    );
  });
  await flush();
  await flush(150);
}

beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  calls.length = 0;
  steps.length = 0;
  localStorage.clear();
  sessionStorage.clear();
  Object.assign(env, {
    auth: { loading: false, user: null },
    token: 'tok',
    cachedCatalog: null,
    recent: false,
    streamQueue: [],
    geo: [],
  });
  fetchResult = { ok: true, status: 200, json: async () => CATALOG };
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] });
  vi.setSystemTime(1700000000000);
  vi.spyOn(Date, 'now').mockReturnValue(1700000000000);
  vi.spyOn(console, 'log').mockImplementation(() => {});
  vi.spyOn(console, 'warn').mockImplementation((...args) => calls.push(`warn ${String(args[0])}`));
  vi.spyOn(console, 'error').mockImplementation((...args) => calls.push(`error ${String(args[0])}`));
  globalThis.fetch = vi.fn(async (url, options) => {
    calls.push(`fetch ${url} ${options?.method}`);
    if (fetchResult instanceof Error) throw fetchResult;
    return fetchResult;
  });
  Object.defineProperty(navigator, 'geolocation', {
    configurable: true,
    value: {
      getCurrentPosition: (ok, fail, options) => {
        calls.push(`geo ${JSON.stringify(options)}`);
        const next = env.geo.shift() || { error: 1 };
        if (next.error) fail({ code: next.error });
        else ok({ coords: { latitude: next.lat, longitude: next.lng } });
      },
    },
  });
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

test('tamu: katalog, modal login, persetujuan lokasi, See more, offline', async () => {
  await renderPage();
  record('awal (tamu)');

  await click(buttonByText('Belajar/Baca Buku'));
  record('klik pill -> modal login');
  await act(async () => {
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
  });
  await flush();
  record('Escape menutup modal');

  const keyword = container.querySelector('#free-text-keyword-input');
  await act(async () => keyword.focus());
  await flush();
  record('fokus kata kunci -> modal login teks bebas');
  await click(buttonByText('Tutup'));

  await click(buttonByText('Tidak sekarang'));
  record('tolak persetujuan lokasi');

  await click(buttonByText('stub-lokasi-peta'));
  record('peta: minta lokasi (ditolak browser)');
  env.geo.push({ lat: -0.031, lng: 109.331 });
  await click(buttonByText('stub-lokasi-peta'));
  await click(buttonByText('stub-radius-5km'));
  record('peta: lokasi didapat + radius 5 km');

  await click(buttonByText('See more'));
  record('See more');

  await act(async () => {
    window.dispatchEvent(new Event('offline'));
  });
  record('offline');

  expect(steps).toMatchSnapshot();
});

test('login: sesi terakhir, pill + OK + pilihan lokasi, kata kunci, hasil kosong/error', async () => {
  env.auth = { loading: false, user: { id: 'u1' } };
  env.recent = true;
  saveLastRecommendationSession({
    userId: 'u1',
    recommendations: [{ place_id: 'p1', name: 'Kopi 1' }],
    otherOptions: [{ place_id: 'p2' }],
    confirmedPills: ['kerja'],
    confirmedAttributes: [],
    confirmedSearchKeyword: '',
    totalDurationSeconds: 7,
    intentOpening: 'Untuk kerja:',
  });
  await renderPage();
  record('awal (login, sesi terakhir dipulihkan)');

  await click(buttonByText('Lihat rekomendasi terakhir'));
  record('buka rekomendasi terakhir');
  await click(buttonByText('stub-tutup-rekomendasi'));

  await click(buttonByText('Belajar/Baca Buku'));
  record('pilih pill (beda dari analisis terakhir)');
  await click(buttonByText('OK'));
  record('OK -> modal pilihan lokasi');
  await click(buttonByText('Batal'));
  record('batal pilihan lokasi');

  let resolveStream;
  env.streamQueue.push(
    () =>
      new Promise((resolve) => {
        resolveStream = resolve;
      }),
  );
  await click(buttonByText('OK'));
  await click(buttonByText('Lanjutkan tanpa lokasi'));
  record('tanpa lokasi -> stream berjalan (overlay)');
  await act(async () => {
    resolveStream({
      statusCode: 200,
      body: {
        status: 'success',
        recommendations: [
          { place_id: 'p3', name: 'Kopi 3' },
          { place_id: 'p1', name: 'Kopi 1' },
        ],
        other_options: [{ place_id: 'p9' }],
        intent_opening: ' Buat belajar: ',
        message: 'Sebagian kebutuhan tidak dibahas ulasan.',
      },
    });
  });
  await flush();
  record('stream sukses -> modal rekomendasi');
  await click(buttonByText('stub-tutup-rekomendasi'));
  record('tutup modal (status analisis terakhir)');

  await click(buttonByText('Belajar/Baca Buku'));
  const keyword = container.querySelector('#free-text-keyword-input');
  await typeInto(keyword, 'wifi! kencang, tenang & nyaman');
  record('kata kunci (disanitasi)');

  env.geo.push({ lat: -0.031, lng: 109.331 });
  env.streamQueue.push({ statusCode: 200, body: { status: 'success', recommendations: [], message: '' } });
  await click(buttonByText('OK'));
  await click(buttonByText('Gunakan lokasi saat ini'));
  record('pakai lokasi -> hasil kosong');

  env.streamQueue.push({ statusCode: 503, body: { status: 'error', message: 'LLM sibuk' } });
  await click(buttonByText('OK'));
  record('lokasi sudah disetujui -> HTTP 503');

  env.streamQueue.push({ statusCode: 200, body: { status: 'error', message: 'Kueri ditolak' } });
  await click(buttonByText('OK'));
  record('status error dari backend');

  env.streamQueue.push({ statusCode: 200, body: null });
  await click(buttonByText('OK'));
  record('respons tidak terbaca');

  env.streamQueue.push(new Error('jaringan putus'));
  await click(buttonByText('OK'));
  record('gagal jaringan');

  env.token = null;
  await click(buttonByText('OK'));
  record('token hilang');

  await flush(3300);
  record('toast hilang setelah 3,2 detik');

  expect(steps).toMatchSnapshot();
});

test('katalog: gagal tanpa cache, cache + revalidasi gagal, persetujuan lokasi lama', async () => {
  fetchResult = { ok: false, status: 500, json: async () => ({}) };
  await renderPage();
  record('API error tanpa cache');
  act(() => root.unmount());

  root = createRoot(container);
  env.cachedCatalog = { ...CATALOG, data: SHOPS.slice(0, 3), catalog_stats: null };
  fetchResult = new Error('offline');
  localStorage.setItem('cofind:location-consent', 'granted');
  env.geo.push({ error: 1 });
  await renderPage();
  record('cache dipakai, revalidasi gagal, izin lokasi dicabut');

  act(() => root.unmount());
  root = createRoot(container);
  env.cachedCatalog = null;
  fetchResult = { ok: true, status: 200, json: async () => ({ status: 'error', message: 'DB mati' }) };
  await renderPage();
  record('status error dari /api/coffeeshops');

  act(() => root.unmount());
  root = createRoot(container);
  env.auth = { loading: true, user: null };
  await renderPage();
  record('auth masih memuat');

  expect(steps).toMatchSnapshot();
});
