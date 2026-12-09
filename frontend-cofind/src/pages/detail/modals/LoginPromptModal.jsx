import React from 'react';

const ACTION_TEXT = {
  favorite: 'menambahkan ke favorit',
  vote: 'memberikan vote',
};

/**
 * Konfirmasi login untuk tamu yang menekan aksi khusus pengguna.
 * `action`: 'favorite' | 'wantToVisit' | 'vote'; null = modal tertutup.
 */
export default function LoginPromptModal({ action, onCancel, onConfirm }) {
  if (!action) return null;
  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white dark:bg-zinc-800 rounded-xl p-6 max-w-md w-full shadow-2xl">
        <h3 className="text-xl font-semibold text-gray-900 dark:text-white mb-4">
          Login Diperlukan
        </h3>
        <p className="text-gray-700 dark:text-gray-300 mb-6">
          Untuk {ACTION_TEXT[action] || 'menyimpan rencana kunjungan'},
          Anda perlu login terlebih dahulu. Apakah Anda ingin login sekarang?
        </p>
        <div className="flex justify-end gap-3">
          <button
            onClick={onCancel}
            className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 bg-gray-100 dark:bg-zinc-700 rounded-lg hover:bg-gray-200 dark:hover:bg-zinc-600 transition-colors"
          >
            Tidak
          </button>
          <button
            onClick={onConfirm}
            className="px-4 py-2 text-sm font-medium text-white bg-amber-600 rounded-lg hover:bg-amber-700 transition-colors"
          >
            Ya, Login
          </button>
        </div>
      </div>
    </div>
  );
}
