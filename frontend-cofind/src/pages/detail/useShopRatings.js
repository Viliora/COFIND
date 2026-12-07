import { useEffect, useState } from 'react';
import { API_BASE } from '../../config/apiBase.js';
import { authService } from '../../services/authService';
import { normalizeReviewRatingSummary } from './normalizeShop';

/**
 * Rating coffee shop: ringkasan bintang ulasan, ringkasan vote semua user, vote milik user,
 * dan simpan vote. Ulasan baru (dari ReviewList) memicu muat ulang ketiganya, karena rating
 * dan ulasan satu kesatuan.
 *
 * Catatan T20 (docs/refactor/temuan.md): modal vote saat ini tidak punya tombol pembuka,
 * tetapi data vote tetap dimuat seperti sebelum refactor.
 */
export function useShopRatings({ placeId, isAuthenticated, user, setReviewRatingSummary, notify }) {
  const [voteSummary, setVoteSummary] = useState(null);
  const [myVote, setMyVote] = useState(null);
  const [isVoteModalOpen, setIsVoteModalOpen] = useState(false);
  const [isSubmittingVote, setIsSubmittingVote] = useState(false);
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

  const fetchVoteSummary = async (pid) => {
    if (!pid) return;
    try {
      const response = await fetch(`${API_BASE}/api/coffeeshops/${encodeURIComponent(pid)}/votes/summary`);
      if (response.ok) {
        const payload = await response.json();
        if (payload?.status === 'success') {
          setVoteSummary(payload);
        }
      }
    } catch (err) {
      console.error('[ShopDetail] Error fetching vote summary:', err);
    }
  };

  const fetchMyVote = async (pid) => {
    if (!pid || !isAuthenticated || !user?.id) {
      setMyVote(null);
      return;
    }
    try {
      const response = await fetch(
        `${API_BASE}/api/coffeeshops/${encodeURIComponent(pid)}/votes/me?user_id=${Number(user.id)}`,
        { headers: authService.getAuthHeaders() },
      );
      if (response.ok) {
        const payload = await response.json();
        setMyVote(payload?.vote || null);
      }
    } catch (err) {
      console.error('[ShopDetail] Error fetching my vote:', err);
    }
  };

  useEffect(() => {
    if (!placeId) return;
    fetchVoteSummary(placeId);
    fetchMyVote(placeId);
    fetchReviewRatingSummary(placeId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [placeId, isAuthenticated, user?.id]);

  useEffect(() => {
    if (!placeId || !newReview) return;
    fetchReviewRatingSummary(placeId);
    fetchVoteSummary(placeId);
    fetchMyVote(placeId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [newReview, placeId]);

  const handleSubmitVote = async (voteData) => {
    const pid = placeId;
    if (!pid || !user?.id) return;

    // Rating wajib; ulasan teks opsional.
    if (!voteData?.rating) {
      notify('error', 'Pilih rating terlebih dahulu.');
      setIsVoteModalOpen(true);
      return;
    }

    setIsSubmittingVote(true);
    try {
      const response = await fetch(`${API_BASE}/api/coffeeshops/${encodeURIComponent(pid)}/votes`, {
        method: 'POST',
        headers: authService.getAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ user_id: Number(user.id), ...voteData }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok || payload?.status !== 'success') {
        notify('error', payload?.message || 'Gagal menyimpan rating');
        return;
      }
      notify('added', 'Rating dan ulasan berhasil disimpan!');
      setIsVoteModalOpen(false);
      await Promise.all([fetchVoteSummary(pid), fetchMyVote(pid)]);
    } catch (err) {
      console.error('[ShopDetail] Error submitting vote:', err);
      notify('error', 'Terjadi kesalahan saat menyimpan vote');
    } finally {
      setIsSubmittingVote(false);
    }
  };

  return {
    voteSummary,
    myVote,
    isVoteModalOpen,
    closeVoteModal: () => setIsVoteModalOpen(false),
    isSubmittingVote,
    handleSubmitVote,
    newReview,
    handleReviewSubmitted: (review) => setNewReview(review),
  };
}
