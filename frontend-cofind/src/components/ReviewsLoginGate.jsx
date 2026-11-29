import React from 'react';
import { Link } from 'react-router-dom';
import { cn } from '../utils/cn';
import {
  COLLECTION_CTA_PRIMARY,
  COLLECTION_CTA_SECONDARY,
} from './CollectionPageLayout';

/**
 * Gate inline untuk blok ulasan (detail toko, aside, profil) saat tamu belum login.
 */
export default function ReviewsLoginGate({
  compact = false,
  shopName = '',
  placeId = null,
  returnPath = null,
  className = '',
}) {
  const fallbackPath =
    returnPath
    || (typeof window !== 'undefined' ? window.location.pathname : '/');
  const loginState = placeId
    ? {
        from: {
          pathname: `/shop/${placeId}`,
          search: '?scrollToReview=true',
        },
        placeId,
        shopName,
        scrollToReview: true,
      }
    : { from: { pathname: fallbackPath } };

  return (
    <div
      className={cn(
        'rounded-panel border border-cofind-rule bg-cofind-paper text-center',
        compact ? 'px-4 py-8 sm:px-6' : 'px-6 py-10 sm:px-10 sm:py-12',
        className,
      )}
    >
      <div
        className={cn(
          'mx-auto mb-5 flex items-center justify-center rounded-full border border-cofind-rule bg-cofind-surface text-cofind-secondary',
          compact ? 'h-14 w-14' : 'h-[4.5rem] w-[4.5rem]',
        )}
      >
        <svg
          className={compact ? 'h-7 w-7' : 'h-9 w-9'}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
          aria-hidden
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={1.75}
            d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"
          />
        </svg>
      </div>

      <p className="text-sm font-medium text-cofind-secondary">Ulasan komunitas</p>
      <h3
        className={cn(
          'mt-2 font-display font-bold text-cofind-ink',
          compact ? 'text-lg' : 'text-xl sm:text-[1.35rem]',
        )}
      >
        Login diperlukan untuk membaca ulasan
      </h3>
      <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-cofind-muted">
        {shopName
          ? `Masuk atau daftar untuk melihat pengalaman pengunjung tentang ${shopName}.`
          : 'Masuk atau daftar untuk melihat ulasan dari komunitas Cofind dan Google.'}
      </p>

      <div
        className={cn(
          'mt-6 flex flex-col items-stretch gap-2.5',
          compact ? 'sm:flex-row sm:justify-center' : 'sm:flex-row sm:items-center sm:justify-center',
        )}
      >
        <Link
          to="/login"
          state={loginState}
          className={cn(COLLECTION_CTA_PRIMARY, 'w-full sm:w-auto')}
        >
          Masuk atau daftar
        </Link>
        <Link to="/" className={cn(COLLECTION_CTA_SECONDARY, 'w-full sm:w-auto')}>
          Kembali ke beranda
        </Link>
      </div>
    </div>
  );
}