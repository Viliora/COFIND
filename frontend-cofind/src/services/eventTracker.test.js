// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('./authService', () => ({
  authService: {
    getAuthHeaders: (extra = {}) => ({ ...extra, Authorization: 'Bearer tok' }),
  },
}));

let tracker;
let fetchMock;

beforeEach(async () => {
  vi.useFakeTimers();
  localStorage.clear();
  sessionStorage.clear();
  fetchMock = vi.fn(() => Promise.resolve({ ok: true }));
  vi.stubGlobal('fetch', fetchMock);
  vi.resetModules();
  tracker = await import('./eventTracker');
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const sentBody = (call = 0) => JSON.parse(fetchMock.mock.calls[call][1].body);

describe('trackEvent', () => {
  it('menunda pengiriman, lalu mengirim satu batch dengan anon_id dan header auth', () => {
    tracker.trackEvent('shop_view', { place_id: 'p1' });
    tracker.trackEvent('maps_click', { place_id: 'p1', source: 'x', rank: 2 });
    expect(fetchMock).not.toHaveBeenCalled();

    vi.advanceTimersByTime(2000);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/events$/);
    expect(init.keepalive).toBe(true);
    expect(init.headers.Authorization).toBe('Bearer tok');
    const body = sentBody();
    expect(body.anon_id).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
    expect(body.events).toEqual([
      { name: 'shop_view', place_id: 'p1' },
      { name: 'maps_click', place_id: 'p1', props: { source: 'x', rank: 2 } },
    ]);
  });

  it('memakai anon_id yang sama di antara pengiriman', () => {
    tracker.trackEvent('shop_view', { place_id: 'a' });
    tracker.flushEvents();
    tracker.trackEvent('shop_view', { place_id: 'b' });
    tracker.flushEvents();
    expect(sentBody(0).anon_id).toBe(sentBody(1).anon_id);
  });

  it('run_id dikirim sebagai kolom sendiri, bukan props', () => {
    tracker.trackEvent('rec_route_click', { place_id: 'p1', run_id: 'r9', rank: 1 });
    tracker.flushEvents();
    expect(sentBody().events[0]).toEqual({
      name: 'rec_route_click',
      place_id: 'p1',
      run_id: 'r9',
      props: { rank: 1 },
    });
  });

  it('langsung mengirim saat antrean penuh (20 event)', () => {
    for (let i = 0; i < 20; i += 1) tracker.trackEvent('shop_view', { place_id: `p${i}` });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(sentBody().events).toHaveLength(20);
  });

  it('tidak pernah melempar error walau fetch gagal', () => {
    fetchMock.mockImplementation(() => {
      throw new Error('offline');
    });
    expect(() => {
      tracker.trackEvent('shop_view', { place_id: 'p1' });
      tracker.flushEvents();
    }).not.toThrow();
    fetchMock.mockImplementation(() => Promise.reject(new Error('offline')));
    expect(() => {
      tracker.trackEvent('shop_view', { place_id: 'p1' });
      tracker.flushEvents();
    }).not.toThrow();
  });
});

describe('trackAppOpenOnce', () => {
  it('hanya sekali per sesi browser', () => {
    tracker.trackAppOpenOnce();
    tracker.trackAppOpenOnce();
    tracker.flushEvents();
    expect(sentBody().events).toEqual([{ name: 'app_open', props: { path: '/' } }]);
  });

  it('tidak menghitung halaman admin', () => {
    window.history.pushState({}, '', '/admin');
    tracker.trackAppOpenOnce();
    tracker.flushEvents();
    window.history.pushState({}, '', '/');
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
