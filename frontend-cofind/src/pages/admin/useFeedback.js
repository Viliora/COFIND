import { useCallback, useState } from 'react';

/** Toast sukses/gagal; hilang sendiri setelah 4 detik (gagal: 8 detik). */
export function useFeedback() {
  const [feedback, setFeedback] = useState(null);

  const showFeedback = useCallback((type, message) => {
    setFeedback({ type, message });
    window.clearTimeout(window.__cofindAdminToast);
    window.__cofindAdminToast = window.setTimeout(() => {
      setFeedback(null);
    }, type === 'error' ? 8000 : 4000);
  }, []);

  const clearFeedback = useCallback(() => setFeedback(null), []);

  return { feedback, showFeedback, clearFeedback };
}
