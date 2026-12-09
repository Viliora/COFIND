import { useEffect, useState } from 'react';
import { API_BASE } from '../../config/apiBase.js';
import { authService } from '../../services/authService';
import { normalizeReviewRatingSummary } from './normalizeShop';

/**
 * Rating coffee shop: ringkasan bintang ulasan. Rating diberikan lewat form ulasan
 * (ReviewList), jadi ulasan baru memicu muat ulang ringkasan ini.
 */
export function useShopRatings({ placeId, isAuthenticated, user, setReviewRatingSummary }) {
  /** Ulasan terakhir yang dikirim; memicu refetch dan diteruskan ke ReviewList. */
  const [newReview, setNewReview] = useState(null);

  const fetchReviewRatingSummary = async (pid) => {
    if (!pid) return;
    try {
      const response = await fetch(
        `${API_BASE}/api/coffeeshops/${encodeURIComponent(pid)}/reviews/rating-summary`,
        { headers: authService.getAuthHeaders() },
      );
      if (!response.ok) {
        setReviewRatingSummary(null);
        return;
      }
      const payload = await response.json();
      if (payload?.status === 'success') {
        setReviewRatingSummary(normalizeReviewRatingSummary(payload));
      }
    } catch (err) {
      console.error('[ShopDetail] Error fetching review rating summary:', err);
      setReviewRatingSummary(null);
    }
  };

  useEffect(() => {
    if (!placeId) return;
    fetchReviewRatingSummary(placeId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [placeId, isAuthenticated, user?.id]);

  useEffect(() => {
    if (!placeId || !newReview) return;
    fetchReviewRatingSummary(placeId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [newReview, placeId]);

  return {
    newReview,
    handleReviewSubmitted: (review) => setNewReview(review),
  };
}
