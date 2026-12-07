import { useEffect, useState } from 'react';

const NOTIFICATION_MS = 3000;

/**
 * Toast singkat di halaman detail. `type`: 'added' (hijau), 'removed' (oranye), 'error' (merah).
 * Hilang sendiri setelah 3 detik.
 */
export function useNotification() {
  const [notification, setNotification] = useState(null);

  useEffect(() => {
    if (notification) {
      const timer = setTimeout(() => setNotification(null), NOTIFICATION_MS);
      return () => clearTimeout(timer);
    }
  }, [notification]);

  const notify = (type, message) => setNotification({ type, message });

  return { notification, notify };
}
