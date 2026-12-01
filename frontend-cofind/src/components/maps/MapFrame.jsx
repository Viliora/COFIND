import React from 'react';

const MESSAGES = {
  nokey: 'Peta belum aktif: VITE_GOOGLE_MAPS_API_KEY belum diisi di frontend-cofind/.env.',
  error: 'Peta Google tidak dapat dimuat. Periksa koneksi, API key, atau pembatasan referrer.',
  loading: 'Memuat peta…',
};

/** Kotak peta + status (memuat / tanpa key / gagal). `containerRef` dipasang ke div kanvas peta. */
export default function MapFrame({ containerRef, status, className = '', children }) {
  const message = status === 'ready' ? null : MESSAGES[status];
  return (
    <div className={`relative overflow-hidden ${className}`}>
      <div ref={containerRef} className="h-full w-full" />
      {message ? (
        <div className="absolute inset-0 flex items-center justify-center bg-slate-100 p-4 text-center text-sm text-slate-600 dark:bg-zinc-900 dark:text-zinc-300">
          {message}
        </div>
      ) : null}
      {children}
    </div>
  );
}
