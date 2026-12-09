import React from 'react';

/** Toast di atas layar untuk hasil/eror rekomendasi; hilang otomatis (diatur useRecommendationFlow). */
export default function RecommendationToast({ notification }) {
  if (!notification) return null;
  return (
    <div
      className={`fixed top-8 left-1/2 z-[120] -translate-x-1/2 rounded-lg px-6 py-3 text-sm font-medium text-white shadow-lg transition-all duration-300 ${
        notification.type === 'error'
          ? 'bg-orange-500 dark:bg-orange-600'
          : 'bg-emerald-500 dark:bg-emerald-600'
      }`}
      role="alert"
      aria-live="polite"
    >
      {notification.message}
    </div>
  );
}
