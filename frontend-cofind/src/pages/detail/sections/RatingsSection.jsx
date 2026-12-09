import React, { useMemo } from 'react';
import ShopVotesSummary from '../../../components/ShopVotesSummary';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';
import { starCountsToRatingCounts } from '../normalizeShop';

/** Ringkasan bintang ulasan dari database (terbuka untuk tamu). */
export default function RatingsSection({ summary }) {
  const ratingCounts = useMemo(
    () => ({ rating_counts: starCountsToRatingCounts(summary?.star_counts) }),
    [summary],
  );

  return (
    <LazyFadeIn className="mt-6 sm:mt-8">
    <div className="mt-6 sm:mt-8">
      <div className="mb-4">
        <h2 className="text-xl sm:text-2xl font-bold text-gray-900 dark:text-white">
          Ratings
        </h2>
        {summary?.review_star_total > 0
          && summary?.average_rating != null && (
          <p className="mt-1 text-sm text-cofind-muted">
            Rata-rata{' '}
            <span className="font-semibold text-cofind-ink tabular-nums">
              {Number(summary.average_rating).toFixed(1)}
            </span>
            {' '}dari{' '}
            {Number(summary.review_star_total).toLocaleString('id-ID')}{' '}
            ulasan di database
          </p>
        )}
      </div>
      <ShopVotesSummary
        summary={ratingCounts}
        readOnly
      />
    </div>
    </LazyFadeIn>
  );
}
