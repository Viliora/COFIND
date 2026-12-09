import React from 'react';

/**
 * Dialog sebelum meminta rekomendasi (bila lokasi belum disetujui):
 * pakai lokasi saat ini, lanjut tanpa lokasi, atau batal.
 */
export default function LocationChoiceModal({
  open,
  error,
  locationLoading,
  submitting,
  recommendLoading,
  onUseLocation,
  onWithoutLocation,
  onCancel,
}) {
  if (!open) return null;
  const choiceDisabled = submitting || locationLoading || recommendLoading;
  return (
    <div
      className="fixed inset-0 z-[105] flex items-center justify-center p-4 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="location-choice-modal-title"
    >
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
        aria-hidden="true"
        onClick={onCancel}
      />
      <div className="relative z-10 w-full max-w-md rounded-2xl border border-gray-200 bg-white p-6 shadow-2xl dark:border-gray-700 dark:bg-gray-900">
        <h3
          id="location-choice-modal-title"
          className="text-lg font-bold text-gray-900 dark:text-white"
        >
          Gunakan lokasi untuk rekomendasi?
        </h3>
        <p className="mt-2 text-sm leading-relaxed text-gray-600 dark:text-gray-300">
          Lokasi membantu menampilkan perkiraan jarak ke coffee shop yang direkomendasikan
          dan menyaring peta di beranda. Anda tetap bisa melihat rekomendasi tanpa membagikan lokasi.
        </p>
        {!!error && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-200"
          >
            {error}
          </div>
        )}
        <div className="mt-6 space-y-2.5">
          <button
            type="button"
            onClick={onUseLocation}
            disabled={choiceDisabled}
            className="flex w-full items-center gap-3 rounded-panel border border-cofind-primary/40 bg-cofind-primary px-4 py-3.5 text-left text-cofind-on-primary shadow-cofind-md transition hover:bg-cofind-primary-hover disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-2"
          >
            <span
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-white/15 text-lg"
              aria-hidden
            >
              📍
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold leading-snug">
                {locationLoading || submitting
                  ? 'Mendeteksi lokasi...'
                  : 'Gunakan lokasi saat ini'}
              </span>
              <span className="mt-0.5 block text-xs font-normal text-cofind-on-primary/90">
                Jarak ke coffee shop & peta di beranda lebih relevan
              </span>
            </span>
          </button>
          <button
            type="button"
            onClick={onWithoutLocation}
            disabled={choiceDisabled}
            className="flex w-full items-center gap-3 rounded-xl border border-gray-200 bg-gray-50 px-4 py-3.5 text-left transition hover:border-gray-300 hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-60 dark:border-gray-600 dark:bg-gray-800/80 dark:hover:border-gray-500 dark:hover:bg-gray-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-gray-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-gray-900"
          >
            <span
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-white text-lg shadow-sm dark:bg-gray-700"
              aria-hidden
            >
              ☕
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold text-gray-900 dark:text-gray-100">
                Lanjutkan tanpa lokasi
              </span>
              <span className="mt-0.5 block text-xs text-gray-600 dark:text-gray-400">
                Rekomendasi tetap ditampilkan tanpa jarak
              </span>
            </span>
          </button>
          <div className="flex justify-center pt-1">
            <button
              type="button"
              onClick={onCancel}
              disabled={submitting || locationLoading}
              className="rounded-full px-4 py-2 text-sm font-medium text-gray-500 hover:text-gray-800 hover:bg-gray-100 disabled:opacity-60 dark:text-gray-400 dark:hover:text-gray-200 dark:hover:bg-gray-800"
            >
              Batal
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
