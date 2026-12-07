import React from 'react';

/**
 * Untuk tamu: kerangka Pros & Cons + Ulasan yang diburamkan (konten asli tidak dirender)
 * dengan ajakan login di atasnya.
 */
export default function GuestLockedPreview({ onLogin }) {
  return (
    <div className="relative mt-6 sm:mt-8 overflow-hidden rounded-2xl">
      <div className="pointer-events-none select-none blur-md opacity-70" aria-hidden="true">
        <div className="grid gap-4 sm:grid-cols-2">
          {['Kelebihan', 'Kekurangan'].map((t) => (
            <div key={t} className="rounded-xl border border-gray-200 dark:border-zinc-700 p-4 space-y-3">
              <h3 className="font-bold text-gray-900 dark:text-white">{t}</h3>
              {[80, 65, 90, 55].map((w) => (
                <div key={w} className="h-4 rounded bg-gray-300 dark:bg-zinc-600" style={{ width: `${w}%` }} />
              ))}
            </div>
          ))}
        </div>
        <h2 className="mt-6 mb-3 text-xl font-bold text-gray-900 dark:text-white">Ulasan</h2>
        {[0, 1, 2].map((i) => (
          <div key={i} className="mb-3 rounded-xl border border-gray-200 dark:border-zinc-700 p-4 space-y-2">
            <div className="h-4 w-1/3 rounded bg-gray-300 dark:bg-zinc-600" />
            <div className="h-3 w-full rounded bg-gray-200 dark:bg-zinc-700" />
            <div className="h-3 w-5/6 rounded bg-gray-200 dark:bg-zinc-700" />
          </div>
        ))}
      </div>
      <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-white/40 dark:bg-zinc-900/40 p-4 text-center">
        <p className="text-base sm:text-lg font-semibold text-gray-900 dark:text-white">
          Login untuk melihat Kelebihan &amp; Kekurangan serta Ulasan
        </p>
        <button
          type="button"
          onClick={onLogin}
          className="px-5 py-2 text-sm font-medium text-white bg-amber-600 rounded-lg hover:bg-amber-700 transition-colors"
        >
          Login
        </button>
      </div>
    </div>
  );
}
