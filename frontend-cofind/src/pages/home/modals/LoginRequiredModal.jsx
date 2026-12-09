import React from 'react';
import { Link } from 'react-router-dom';

/**
 * Modal untuk tamu yang mencoba memakai pill atau kata kunci.
 * `context`: 'pill' | 'free_text' (menentukan teks penjelasan).
 */
export default function LoginRequiredModal({ open, context, onClose }) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-[105] flex items-center justify-center p-4 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="pill-login-modal-title"
    >
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
        aria-hidden="true"
        onClick={onClose}
      />
      <div className="relative z-10 w-full max-w-md rounded-2xl border border-gray-200 bg-white p-6 shadow-2xl dark:border-gray-700 dark:bg-gray-900">
        <h3
          id="pill-login-modal-title"
          className="text-lg font-bold text-gray-900 dark:text-white"
        >
          Login diperlukan
        </h3>
        <p className="mt-3 text-sm leading-relaxed text-gray-600 dark:text-gray-300">
          {context === 'free_text' ? (
            <>
              Masuk ke akun Cofind untuk menggunakan pencarian kata kunci dan mendapatkan rekomendasi
              coffee shop dari analisis ulasan (BM25 + semantic search).
            </>
          ) : (
            <>
              Login untuk menggunakan fitur analisis LLM — dapatkan rekomendasi coffee shop berdasarkan
              konteks aktivitas dan ulasan pengunjung.
            </>
          )}
        </p>
        <div className="mt-6 flex flex-wrap items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-full px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-100 dark:text-gray-200 dark:hover:bg-gray-800"
          >
            Tutup
          </button>
          <Link
            to="/login"
            onClick={onClose}
            className="inline-flex rounded-full bg-cofind-primary px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-cofind-primary-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-2 dark:focus-visible:ring-offset-gray-900"
          >
            Masuk
          </Link>
        </div>
      </div>
    </div>
  );
}
