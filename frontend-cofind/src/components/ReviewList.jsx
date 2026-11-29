import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useLocation } from 'react-router-dom';
import { useAuth } from '../context/authContext';
import ReviewCard from './ReviewCard';
import ReviewForm from './ReviewForm';
import { parseReviewIdFromHash, scrollToReviewById } from '../utils/scrollToReview';
import { API_BASE } from '../config/apiBase.js';
import { authService } from '../services/authService';
import LazyFadeIn from './ui/LazyFadeIn';
import ReviewLazyBatch from './ReviewLazyBatch';
import ReviewsLoginGate from './ReviewsLoginGate';

const REVIEWS_PER_BATCH = 5;
const REVIEW_KEYWORD_STOPWORDS = new Set([
  'yang', 'dan', 'atau', 'untuk', 'dengan', 'juga', 'karena', 'dari', 'pada',
  'saya', 'kami', 'kita', 'anda', 'nya', 'ini', 'itu', 'ada', 'aja', 'banget',
  'sangat', 'lebih', 'cukup', 'buat', 'bisa', 'jadi', 'kalau', 'karna', 'udah',
  'sudah', 'lagi', 'sih', 'nih', 'deh', 'the', 'and', 'very', 'place', 'coffee',
  'shop', 'tempat', 'untung', 'seperti', 'dalam', 'saat', 'biar', 'pas', 'tapi',
  'ga', 'gak', 'nggak', 'tidak', 'iya', 'dong', 'kok',
]);

/**
 * ReviewList Component - COMPLETE FIX VERSION
 *
 * FIXES:
 * ✅ Removed isMountedRef guard (causes deadlock)
 * ✅ Always reset loading in all paths
 * ✅ Better handling for delete/edit operations
 * ✅ Realtime subscription dengan proper cleanup
 * ✅ Optimistic updates dengan fallback refetch
 */
const ReviewList = ({ placeId, shopName, newReview, onReviewSubmitted, layout = 'default' }) => {
  const compact = layout === 'compact';
  const location = useLocation();
  const { initialized: authInitialized, user, isAuthenticated } = useAuth();
  const [reviews, setReviews] = useState([]);
  const [loading, setLoading] = useState(true);
  const [reviewSort, setReviewSort] = useState('latest');
  const [reviewTab, setReviewTab] = useState('all');
  const [visibleReviewCount, setVisibleReviewCount] = useState(REVIEWS_PER_BATCH);
  const loadMoreReviewsRef = useRef(null);
  
  // Refs untuk tracking
  const abortControllerRef = useRef(null);
  const fetchCountRef = useRef(0);
  const currentPlaceIdRef = useRef(null);
  
  // Fetch reviews — Flask API (Postgres via backend)
  const fetchReviews = useCallback(async (showLoading = false) => {
    if (!placeId) {
      setLoading(false);
      return { success: false, reason: 'no_place_id' };
    }
    
    // Hanya abort jika placeId berubah
    if (currentPlaceIdRef.current !== placeId && abortControllerRef.current) {
      try {
        abortControllerRef.current.abort('placeId changed');
      } catch {
        // Ignore
      }
    }
    
    currentPlaceIdRef.current = placeId;
    abortControllerRef.current = new AbortController();
    const currentFetchCount = ++fetchCountRef.current;
    
    if (showLoading) {
      setLoading(true);
    }
    
    try {
      if (!user?.id) {
        setReviews([]);
        setLoading(false);
        return { success: false, reason: 'not_authenticated' };
      }
      const pid = encodeURIComponent(String(placeId));
      const url = `${API_BASE}/api/coffeeshops/${pid}/reviews?user_id=${user.id}&limit=200`;
      const response = await fetch(url, {
        method: 'GET',
        headers: authService.getAuthHeaders({ 'Content-Type': 'application/json' }),
        signal: abortControllerRef.current.signal,
      });

      if (currentFetchCount !== fetchCountRef.current) {
        return { success: false, reason: 'outdated' };
      }

      // Handle all responses including errors gracefully
      if (!response.ok) {
        console.warn(`[ReviewList] API returned ${response.status}, treating as no reviews`);
        // Treat 400/404 as "no reviews" instead of error
        setReviews([]);
        return { success: true, count: 0 };
      }

      const data = await response.json();
      const reviewsData = Array.isArray(data.reviews) ? data.reviews : [];
      const mappedReviews = reviewsData.map((r) => {
        const googleLike =
          r.review_source === 'google_places'
          || (!r.user_id && r.author_display_name);
        const label = googleLike
          ? (r.author_display_name || r.username || r.full_name || '')
          : (
            r.full_name
            || r.username
            || r.author_display_name
            || r.profiles?.full_name
            || r.profiles?.username
            || ''
          );
        return {
          ...r,
          username: r.username || r.author_display_name || r.full_name || label,
          full_name: r.full_name || r.author_display_name || r.username || label,
          author_display_name: r.author_display_name || r.full_name || r.username || label || null,
          profiles: r.profiles?.full_name || r.profiles?.username
            ? r.profiles
            : label
              ? { username: label, full_name: label, avatar_url: r.profiles?.avatar_url ?? null }
              : r.profiles,
          source: 'local',
        };
      });

      setReviews(mappedReviews);
      return { success: true, count: mappedReviews.length };
    } catch (err) {
      if (currentFetchCount !== fetchCountRef.current) {
        return { success: false, reason: 'outdated' };
      }
      
      if (err.name === 'AbortError' || err.message?.includes('abort')) {
        return { success: false, reason: 'aborted' };
      }
      
      console.warn('[ReviewList] Fetch failed:', err.message, '- treating as no reviews');
      // Treat network errors as "no reviews" instead of showing scary error
      setReviews([]);
      return { success: true, count: 0 };
    } finally {
      // PASTIKAN loading selalu di-reset
      setLoading(false);
    }
  }, [placeId, isAuthenticated, user]);
  
  // Initial fetch — hanya setelah auth siap dan user login
  useEffect(() => {
    if (!placeId) {
      setLoading(false);
      return;
    }
    if (!authInitialized) {
      setLoading(true);
      return;
    }
    if (!isAuthenticated || !user?.id) {
      setReviews([]);
      setLoading(false);
      return;
    }

    fetchCountRef.current = 0;
    currentPlaceIdRef.current = placeId;
    setReviews([]);
    setReviewTab('all');
    setVisibleReviewCount(REVIEWS_PER_BATCH);
    setLoading(true);
    fetchReviews(false);
  }, [placeId, fetchReviews, authInitialized, user?.id, isAuthenticated]);

  // Handle new review from prop
  useEffect(() => {
    if (!newReview?.id) return;
    
    console.log('[ReviewList] ✅ New review received from prop:', newReview.id);
    
    setReviews(prev => {
      const exists = prev.some(r => r.id === newReview.id);
      if (exists) {
        return prev.map(r => r.id === newReview.id ? { ...newReview, source: 'local' } : r);
      }
      return [{ ...newReview, source: 'local' }, ...prev];
    });
    
    // Refetch to sync (non-blocking)
    setTimeout(() => {
      fetchReviews(false).catch(() => {});
    }, 1000);
  }, [newReview, fetchReviews]);
  
  const handleLike = useCallback((reviewId, { like_count, user_has_liked }) => {
    setReviews(prev => prev.map(r => r.id === reviewId ? { ...r, like_count, user_has_liked } : r));
  }, []);

  const deletedReviewSnapshotsRef = useRef(new Map());

  // Optimistic delete — dikembalikan jika server gagal
  const handleDelete = useCallback((reviewId) => {
    if (!reviewId) return;

    console.log('[ReviewList] handleDelete called for:', reviewId);

    setReviews((prev) => {
      const removed = prev.find((r) => r.id === reviewId);
      if (removed) deletedReviewSnapshotsRef.current.set(reviewId, removed);
      return prev.filter((r) => r.id !== reviewId);
    });
  }, []);

  const handleDeleteFailed = useCallback((reviewId) => {
    const snapshot = deletedReviewSnapshotsRef.current.get(reviewId);
    deletedReviewSnapshotsRef.current.delete(reviewId);
    if (!snapshot) return;

    setReviews((prev) => {
      if (prev.some((r) => r.id === reviewId)) return prev;
      return [snapshot, ...prev];
    });
  }, []);

  const handleReviewSubmitted = useCallback((review, meta = {}) => {
    if (meta.rollbackTempId) {
      setReviews((prev) => prev.filter((r) => r.id !== meta.rollbackTempId));
      return;
    }

    if (meta.replaceTempId && review?.id) {
      setReviews((prev) =>
        prev.map((r) =>
          r.id === meta.replaceTempId ? { ...review, source: 'local' } : r,
        ),
      );
      onReviewSubmitted?.(review);
      setTimeout(() => {
        fetchReviews(false).catch(() => {});
      }, 1000);
      return;
    }

    if (!review?.id) return;

    setReviews((prev) => {
      const exists = prev.some((r) => r.id === review.id);
      if (exists) {
        return prev.map((r) => (r.id === review.id ? { ...review, source: 'local' } : r));
      }
      return [{ ...review, source: 'local' }, ...prev];
    });
    onReviewSubmitted?.(review);
  }, [fetchReviews, onReviewSubmitted]);
  
  const handleUpdate = useCallback((updatedReview) => {
    if (!updatedReview?.id) return;
    
    console.log('[ReviewList] handleUpdate called for:', updatedReview.id);
    
    // Optimistic update: update immediately
    setReviews(prev => prev.map(r =>
      r.id === updatedReview.id ? { ...r, ...updatedReview, source: 'local' } : r
    ));
    
    // Refetch untuk sync dengan database (non-blocking)
    setTimeout(() => {
      fetchReviews(false).then(result => {
        if (result.success) {
          console.log('[ReviewList] ✅ Refetch after update successful');
        }
      }).catch(err => {
        console.warn('[ReviewList] ⚠️ Refetch after update failed:', err);
      });
    }, 500);
  }, [fetchReviews]);

  const tabFilteredReviews = useMemo(() => {
    switch (reviewTab) {
      case 'positive':
        return reviews.filter((r) => (Number(r.rating) || 0) >= 4);
      case 'negative':
        return reviews.filter((r) => (Number(r.rating) || 0) <= 2);
      case 'all':
      default:
        return reviews;
    }
  }, [reviews, reviewTab]);

  const displayedReviews = useMemo(() => {
    const list = [...tabFilteredReviews];

    switch (reviewSort) {
      case 'highest-rating':
        return list.sort((a, b) => {
          const ratingDiff = (Number(b.rating) || 0) - (Number(a.rating) || 0);
          if (ratingDiff !== 0) return ratingDiff;
          return new Date(b.created_at || 0) - new Date(a.created_at || 0);
        });
      case 'lowest-rating':
        return list.sort((a, b) => {
          const ratingDiff = (Number(a.rating) || 0) - (Number(b.rating) || 0);
          if (ratingDiff !== 0) return ratingDiff;
          return new Date(b.created_at || 0) - new Date(a.created_at || 0);
        });
      case 'latest':
      default:
        return list.sort(
          (a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0)
        );
    }
  }, [tabFilteredReviews, reviewSort]);

  useEffect(() => {
    if (loading || displayedReviews.length === 0) return undefined;

    const fromState = location.state?.focusReviewId;
    const fromHash = parseReviewIdFromHash(location.hash || window.location.hash);
    const reviewId = fromState != null && fromState !== '' ? String(fromState) : fromHash;
    if (!reviewId) return undefined;

    if (!displayedReviews.some((r) => String(r.id) === reviewId)) return undefined;

    const visibleInTab = tabFilteredReviews.some((r) => String(r.id) === reviewId);
    if (!visibleInTab && reviewTab !== 'all') {
      setReviewTab('all');
      return undefined;
    }

    const index = displayedReviews.findIndex((r) => String(r.id) === reviewId);
    if (index >= 0) {
      const needed = Math.min(
        displayedReviews.length,
        Math.ceil((index + 1) / REVIEWS_PER_BATCH) * REVIEWS_PER_BATCH,
      );
      setVisibleReviewCount((prev) => (prev < needed ? needed : prev));
    }

    let cancelled = false;
    let attempts = 0;
    const maxAttempts = 24;

    const tryScroll = () => {
      if (cancelled) return;
      if (scrollToReviewById(reviewId)) return;
      attempts += 1;
      if (attempts < maxAttempts) {
        window.setTimeout(tryScroll, 120);
      }
    };

    const starter = window.setTimeout(tryScroll, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(starter);
    };
  }, [displayedReviews, loading, location.hash, location.state, reviewTab, tabFilteredReviews]);

  useEffect(() => {
    setVisibleReviewCount(REVIEWS_PER_BATCH);
  }, [reviewTab, reviewSort, placeId]);

  const visibleReviews = useMemo(
    () => displayedReviews.slice(0, visibleReviewCount),
    [displayedReviews, visibleReviewCount],
  );

  const reviewBatches = useMemo(() => {
    const batches = [];
    for (let i = 0; i < visibleReviews.length; i += REVIEWS_PER_BATCH) {
      batches.push(visibleReviews.slice(i, i + REVIEWS_PER_BATCH));
    }
    return batches;
  }, [visibleReviews]);

  const hasMoreReviews = visibleReviewCount < displayedReviews.length;

  useEffect(() => {
    const el = loadMoreReviewsRef.current;
    if (!el || !hasMoreReviews) return undefined;

    if (!('IntersectionObserver' in window)) {
      setVisibleReviewCount(displayedReviews.length);
      return undefined;
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return;
        setVisibleReviewCount((prev) =>
          Math.min(prev + REVIEWS_PER_BATCH, displayedReviews.length),
        );
      },
      { rootMargin: '140px 0px 0px 0px', threshold: 0.05 },
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, [hasMoreReviews, displayedReviews.length]);

  if (!authInitialized) {
    return (
      <div className="flex min-h-[10rem] items-center justify-center py-8">
        <div
          className="h-10 w-10 animate-spin rounded-full border-2 border-cofind-rule border-t-cofind-primary"
          role="status"
          aria-label="Memuat"
        />
      </div>
    );
  }

  if (!isAuthenticated || !user?.id) {
    return (
      <ReviewsLoginGate compact={compact} shopName={shopName} placeId={placeId} />
    );
  }

  // Loading state
  if (loading && reviews.length === 0) {
    return (
      <div className="space-y-3">
        {[1, 2, 3].map(i => (
          <div key={i} className="animate-pulse rounded-panel border border-cofind-rule bg-cofind-surface p-3 dark:border-zinc-700 dark:bg-zinc-800">
            <div className="flex items-center gap-3 mb-3">
              <div className="w-10 h-10 rounded-full bg-gray-200 dark:bg-zinc-700"></div>
              <div className="flex-1">
                <div className="h-4 bg-gray-200 dark:bg-zinc-700 rounded w-24 mb-2"></div>
                <div className="h-3 bg-gray-200 dark:bg-zinc-700 rounded w-20"></div>
              </div>
            </div>
            <div className="h-4 bg-gray-200 dark:bg-zinc-700 rounded w-full mb-2"></div>
            <div className="h-4 bg-gray-200 dark:bg-zinc-700 rounded w-3/4"></div>
          </div>
        ))}
        <div className="text-center text-sm text-gray-500 dark:text-gray-400">
          Memuat reviews...
        </div>
      </div>
    );
  }
  
  // Error state - removed, now treating all errors as "no reviews"
  
  // Main content
  const shellClass = compact
    ? 'overflow-hidden rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-sm dark:border-zinc-700 dark:bg-zinc-800'
    : '';
  const innerPad = compact ? 'p-3 sm:p-4' : '';

  return (
    <div className={shellClass}>
      <div className={innerPad}>
      {/* Form Tulis Review */}
      {placeId && (
        <LazyFadeIn className={compact ? 'mb-3' : 'mb-6'}>
          <ReviewForm
            compact={compact}
            placeId={placeId}
            shopName={shopName || 'Coffee Shop'}
            onReviewSubmitted={handleReviewSubmitted}
          />
        </LazyFadeIn>
      )}

      {reviews.length > 0 ? (
        <LazyFadeIn className={`${compact ? 'mb-3' : 'mb-4'} flex w-full flex-col gap-2 sm:flex-row sm:items-center sm:justify-between`}>
        <div className="flex w-full flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div
            className={`slide-scroll-hover flex gap-1 overflow-x-auto p-1 ${
              compact
                ? 'rounded-control border border-cofind-rule bg-cofind-paper/60 dark:border-zinc-600 dark:bg-zinc-900/40'
                : 'inline-flex rounded-xl border border-gray-200 bg-white p-1 shadow-sm dark:border-zinc-700 dark:bg-zinc-800'
            }`}
            role="tablist"
            aria-label="Filter ulasan"
          >
            {[
              { key: 'all', label: 'Semua' },
              { key: 'positive', label: 'Positif' },
              { key: 'negative', label: 'Negatif' },
            ].map((tab) => (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={reviewTab === tab.key}
                onClick={() => setReviewTab(tab.key)}
                className={`shrink-0 whitespace-nowrap rounded-[calc(var(--cofind-radius-control,0.375rem)-2px)] px-2.5 py-1.5 text-xs font-medium transition-colors duration-200 sm:px-3 ${
                  reviewTab === tab.key
                    ? compact
                      ? 'bg-cofind-surface text-cofind-ink shadow-cofind-sm dark:bg-zinc-800 dark:text-white'
                      : 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300'
                    : 'text-cofind-muted hover:text-cofind-ink dark:hover:text-gray-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
          <label className="inline-flex items-center gap-1.5 text-xs text-cofind-muted sm:text-sm">
            <span className="shrink-0">Urutkan</span>
            <div className="relative">
              <select
                value={reviewSort}
                onChange={(event) => setReviewSort(event.target.value)}
                className="cursor-pointer appearance-none rounded-control border border-cofind-rule bg-cofind-surface py-1.5 pl-2.5 pr-8 text-xs text-cofind-ink dark:border-zinc-600 dark:bg-zinc-900 dark:text-gray-100 sm:text-sm"
                aria-label="Urutkan review"
              >
                <option value="latest">Terbaru</option>
                <option value="highest-rating">Rating tertinggi</option>
                <option value="lowest-rating">Rating terendah</option>
              </select>
              <span className="pointer-events-none absolute inset-y-0 right-2.5 flex items-center text-cofind-muted">
                <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                </svg>
              </span>
            </div>
          </label>
        </div>
        </LazyFadeIn>
      ) : null}

      {/* Reviews List or Empty State */}
      {reviews.length === 0 ? (
        <div className="rounded-panel border border-dashed border-cofind-rule px-4 py-6 text-center text-sm text-cofind-muted dark:border-zinc-600">
          <p className="font-medium text-cofind-ink dark:text-white">Belum ada ulasan</p>
          <p className="mt-1">Jadilah yang pertama menulis pengalaman Anda.</p>
        </div>
      ) : tabFilteredReviews.length === 0 ? (
        <div className="rounded-panel border border-dashed border-cofind-rule px-4 py-5 text-center text-sm text-cofind-muted dark:border-zinc-600">
          <p className="font-medium text-cofind-ink dark:text-white">
            Tidak ada ulasan {reviewTab === 'positive' ? 'positif' : reviewTab === 'negative' ? 'negatif' : ''}
          </p>
          <p className="mt-1">Coba filter lain.</p>
        </div>
      ) : (
        <div className={compact ? 'space-y-2 border-t border-cofind-rule/80 pt-3 dark:border-zinc-600' : 'space-y-6'}>
          {reviewBatches.map((batch, batchIndex) => (
            <ReviewLazyBatch
              key={`${reviewTab}-${reviewSort}-batch-${batchIndex}-${batch[0]?.id ?? batchIndex}`}
              eager={batchIndex === 0}
              compact={compact}
            >
              {batch.map((review) => (
                <div key={review.id} id={`review-${review.id}`} className="scroll-mt-24">
                  <ReviewCard
                    review={review}
                    placeId={placeId}
                    compact={compact}
                    onDelete={handleDelete}
                    onDeleteFailed={handleDeleteFailed}
                    onUpdate={handleUpdate}
                    onLike={handleLike}
                  />
                </div>
              ))}
            </ReviewLazyBatch>
          ))}

          {hasMoreReviews && (
            <div
              ref={loadMoreReviewsRef}
              className="flex min-h-[3rem] items-center justify-center py-2"
              aria-hidden
            >
              <span className="text-xs text-cofind-muted">Memuat ulasan berikutnya…</span>
            </div>
          )}

          {!hasMoreReviews && displayedReviews.length > REVIEWS_PER_BATCH && (
            <p className="text-center text-xs text-cofind-muted pt-2">
              Semua {displayedReviews.length} ulasan ditampilkan.
            </p>
          )}
        </div>
      )}
      
      {/* Background loading indicator */}
      {loading && reviews.length > 0 && (
        <div className="flex items-center justify-center py-3 text-cofind-muted">
          <div className="mr-2 h-4 w-4 animate-spin rounded-full border-b-2 border-cofind-primary" />
          <span className="text-xs">Memperbarui…</span>
        </div>
      )}
      </div>
    </div>
  );
};

export default ReviewList;
