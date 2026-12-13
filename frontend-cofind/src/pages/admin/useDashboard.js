import { useCallback, useEffect, useState } from 'react';
import { adminService } from '../../services/adminService';

/** Jalankan satu panggilan; kegagalannya (termasuk error sinkron) menjadi hasil `rejected`. */
const settle = (call) => Promise.allSettled([Promise.resolve().then(call)]).then(([result]) => result);

/** Statistik dan grafik dashboard; dimuat sekali saat admin membuka halaman. */
export function useDashboard(isAdmin) {
  const [dashboard, setDashboard] = useState({
    stats: null,
    recent_activity: [],
    charts: null,
    system: { settings: null, cacheHealth: null },
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      // Status sistem bersifat pelengkap: kalau settings / cache-health gagal, dashboard tetap tampil.
      const [main, settings, cache] = await Promise.all([
        settle(() => adminService.getDashboard()),
        settle(() => adminService.getSettings()),
        settle(() => adminService.getCacheHealth()),
      ]);
      if (main.status === 'rejected') throw main.reason;
      const result = main.value;
      setDashboard({
        stats: result.stats || null,
        recent_activity: result.recent_activity || [],
        charts: result.charts || null,
        system: {
          settings: settings.status === 'fulfilled' ? settings.value?.settings || null : null,
          cacheHealth: cache.status === 'fulfilled' ? cache.value?.cache_health || null : null,
        },
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAdmin) return;
    loadDashboard();
  }, [isAdmin, loadDashboard]);

  return { dashboard, loading, error, loadDashboard };
}
