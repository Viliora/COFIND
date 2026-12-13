// @vitest-environment jsdom
/**
 * Karakterisasi halaman Admin: merender Admin dengan adminService tiruan, menjalankan
 * alur utama (tiap tab, pencarian, filter, halaman, modal tambah/edit/simpan/hapus,
 * moderasi laporan, editor fasilitas, navigasi pencarian fitur), lalu mengunci HTML
 * dan urutan panggilan API per langkah. Refactor halaman ini harus menjaga snapshot sama.
 */
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import Admin from './Admin';

const calls = [];

function page(params = {}, total = 9) {
  const current = params.page || 1;
  return { page: current, per_page: params.per_page || 8, total, total_pages: 2 };
}

vi.mock('../services/adminService', () => {
  const record = (name, result) =>
    vi.fn(async (...args) => {
      calls.push(`${name} ${JSON.stringify(args)}`);
      return typeof result === 'function' ? result(...args) : result;
    });
  return {
    adminService: {
      getDashboard: record('getDashboard', {
        stats: { total_users: 12, total_coffee_shops: 20, total_reviews: 340, pending_reports: 2 },
        recent_activity: [],
        charts: {
          recommendation_feedback: { helpful_rate: 75, total: 8, helpful: 6, not_helpful: 2 },
          most_reviewed_shops: [{ name: 'Kopi A', review_count: 40 }],
          feedback_by_preference: [{ preference: 'wfc', helpful: 3, not_helpful: 1 }],
          pipeline_telemetry: {
            runs_total: 4,
            runs_success: 2,
            status_counts: { success: 2, empty: 1, blocked: 1, error: 0 },
            avg_total_ms: 4200,
            daily_runs: [{ date: '2026-12-12', count: 4, success: 2 }],
          },
          pill_demand: {
            days: 14,
            pill_runs: 3,
            activities: [{ pill: 'wfc', label: 'WFC', group: 'activities', total: 3, served: 2, not_served: 1 }],
            attributes: [],
          },
        },
      }),
      getSettings: record('getSettings', { settings: { llm_available: true, llm_model: 'gemini-test' } }),
      getCacheHealth: record('getCacheHealth', { cache_health: { redis_ok: true } }),
      getUsers: record('getUsers', (params) => ({
        items: [
          { id: 1, username: 'andi', email: 'andi@x.id', full_name: 'Andi', is_admin: true, is_active: true },
          { id: 2, username: 'budi', email: 'budi@x.id', full_name: '', is_admin: false, is_active: false },
        ],
        pagination: page(params),
      })),
      createUser: record('createUser', { ok: true }),
      updateUser: record('updateUser', { ok: true }),
      deleteUser: record('deleteUser', { ok: true }),
      getShops: record('getShops', (params) => ({
        items: [
          {
            place_id: 'p1',
            name: 'Kopi A',
            address: 'Jl. A 1',
            latitude: -0.03,
            longitude: 109.33,
            has_facilities: true,
            facility_count: 4,
            facilities_text: 'Wi-Fi, colokan',
            phone: '0561-1',
            has_google_snapshot: true,
            google_places_fetched_at: '2026-01-02T03:04:05Z',
            rating: 4.5,
            total_reviews: 120,
            pros_cons_has_data: true,
            pros_cons_pro_count: 3,
            pros_cons_con_count: 1,
            pros_cons_last_generated_at: '2026-02-03T04:05:06Z',
            opening_hours: 'Senin-Minggu 08:00-22:00',
            website: 'https://a.example',
            map_embed_url: '',
          },
          { place_id: 'p2', name: 'Kopi B', address: 'Jl. B 2', latitude: null, longitude: null },
        ],
        pagination: page(params, params.per_page === 100 ? 2 : 9),
      })),
      getFacilityEntry: record('getFacilityEntry', { item: { place_id: 'p1', popular_for: ['Kerja'] } }),
      updateFacilityEntry: record('updateFacilityEntry', { ok: true }),
      createShop: record('createShop', { ok: true }),
      updateShop: record('updateShop', { ok: true }),
      deleteShop: record('deleteShop', { ok: true }),
      refreshShopProsCons: record('refreshShopProsCons', { status: 'ok', message: 'Pros & cons dibuat.' }),
      getReviews: record('getReviews', (params) => ({
        items: [
          { id: 11, place_id: 'p1', shop_name: 'Kopi A', username: 'andi', text: 'Enak', rating: 5 },
          { id: 12, place_id: 'p2', shop_name: '', username: '', text: '', rating: 3 },
        ],
        pagination: page(params),
      })),
      getReviewReports: record('getReviewReports', (params) => ({
        items: [
          {
            id: 21,
            review_id: 11,
            report_reason: 'Spam',
            report_text: 'Iklan',
            status: 'pending',
            shop_name: 'Kopi A',
            reported_by_username: 'budi',
            review_text: 'Enak',
            created_at: '2026-03-04T05:06:07Z',
            admin_notes: '',
          },
          { id: 22, review_id: null, status: 'resolved', place_id: 'p2' },
          { id: 23, review_id: 12, status: 'dismissed' },
          { id: 24, review_id: 13, status: 'reviewed' },
        ],
        pagination: page(params),
      })),
      updateReviewReport: record('updateReviewReport', { ok: true }),
      deleteReview: record('deleteReview', { ok: true }),
    },
  };
});

vi.mock('../context/authContext', () => ({
  useAuth: () => ({
    profile: { full_name: 'Admin Satu', username: 'admin1' },
    isAdmin: true,
    signOut: async () => calls.push('signOut'),
  }),
}));

vi.mock('../components/admin/CoordinatePickerMap', () => ({
  default: ({ latitude, longitude, onChange }) => (
    <button type="button" data-stub="map" onClick={() => onChange(-0.05, 109.35)}>
      {`map ${latitude} ${longitude}`}
    </button>
  ),
}));

vi.mock('../components/admin/FacilityEditor', () => ({
  default: ({ initialEntry, submitting, onSubmit, onCancel }) => (
    <div data-stub="facility-editor">
      {JSON.stringify({ initialEntry, submitting })}
      <button type="button" onClick={() => onSubmit({ ...initialEntry, edited: true })}>
        stub-simpan-fasilitas
      </button>
      <button type="button" onClick={onCancel}>
        stub-batal-fasilitas
      </button>
    </div>
  ),
}));


let root;
let container;
const steps = [];

async function flush(ms = 0) {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, ms));
  });
}

function record(step) {
  steps.push({
    step,
    title: document.title,
    theme: `${document.documentElement.className}|${document.documentElement.style.cssText}|${document.body.style.cssText}`,
    calls: calls.splice(0),
    html: container.innerHTML,
  });
}

function buttonByText(text, scope = container) {
  const found = [...scope.querySelectorAll('button')].find((b) => b.textContent.trim() === text);
  if (!found) throw new Error(`tombol "${text}" tidak ditemukan`);
  return found;
}

async function click(el) {
  await act(async () => {
    el.click();
  });
  await flush();
}

async function setValue(el, value) {
  const proto = Object.getPrototypeOf(el);
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  await act(async () => {
    el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
  });
  await flush();
}

async function submit(form) {
  await act(async () => {
    form.requestSubmit();
  });
  await flush();
}

beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  calls.length = 0;
  steps.length = 0;
  vi.spyOn(Date, 'now').mockReturnValue(1700000000000);
  vi.spyOn(window, 'confirm').mockImplementation((msg) => {
    calls.push(`confirm ${JSON.stringify(msg)}`);
    return true;
  });
  Element.prototype.scrollIntoView = function scrollIntoView() {
    calls.push(`scrollIntoView ${this.id}`);
  };
  document.documentElement.className = 'dark';
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.restoreAllMocks();
});

test('alur utama halaman Admin tidak berubah', async () => {
  await act(async () => {
    root.render(
      <MemoryRouter>
        <Admin />
      </MemoryRouter>,
    );
  });
  await flush();
  record('awal: dashboard');

  await click(buttonByText('Refresh data'));
  record('dashboard: refresh');

  // Users
  await click(container.querySelector('nav[aria-label="Menu admin"]').querySelectorAll('button')[1]);
  record('tab users');
  await setValue(container.querySelector('input[aria-label="Cari nama, username, atau email..."]'), 'and');
  await setValue(container.querySelector('select[aria-label="Filter role"]'), 'admin');
  record('users: cari + filter role');
  await click(buttonByText('Berikutnya'));
  record('users: halaman 2');
  await click(buttonByText('Tambah user'));
  record('users: modal tambah');
  let form = container.querySelector('form');
  await setValue(form.querySelector('input[type="text"]'), ' Budi Baru! ');
  await setValue(form.querySelector('input[type="password"]'), 'rahasia1');
  await submit(form);
  record('users: simpan user baru');
  await click(buttonByText('Edit'));
  record('users: modal edit');
  form = container.querySelector('form');
  const passwords = form.querySelectorAll('input[type="password"]');
  await setValue(passwords[0], 'abc');
  await submit(form);
  record('users: password terlalu pendek');
  await setValue(passwords[0], 'abcdef');
  await setValue(passwords[1], 'abcdeg');
  await submit(form);
  record('users: konfirmasi beda');
  await setValue(passwords[1], 'abcdef');
  await setValue(form.querySelector('select'), 'user');
  await submit(form);
  record('users: simpan edit');
  await click(buttonByText('Hapus'));
  record('users: hapus');

  // Coffee shop
  await click(container.querySelector('nav[aria-label="Menu admin"]').querySelectorAll('button')[2]);
  record('tab coffee shop');
  await setValue(container.querySelector('input[type="search"][aria-label^="Cari nama atau alamat"]'), 'kopi');
  await click(buttonByText('Hanya belum punya pros/cons'));
  record('shops: cari + filter pros/cons');
  await click(buttonByText('Refresh'));
  record('shops: refresh pros/cons');
  await click(buttonByText('Tambah coffee shop'));
  record('shops: modal tambah');
  form = container.querySelector('form');
  await setValue(form.querySelectorAll('input[type="text"]')[0], 'Kopi Baru');
  await setValue(form.querySelector('textarea'), 'Jl. Baru');
  await click(form.querySelector('[data-stub="map"]'));
  await click(buttonByText('24 jam', form));
  await setValue(form.querySelector('select[aria-label="Hari tutup"]'), 'Jumat');
  record('shops: isi form tambah');
  await submit(form);
  record('shops: simpan toko baru');
  await click(buttonByText('Edit'));
  record('shops: modal edit');
  form = container.querySelector('form');
  await setValue(form.querySelector('select[aria-label="Jam buka"]'), '09:00');
  await submit(form);
  record('shops: simpan edit');
  await click(buttonByText('Edit fasilitas'));
  record('shops: editor fasilitas');
  await click(buttonByText('stub-simpan-fasilitas'));
  record('shops: simpan fasilitas');
  await click(buttonByText('Edit fasilitas'));
  await click(buttonByText('stub-batal-fasilitas'));
  record('shops: batal fasilitas');
  await click(buttonByText('Hapus'));
  record('shops: hapus');

  // Reviews
  await click(container.querySelector('nav[aria-label="Menu admin"]').querySelectorAll('button')[3]);
  record('tab reviews');
  await setValue(container.querySelector('select[aria-label="Coffee shop"]'), 'p1');
  record('reviews: filter toko');
  await click(buttonByText('Hapus'));
  record('reviews: hapus');

  // Reports
  await click(container.querySelector('nav[aria-label="Menu admin"]').querySelectorAll('button')[4]);
  record('tab reports');
  await setValue(container.querySelectorAll('main select')[0], 'pending');
  record('reports: filter status');
  await click(buttonByText('Moderasi'));
  record('reports: modal moderasi');
  form = container.querySelector('form');
  await setValue(form.querySelector('select'), 'resolved');
  await submit(form);
  record('reports: simpan moderasi');
  await click(buttonByText('Moderasi'));
  await click(buttonByText('Batal'));
  record('reports: batal moderasi');
  await click(buttonByText('Hapus'));
  record('reports: hapus review terkait');

  // Kembali ke tab users: isian pencarian tetap tersimpan
  await click(container.querySelector('nav[aria-label="Menu admin"]').querySelectorAll('button')[1]);
  record('kembali ke users');

  // Navigasi lewat pencarian fitur (lompat + scroll ke bagian)
  const featureSearch = container.querySelector('#admin-feature-search');
  await act(async () => featureSearch.focus());
  await setValue(featureSearch, 'pros');
  record('pencarian fitur: hasil');
  await click(container.querySelector('[role="listbox"] button'));
  await flush(400);
  record('pencarian fitur: lompat');
  await act(async () => featureSearch.blur());
  await act(async () => featureSearch.focus());
  await setValue(featureSearch, 'Daftar & filter user');
  const sectionOption = [...container.querySelectorAll('[role="listbox"] button')].find((b) =>
    b.textContent.includes('Daftar & filter user'),
  );
  await click(sectionOption);
  await flush(400);
  record('pencarian fitur: lompat ke bagian + scroll');

  await click(buttonByText('Logout'));
  record('logout');

  expect(steps).toMatchSnapshot();
});
