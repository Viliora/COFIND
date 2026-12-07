import { describe, expect, it } from 'vitest';
import { mergePlacesMetaWithReviewSummary } from './googlePlacesDisplay.js';

describe('mergePlacesMetaWithReviewSummary', () => {
  const googleMeta = { rating: 4.9, userRatingsTotal: 1200, openNow: true };

  it('mengganti rating Google dengan rata-rata ulasan DB', () => {
    const merged = mergePlacesMetaWithReviewSummary(googleMeta, {
      average_rating: 4.35,
      review_star_total: 40,
      star_counts: {},
    });
    expect(merged.rating).toBe(4.35);
    expect(merged.userRatingsTotal).toBe(40);
    expect(merged.ratingsFromReviews).toBe(true);
  });

  it('menyembunyikan rating Google jika belum ada ulasan di DB', () => {
    const merged = mergePlacesMetaWithReviewSummary(googleMeta, {
      average_rating: null,
      review_star_total: 0,
      star_counts: {},
    });
    expect(merged.rating).toBeNull();
    expect(merged.userRatingsTotal).toBe(0);
    expect(merged.ratingsFromReviews).toBe(true);
  });
});