import React, { useState } from 'react';
import { useAuth } from '../context/authContext';
import { Link } from 'react-router-dom';

import { API_BASE } from '../config/apiBase.js';
import { authService } from '../services/authService';

const ReviewForm = ({
  placeId,
  shopName,
  onReviewSubmitted,
  compact = false,
}) => {
  const { user, isAuthenticated } = useAuth();
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [showSuccessPopup, setShowSuccessPopup] = useState(false);

  const resetForm = () => {
    setText('');
    setError('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    if (!user?.id) {
      setError('Sesi Anda telah berakhir. Silakan login kembali.');
      return;
    }
    if (!text.trim()) {
      setError('Silakan tulis pengalaman Anda.');
      return;
    }
    if (!placeId) {
      setError('ID tempat tidak valid.');
      return;
    }
    const submittedText = text.trim();
    const tempId = `optimistic-${Date.now()}`;
    const optimisticReview = {
      id: tempId,
      _pending: true,
      place_id: placeId,
      text: submittedText,
      rating: 5,
      user_id: user.id,
      created_at: new Date().toISOString(),
      like_count: 0,
      user_has_liked: false,
      profiles: { username: user?.username, full_name: user?.full_name },
      username: user?.username,
      full_name: user?.full_name,
    };

    onReviewSubmitted?.(optimisticReview);
    resetForm();
    setShowSuccessPopup(true);
    setTimeout(() => setShowSuccessPopup(false), 2500);

    setLoading(true);
    try {
      const payload = {
        user_id: user.id,
        place_id: placeId,
        rating: 5,
        text: submittedText,
      };
      const response = await fetch(`${API_BASE}/api/reviews`, {
        method: 'POST',
        headers: authService.getAuthHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok || data.status !== 'success') {
        onReviewSubmitted?.(null, { rollbackTempId: tempId });
        setError(data.message || 'Gagal menyimpan review.');
        setText(submittedText);
        return;
      }
      onReviewSubmitted?.(
        {
          ...data.review,
          profiles: { username: user?.username, full_name: user?.full_name },
          source: 'local',
        },
        { replaceTempId: tempId },
      );
    } catch (err) {
      onReviewSubmitted?.(null, { rollbackTempId: tempId });
      setError('Terjadi kesalahan: ' + (err.message || 'Unknown error'));
      setText(submittedText);
    } finally {
      setLoading(false);
    }
  };

  if (!isAuthenticated) {
    return (
      <div className={`rounded-panel border border-cofind-rule bg-cofind-paper ${compact ? 'p-4 text-center' : 'p-6'}`}>
        <div className="text-center">
          <h3 className={`font-display font-semibold text-cofind-ink ${compact ? 'mb-1 text-base' : 'mb-2 text-lg'}`}>
            Ingin memberikan ulasan?
          </h3>
          <p className={`text-cofind-muted ${compact ? 'mb-3 text-xs' : 'mb-4'}`}>
            Masuk untuk menulis tentang {shopName}
          </p>
          <Link
            to="/login"
            state={{ from: { pathname: `/shop/${placeId}`, search: '?scrollToReview=true' }, placeId, shopName, scrollToReview: true }}
            className={`inline-flex items-center gap-2 rounded-control bg-cofind-primary font-semibold text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover ${compact ? 'px-4 py-2 text-sm' : 'px-6 py-3'}`}
          >
            Masuk untuk ulasan
          </Link>
        </div>
      </div>
    );
  }

  return (
    <>
      {showSuccessPopup && (
        <div className="fixed inset-0 z-[110] flex items-center justify-center p-4 pointer-events-none">
          <div className="bg-white dark:bg-zinc-800 rounded-xl shadow-2xl border border-amber-200 dark:border-amber-700 px-6 py-4 flex items-center gap-3 animate-fadeIn max-w-sm">
            <div className="w-10 h-10 rounded-full bg-green-100 dark:bg-green-900/40 flex items-center justify-center flex-shrink-0">
              <svg className="w-6 h-6 text-green-600 dark:text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <p className="text-gray-900 dark:text-white font-medium">Review berhasil di input</p>
          </div>
        </div>
      )}

      <div
        className={
          compact
            ? 'border-0 bg-transparent dark:bg-transparent'
            : 'rounded-2xl border border-gray-200 bg-white shadow-sm dark:border-zinc-700 dark:bg-zinc-800'
        }
      >
        <div className={compact ? 'p-0' : 'p-5 sm:p-6'}>
          <form onSubmit={handleSubmit} className={compact ? 'space-y-2.5' : 'space-y-4'}>
            <div>
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                rows={compact ? 3 : 4}
                className="w-full resize-none rounded-control border border-cofind-rule bg-cofind-surface px-3 py-2 text-sm text-cofind-ink placeholder:text-cofind-muted focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25 dark:border-zinc-600 dark:bg-zinc-900 dark:text-gray-100"
                placeholder="Bagikan pengalaman Anda tentang tempat ini"
              />
            </div>

            {error && (
              <p className="text-sm text-red-600 dark:text-red-400">{error}</p>
            )}
            {success && (
              <p className="text-sm text-green-600 dark:text-green-400 font-medium">{success}</p>
            )}

            <div className="flex justify-end gap-2">
              <button
                type="submit"
                disabled={loading}
                className={`rounded-control bg-cofind-primary font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover disabled:opacity-60 ${compact ? 'px-3 py-1.5 text-sm' : 'px-4 py-2'}`}
              >
                {loading ? 'Mengirim…' : 'Posting'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </>
  );
};

export default ReviewForm;
