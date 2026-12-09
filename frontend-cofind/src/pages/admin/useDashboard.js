import { useCallback, useEffect, useState } from 'react';
import { adminService } from '../../services/adminService';

/** Statistik dan grafik dashboard; dimuat sekali saat admin membuka halaman. */
export function useDashboard(isAdmin) {
  const [dashboard, setDashboard] = useState({ stats: null, recent_activity: [], charts: null });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const result = await adminService.getDashboard();
      setDashboard({
        stats: result.stats || null,
        recent_activity: result.recent_activity || [],
        charts: result.charts || null,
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
