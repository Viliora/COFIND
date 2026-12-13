// @vitest-environment jsdom
/**
 * Umpan balik sesi di RecommendationModal: vote tersimpan dimuat saat modal dibuka,
 * lalu klik "Membantu" mengirim vote dengan place_id sentinel sesi (bukan per toko).
 * Data ini yang mengisi KPI "Kualitas LLM" di dashboard admin.
 */
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import RecommendationModal from './RecommendationModal';
import { SESSION_FEEDBACK_PLACE_ID } from '../constants/recommendationFeedback';
import { trackEvent } from '../services/eventTracker';

vi.mock('./RecommendationMap', () => ({ default: () => <div data-stub="map" /> }));
vi.mock('../services/authService', () => ({ authService: { getToken: () => 'tok' } }));
vi.mock('../services/eventTracker', () => ({ trackEvent: vi.fn() }));

let container;
let root;
let fetchCalls;

function jsonResponse(body) {
  return Promise.resolve({ ok: true, json: () => Promise.resolve(body) });
}

beforeEach(() => {
  globalThis.IS_REACT_ACT_ENVIRONMENT = true;
  fetchCalls = [];
  globalThis.fetch = vi.fn((url, options = {}) => {
    fetchCalls.push({ url: String(url), method: options.method || 'GET', body: options.body });
    if ((options.method || 'GET') === 'POST') {
      return jsonResponse({ status: 'success', feedback: { vote: 'helpful' } });
    }
    return jsonResponse({ status: 'success', feedback_by_place_id: {} });
  });
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.restoreAllMocks();
  vi.mocked(trackEvent).mockClear();
});

async function renderModal(props = {}) {
  await act(async () => {
    root.render(
      <MemoryRouter>
        <RecommendationModal
          isOpen
          onClose={() => {}}
          recommendations={[{ place_id: 'p1', name: 'Kopi A', explanation: 'Tenang untuk kerja.' }]}
          shopsByKey={{ p1: { place_id: 'p1', name: 'Kopi A', latitude: -0.03, longitude: 109.33 } }}
          confirmedPills={['kerja']}
          feedbackPreferences={['kerja']}
          canSubmitFeedback
          {...props}
        />
      </MemoryRouter>,
    );
  });
}

function buttonByText(text) {
  return Array.from(container.querySelectorAll('button')).find((b) => b.textContent.includes(text));
}

test('memuat vote sesi lalu mengirim "Membantu" dengan place_id sentinel sesi', async () => {
  await renderModal();

  expect(fetchCalls).toHaveLength(1);
  expect(fetchCalls[0].method).toBe('GET');
  expect(fetchCalls[0].url).toContain(`place_ids=${encodeURIComponent(SESSION_FEEDBACK_PLACE_ID)}`);
  expect(container.textContent).toContain('Apakah rekomendasi ini membantu?');

  await act(async () => {
    buttonByText('Membantu').click();
  });

  const post = fetchCalls.find((call) => call.method === 'POST');
  expect(post.url).toContain('/api/recommend-by-preferences/feedback');
  expect(JSON.parse(post.body)).toEqual({
    place_id: SESSION_FEEDBACK_PLACE_ID,
    preferences: ['kerja'],
    vote: 'helpful',
  });
  expect(buttonByText('Membantu').getAttribute('aria-pressed')).toBe('true');
  expect(container.textContent).toContain('Terima kasih.');
});

test('tamu (canSubmitFeedback=false) tidak melihat tombol dan tidak memanggil API', async () => {
  await renderModal({ canSubmitFeedback: false });

  expect(fetchCalls).toHaveLength(0);
  expect(container.textContent).not.toContain('Apakah rekomendasi ini membantu?');
});

test('klik "Lihat detail toko" dan "Rute" dicatat dengan place_id, run_id, dan peringkat', async () => {
  // Cegah jsdom mencoba navigasi saat tautan target=_blank diklik.
  const stopNavigation = (event) => event.preventDefault();
  document.body.addEventListener('click', stopNavigation);
  try {
    await renderModal({ runId: 'run-123' });
    const link = (text) =>
      Array.from(container.querySelectorAll('a')).find((a) => a.textContent.includes(text));

    await act(async () => {
      link('Rute').click();
    });
    expect(trackEvent).toHaveBeenCalledWith('rec_route_click', {
      place_id: 'p1',
      run_id: 'run-123',
      rank: 1,
    });

    await act(async () => {
      link('Lihat detail toko').click();
    });
    expect(trackEvent).toHaveBeenCalledWith('rec_detail_click', {
      place_id: 'p1',
      run_id: 'run-123',
      rank: 1,
    });
  } finally {
    document.body.removeEventListener('click', stopNavigation);
  }
});
