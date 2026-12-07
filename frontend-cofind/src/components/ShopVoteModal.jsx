import React, { useEffect, useState } from 'react';
import { RATING_META } from '../constants/shopVoteMeta';
import { VoteBarGroup } from './ShopVotesSummary';


/**
 * Modal rating + ulasan untuk coffee shop (satu kesatuan, satu entri per pengguna):
 * - Rating (love/like/ok/dislike/hate): WAJIB
 * - Ulasan teks: opsional (kosong = hanya memberi rating)
 */
const ShopVoteModal = ({ isOpen, onClose, shopName, summary, myVote, onSubmit, isSubmitting }) => {
  const [text, setText] = useState(myVote?.text || '');
  const [rating, setRating] = useState(myVote?.rating || null);

  useEffect(() => {
    if (isOpen) {
      setText(myVote?.text || '');
      setRating(myVote?.rating || null);
    }
  }, [isOpen, myVote]);

  useEffect(() => {
    if (!isOpen) return;
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const handleKeyDown = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.body.style.overflow = originalOverflow;
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleSubmit = () => {
    if (!rating) return;
    onSubmit({
      // Ulasan teks opsional; string kosong = hanya memberi rating.
      text: text.trim(),
      rating,
    });
  };

  const ratingCounts = summary?.rating_counts || {};

  const maxRating = Math.max(1, ...RATING_META.map((r) => ratingCounts[r.key] || 0));

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center p-4 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="shop-vote-modal-title"
    >
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="relative z-10 w-full max-w-2xl max-h-[90vh] bg-white dark:bg-zinc-900 rounded-2xl shadow-2xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between gap-3 px-5 sm:px-6 py-4 border-b border-gray-200 dark:border-zinc-700 bg-gray-50 dark:bg-zinc-800/60">
          <div className="flex items-center gap-2 min-w-0">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-amber-100 dark:bg-amber-900/30 text-lg">
              ⭐
            </span>
            <h2 id="shop-vote-modal-title" className="text-base sm:text-lg font-bold text-gray-900 dark:text-white truncate">
              Beri rating &amp; ulasan untuk {shopName || 'coffee shop ini'}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex-shrink-0 inline-flex h-9 w-9 items-center justify-center rounded-full bg-white/80 text-gray-600 hover:bg-white hover:text-gray-900 dark:bg-zinc-700 dark:text-gray-300 dark:hover:bg-zinc-600 shadow-sm transition-colors cursor-pointer"
            aria-label="Tutup modal"
          >
            <svg className="w-5 h-5" viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
            </svg>
          </button>
        </div>

        {/* Body */}
        <div className="overflow-y-auto px-5 sm:px-6 py-5 space-y-6">
          <section className="flex flex-col gap-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300">
              Rating <span className="text-red-500" aria-hidden="true">*</span>
              <span className="ml-1 font-normal normal-case text-gray-400">wajib diisi</span>
            </p>
            <VoteBarGroup
              titleEmoji="❤️"
              items={RATING_META}
              counts={ratingCounts}
              maxCount={maxRating}
              selectedKey={rating}
              onSelect={(key) => setRating((prev) => (prev === key ? null : key))}
              isSubmitting={isSubmitting}
            />
          </section>

          <section>
            <label htmlFor="shop-vote-review-text" className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300">
              Ulasan <span className="font-normal normal-case text-gray-400">(opsional)</span>
            </label>
            <textarea
              id="shop-vote-review-text"
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={3}
              maxLength={2000}
              disabled={isSubmitting}
              className="w-full resize-none rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 placeholder:text-gray-400 focus:border-amber-500 focus:outline-none focus:ring-2 focus:ring-amber-500/25 dark:border-zinc-600 dark:bg-zinc-900 dark:text-gray-100"
              placeholder="Ceritakan pengalaman Anda (boleh dikosongkan jika hanya ingin memberi rating)"
            />
          </section>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-3 px-5 sm:px-6 py-4 border-t border-gray-200 dark:border-zinc-700 bg-gray-50 dark:bg-zinc-800/60">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-lg text-sm font-medium text-gray-600 hover:bg-gray-200 dark:text-gray-300 dark:hover:bg-zinc-700 transition-colors cursor-pointer"
          >
            Batal
          </button>
          <button
            type="button"
            onClick={handleSubmit}
            disabled={isSubmitting || !rating}
            title={!rating ? 'Pilih rating terlebih dahulu' : undefined}
            className="px-5 py-2 rounded-lg text-sm font-semibold bg-amber-600 hover:bg-amber-700 text-white shadow-sm transition-colors disabled:opacity-60 disabled:cursor-not-allowed cursor-pointer"
          >
            {isSubmitting ? 'Menyimpan...' : 'Simpan'}
          </button>
        </div>
      </div>
    </div>
  );
};

export default ShopVoteModal;
