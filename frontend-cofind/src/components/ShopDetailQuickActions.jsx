import React from 'react';
import { cn } from '../utils/cn';

function BookmarkIcon({ filled }) {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill={filled ? 'currentColor' : 'none'}
      stroke="currentColor"
      strokeWidth="1.75"
      aria-hidden
    >
      <path d="M19 21l-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function HeartIcon({ filled }) {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill={filled ? 'currentColor' : 'none'}
      stroke="currentColor"
      strokeWidth="1.75"
      aria-hidden
    >
      <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z" />
    </svg>
  );
}

/** Favorit & rencana kunjungan — pojok kanan bawah viewport. */
export default function ShopDetailQuickActions({
  isFavorite,
  isWantToVisit,
  onToggleFavorite,
  onToggleWantToVisit,
}) {
  const baseBtn =
    'group flex h-14 w-14 items-center justify-center rounded-full border shadow-cofind-lg transition-[transform,box-shadow,background-color] duration-200 ease-out focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 hover:scale-[1.04] active:scale-[0.98]';

  return (
    <aside
      className={cn(
        'pointer-events-none fixed z-[60] flex flex-col-reverse gap-3',
        'bottom-[max(1.25rem,env(safe-area-inset-bottom))]',
        'right-[max(1.25rem,env(safe-area-inset-right))]',
      )}
      aria-label="Tindakan cepat toko"
    >
      <div className="pointer-events-auto flex flex-col-reverse gap-3">
        <button
          type="button"
          data-testid="shop-toggle-favorite"
          onClick={onToggleFavorite}
          title={isFavorite ? 'Hapus favorit' : 'Tambah favorit'}
          aria-pressed={isFavorite}
          className={cn(
            baseBtn,
            isFavorite
              ? 'border-rose-700 bg-rose-700 text-white hover:bg-rose-800 focus-visible:outline-rose-800'
              : 'border-cofind-rule bg-cofind-surface text-rose-700 hover:bg-cofind-paper focus-visible:outline-rose-700',
          )}
        >
          <HeartIcon filled={isFavorite} />
          <span className="sr-only">{isFavorite ? 'Hapus favorit' : 'Tambah favorit'}</span>
        </button>

        <button
          type="button"
          onClick={onToggleWantToVisit}
          title={isWantToVisit ? 'Hapus dari rencana kunjungan' : 'Simpan ke rencana kunjungan'}
          aria-pressed={isWantToVisit}
          className={cn(
            baseBtn,
            isWantToVisit
              ? 'border-cofind-secondary bg-cofind-secondary text-cofind-on-secondary hover:bg-cofind-secondary-hover focus-visible:outline-cofind-secondary'
              : 'border-cofind-rule bg-cofind-surface text-cofind-secondary hover:bg-cofind-paper focus-visible:outline-cofind-secondary',
          )}
        >
          <BookmarkIcon filled={isWantToVisit} />
          <span className="sr-only">
            {isWantToVisit ? 'Hapus dari rencana kunjungan' : 'Simpan ke rencana kunjungan'}
          </span>
        </button>
      </div>
    </aside>
  );
}