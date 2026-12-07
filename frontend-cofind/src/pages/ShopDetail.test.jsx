// @vitest-environment jsdom
/**
 * Karakterisasi halaman detail coffee shop (ShopDetail): muat detail (sukses, minimal, 404,
 * status error, place_id kosong), tamu (status dari localStorage, toggle → modal login,
 * preview terkunci), login (cek status, toggle favorit/ingin dikunjungi sukses/gagal/error,
 * ulasan baru → refetch, simpan vote, ProsCons minta login), dan scroll ke form ulasan.
 * HTML + urutan panggilan (fetch, navigasi, scroll, recently viewed) per langkah dikunci di snapshot.
 */
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import ShopDetail from './ShopDetail';

const calls = [];
const env = { auth: { isAuthenticated: false, user: null }, overrides: [] };

vi.mock('../context/authContext', () => ({ useAuth: () => env.auth }));
vi.mock('../services/authService', () => ({
  authService: { getAuthHeaders: (extra = {}) => ({ ...extra, Authorization: 'Bearer tok' }) },
}));
vi.mock('../utils/recentlyViewed', () => ({
  addToRecentlyViewed: (shop) => calls.push(`recentlyViewed ${shop.place_id}`),
}));
vi.mock('../utils/coffeeShopImages', () => ({ getCoffeeShopImage: (key) => `img:${key}` }));

const propsJson = (props) =>
  JSON.stringify(props, (key, value) => (typeof value === 'function' ? `fn:${key}` : value));

function stub(name, buttons = {}) {
  return {
    default: (props) => (
      <div data-stub={name} data-props={propsJson({ ...props, children: undefined })}>
        {Object.entries(buttons).map(([label, run]) => (
          <button key={label} type="button" onClick={() => run(props)}>
            {label}
          </button>
        ))}
        {props.children}
      </div>
    ),
  };
}

vi.mock('../components/ui/LazyFadeIn', () => stub('lazy'));
vi.mock('../components/ui/PageLoadingShell', () => stub('loading-shell'));
vi.mock('../components/OptimizedImage', () => stub('image'));
vi.mock('../components/FacilitiesTab', () => stub('facilities'));
vi.mock('../components/ShopVotesSummary', () => stub('votes-summary'));
vi.mock('../components/ShopPlacesMetaChips', () => stub('meta-chips'));
vi.mock('../components/ShopOpeningHoursBlock', () => stub('opening-hours'));
vi.mock('../components/ShopLocationMap', () => stub('location-map'));
vi.mock('../components/ReviewList', () =>
  stub('review-list', { 'stub-kirim-ulasan': (p) => p.onReviewSubmitted({ id: 'r-baru' }) }),
);
vi.mock('../components/ShopVoteModal', () =>
  stub('vote-modal', {
    'stub-vote-kosong': (p) => p.onSubmit({}),
    'stub-vote-simpan': (p) => p.onSubmit({ rating: 5, review_text: 'mantap' }),
    'stub-vote-tutup': (p) => p.onClose(),
  }),
);
vi.mock('../components/ShopProsCons', () =>
  stub('pros-cons', { 'stub-pros-login': (p) => p.onRequireLogin() }),
);
vi.mock('../components/ShopDetailQuickActions', () =>
  stub('quick-actions', {
    'stub-favorit': (p) => p.onToggleFavorite(),
    'stub-ingin': (p) => p.onToggleWantToVisit(),
  }),
);

const DETAIL = {
  place_id: 'p1',
  name: 'Kopi Satu',
  address: 'Jl. Gajah Mada 1',
  latitude: -0.03,
  longitude: 109.33,
  phone: '0812',
  website: 'https://kopi.example',
  google_maps_url: 'https://maps.example/p1',
  map_embed_url: 'https://embed.example/p1',
  opening_hours_display: 'Senin-Minggu 08:00-22:00',
  rating: 4.6,
  user_ratings_total: 210,
  price_level: 2,
  facilities: JSON.stringify({ wifi: true, parking: 'motor' }),
  google_places_snapshot: JSON.stringify({
    opening_hours: { open_now: true, weekday_text: ['Senin: 08.00–22.00'] },
    business_status: 'OPERATIONAL',
  }),
  review_rating_summary: { star_counts: { 5: 10, 4: 3, 1: 1 }, review_star_total: 14, average_rating: 4.4 },
};

const MINIMAL_DETAIL = { place_id: 'p2', name: 'Kopi Dua', address: 'Jl. Dua' };

const DEFAULT_RESPONSES = [
  ['GET', '/api/coffeeshops/place/', () => ({ status: 'success', data: DETAIL })],
  ['GET', '/favorite-status', () => ({ is_favorite: false })],
  ['GET', '/want-to-visit-status', () => ({ is_want_to_visit: true })],
  ['GET', '/votes/summary', () => ({ status: 'success', rating_counts: { love: 2 } })],
  ['GET', '/votes/me', () => ({ vote: { rating: 4 } })],
  [
    'GET',
    '/reviews/rating-summary',
    () => ({ status: 'success', star_counts: { 5: 11, 4: 3, 1: 1 }, review_star_total: 15, average_rating: 4.47 }),
  ],
  ['POST', '/api/favorites', () => ({ status: 'success' })],
  ['DELETE', '/api/favorites/', () => ({ status: 'success' })],
  ['POST', '/api/want-to-visit', () => ({ status: 'success' })],
  ['DELETE', '/api/want-to-visit/', () => ({ status: 'success' })],
  ['POST', '/votes', () => ({ status: 'success' })],
];

function respond(url, method) {
  const overrideIndex = env.overrides.findIndex(([m, part]) => m === method && url.includes(part));
  if (overrideIndex >= 0) {
    const [, , result] = env.overrides.splice(overrideIndex, 1)[0];
    if (result instanceof Error) throw result;
    return result;
  }
  const match = DEFAULT_RESPONSES.find(([m, part]) => m === method && url.includes(part));
  if (!match) throw new Error(`rute fetch tidak dikenal: ${method} ${url}`);
  const body = match[2]();
  return { ok: true, status: 200, json: async () => body };
}

function LoginProbe() {
  const location = useLocation();
  return <pre data-stub="login-page">{JSON.stringify(location.state)}</pre>;
}

let root;
let container;
const steps = [];

// Timer palsu: toast 3 detik dan scroll 800 ms hanya maju lewat flush(ms).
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
  const found = buttons.find((b) => b.textContent.trim() === text);
  if (!found) throw new Error(`tombol "${text}" tidak ditemukan`);
  return found;
}

async function click(text) {
  await act(async () => {
    buttonByText(text).click();
  });
  await flush();
}

async function renderAt(entry) {
  if (root) act(() => root.unmount());
  root = createRoot(container);
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route path="/shop/:id" element={<ShopDetail />} />
          <Route path="/login" element={<LoginProbe />} />
        </Routes>
      </MemoryRouter>,
    );
  });
  await flush();
}

beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] });
  vi.setSystemTime(new Date('2026-10-30T10:00:00+07:00'));
  calls.length = 0;
  steps.length = 0;
  localStorage.clear();
  document.title = 'Cofind';
  env.auth = { isAuthenticated: false, user: null };
  env.overrides = [];
  vi.spyOn(console, 'log').mockImplementation(() => {});
  vi.spyOn(console, 'error').mockImplementation((...args) => calls.push(`error ${String(args[0])}`));
  globalThis.fetch = vi.fn(async (url, options = {}) => {
    const method = options.method || 'GET';
    const parts = [`fetch ${method} ${url}`];
    if (options.headers) parts.push(`headers=${JSON.stringify(options.headers)}`);
    if (options.body) parts.push(`body=${options.body}`);
    calls.push(parts.join(' '));
    return respond(url, method);
  });
  window.scrollTo = (opts) => calls.push(`scrollTo ${JSON.stringify(opts)}`);
  vi.spyOn(window.history, 'replaceState').mockImplementation((state, unused, url) =>
    calls.push(`history.replaceState ${url}`),
  );
  container = document.createElement('div');
  document.body.appendChild(container);
  root = null;
});

afterEach(() => {
  if (root) act(() => root.unmount());
  container.remove();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

test('tamu: status dari localStorage, toggle -> modal login, preview terkunci', async () => {
  localStorage.setItem('favoriteShops', JSON.stringify(['p1']));
  localStorage.setItem('wantToVisitShops', JSON.stringify(['p9']));
  await renderAt('/shop/p1');
  record('awal (tamu)');

  await click('stub-favorit');
  record('toggle favorit -> modal login');
  await click('Tidak');
  record('Tidak menutup modal');

  await click('stub-ingin');
  record('toggle ingin dikunjungi -> modal login');
  await click('Ya, Login');
  record('Ya, Login -> halaman login');

  await renderAt('/shop/p1');
  await click('Login');
  record('preview terkunci -> Login');

  expect(steps).toMatchSnapshot();
});

test('login: status, toggle, ulasan baru, vote, ProsCons minta login', async () => {
  env.auth = { isAuthenticated: true, user: { id: '7' } };
  await renderAt('/shop/p1');
  record('awal (login)');

  await click('stub-favorit');
  record('favorit: tambah sukses');

  env.overrides.push([
    'DELETE',
    '/api/favorites/',
    { ok: false, status: 500, json: async () => ({ message: 'DB sibuk' }) },
  ]);
  await click('stub-favorit');
  record('favorit: hapus gagal -> dikembalikan');

  env.overrides.push(['DELETE', '/api/favorites/', new Error('jaringan putus')]);
  await click('stub-favorit');
  record('favorit: hapus error jaringan -> dikembalikan');

  await click('stub-favorit');
  record('favorit: hapus sukses');

  env.overrides.push([
    'POST',
    '/api/favorites',
    { ok: false, status: 409, json: async () => ({ message: 'Sudah ada' }) },
  ]);
  await click('stub-favorit');
  record('favorit: tambah gagal -> dikembalikan');

  env.overrides.push(['DELETE', '/api/want-to-visit/', new Error('jaringan putus')]);
  await click('stub-ingin');
  record('ingin dikunjungi: hapus error jaringan');

  env.overrides.push([
    'DELETE',
    '/api/want-to-visit/',
    { ok: false, status: 400, json: async () => { throw new Error('bukan json'); } },
  ]);
  await click('stub-ingin');
  record('ingin dikunjungi: hapus gagal tanpa body');

  await click('stub-ingin');
  record('ingin dikunjungi: hapus sukses');
  await click('stub-ingin');
  record('ingin dikunjungi: tambah sukses');

  await flush(3100);
  record('toast hilang setelah 3 detik');

  await click('stub-kirim-ulasan');
  record('ulasan baru -> refetch rating + vote');

  await click('stub-vote-kosong');
  record('vote tanpa rating -> error + modal terbuka');
  await click('stub-vote-simpan');
  record('vote tersimpan -> refetch');

  env.overrides.push([
    'POST',
    '/votes',
    { ok: false, status: 400, json: async () => ({ status: 'error', message: 'Rating tidak valid' }) },
  ]);
  await click('stub-vote-simpan');
  record('vote ditolak backend');

  env.overrides.push(['POST', '/votes', new Error('jaringan putus')]);
  await click('stub-vote-simpan');
  record('vote error jaringan');
  await click('stub-vote-tutup');

  await click('stub-pros-login');
  record('ProsCons minta login -> modal "memberikan vote"');

  expect(steps).toMatchSnapshot();
});

test('muat detail: minimal, gagal, place_id kosong, scroll ke ulasan setelah login', async () => {
  env.overrides.push([
    'GET',
    '/api/coffeeshops/place/',
    { ok: true, status: 200, json: async () => ({ status: 'success', data: MINIMAL_DETAIL }) },
  ]);
  env.overrides.push(['GET', '/reviews/rating-summary', { ok: false, status: 500, json: async () => ({}) }]);
  env.overrides.push(['GET', '/votes/summary', new Error('jaringan putus')]);
  await renderAt('/shop/p2');
  record('detail minimal (tanpa snapshot/koordinat/fasilitas), rating-summary gagal');

  env.overrides.push(['GET', '/api/coffeeshops/place/', { ok: false, status: 404, json: async () => ({}) }]);
  await renderAt('/shop/p404');
  record('detail 404');

  env.overrides.push([
    'GET',
    '/api/coffeeshops/place/',
    { ok: true, status: 200, json: async () => ({ status: 'error', message: 'tidak ada' }) },
  ]);
  await renderAt('/shop/p3');
  record('status error dari backend');

  await renderAt('/shop/%20');
  record('place_id kosong');

  env.auth = { isAuthenticated: true, user: { id: '7' } };
  env.overrides.push(['GET', '/favorite-status', { ok: false, status: 401, json: async () => ({}) }]);
  env.overrides.push(['GET', '/want-to-visit-status', new Error('jaringan putus')]);
  env.overrides.push(['GET', '/votes/me', { ok: false, status: 401, json: async () => ({}) }]);
  await renderAt({ pathname: '/shop/p1', state: { scrollToReview: true } });
  record('login + state scrollToReview (sebelum 800 ms)');
  await flush(800);
  record('scroll ke form ulasan + state dibersihkan');

  await renderAt({ pathname: '/shop/p1', search: '?scrollToReview=true' });
  await flush(800);
  record('scroll lewat query (?scrollToReview=true)');

  expect(steps).toMatchSnapshot();
});
