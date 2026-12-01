import React from 'react';

const FOCUS_RING =
  'focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-2 focus-visible:ring-offset-cofind-surface';

function PinIcon({ className = '' }) {
  return (
    <svg
      className={className}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M10 17.5s5.5-4.6 5.5-9a5.5 5.5 0 10-11 0c0 4.4 5.5 9 5.5 9z" />
      <circle cx="10" cy="8.5" r="2" />
    </svg>
  );
}

/**
 * Notifikasi sticky di awal beranda: minta persetujuan memakai lokasi.
 * Pilihan "Aktifkan" membuat fitur rekomendasi tidak bertanya lokasi lagi.
 */
export default function LocationConsentBanner({ visible, loading, error, onAccept, onDecline }) {
  if (!visible) return null;

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-40 flex justify-center px-3 pb-3 sm:justify-end sm:px-6 sm:pb-6">
      <section
        aria-labelledby="location-consent-title"
        className="cofind-dialog-in pointer-events-auto w-full max-w-md rounded-panel border border-cofind-rule bg-cofind-surface p-4 shadow-cofind-lg"
      >
        <div className="flex items-start gap-3">
          <span
            className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-cofind-secondary/10 text-cofind-secondary"
            aria-hidden="true"
          >
            <PinIcon className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <h2
              id="location-consent-title"
              className="font-display text-base font-bold leading-snug text-cofind-ink"
            >
              Aktifkan lokasi Anda?
            </h2>
            <p className="mt-1 text-sm leading-relaxed text-cofind-muted">
              Dipakai untuk menampilkan jarak ke coffee shop dan menyaring peta, termasuk saat
              meminta rekomendasi. Lokasi hanya diproses di browser Anda dan tidak dikirim ke server.
            </p>
            {error ? (
              <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-300">
                {error}
              </p>
            ) : null}
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={onAccept}
                disabled={loading}
                className={`inline-flex min-h-11 items-center justify-center rounded-control bg-cofind-primary px-4 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover disabled:cursor-not-allowed disabled:opacity-60 ${FOCUS_RING}`}
              >
                {loading ? 'Mendeteksi lokasi…' : error ? 'Coba lagi' : 'Aktifkan lokasi'}
              </button>
              <button
                type="button"
                onClick={onDecline}
                disabled={loading}
                className={`inline-flex min-h-11 items-center justify-center rounded-control border border-cofind-rule bg-cofind-surface px-4 text-sm font-medium text-cofind-ink transition-colors duration-200 hover:bg-cofind-paper disabled:cursor-not-allowed disabled:opacity-60 ${FOCUS_RING}`}
              >
                Tidak sekarang
              </button>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
