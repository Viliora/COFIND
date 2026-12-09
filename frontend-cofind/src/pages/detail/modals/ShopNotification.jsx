import React from 'react';

const TONE_CLASS = {
  added: 'bg-green-600 text-white dark:bg-green-600',
  error: 'bg-red-600 text-white dark:bg-red-600',
};
const DEFAULT_TONE_CLASS = 'bg-orange-500 text-white dark:bg-orange-600';

/** Toast hasil aksi (favorit, rencana kunjungan, vote). */
export default function ShopNotification({ notification }) {
  if (!notification) return null;
  const toneClass = Object.hasOwn(TONE_CLASS, notification.type)
    ? TONE_CLASS[notification.type]
    : DEFAULT_TONE_CLASS;
  return (
    <div
      data-testid="shop-notification"
      role="status"
      aria-live="polite"
      className={`pointer-events-none fixed left-1/2 top-[max(4.25rem,calc(env(safe-area-inset-top)+3.5rem))] z-[110] w-[min(calc(100vw-2rem),22rem)] -translate-x-1/2 animate-fade-in rounded-panel border border-white/15 px-4 py-2.5 text-center text-sm font-medium shadow-cofind-lg transition-opacity duration-300 ${toneClass}`}
    >
      {notification.message}
    </div>
  );
}
