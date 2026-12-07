import { useCallback, useState } from 'react';

/**
 * Daftar berhalaman untuk tabel admin. `fetchPage(...args)` harus fungsi tetap (level
 * modul) yang mengembalikan `{ items, pagination }` dari adminService.
 *
 * - `load(...args)`: tampilkan status memuat dan pesan error.
 * - `loadSilently(...args)`: muat ulang di latar (tanpa status memuat/error).
 */
export function useAdminList(fetchPage) {
  const [items, setItems] = useState([]);
  const [pagination, setPagination] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const run = useCallback(async (silent, args) => {
    if (!silent) {
      setLoading(true);
      setError('');
    }
    try {
      const result = await fetchPage(...args);
      setItems(result.items || []);
      setPagination(result.pagination || null);
    } catch (err) {
      if (!silent) setError(err.message);
    } finally {
      if (!silent) setLoading(false);
    }
  }, [fetchPage]);

  const load = useCallback((...args) => run(false, args), [run]);
  const loadSilently = useCallback((...args) => run(true, args), [run]);

  return { items, pagination, loading, error, load, loadSilently };
}
