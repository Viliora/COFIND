import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useParams, Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/authContext';
// Supabase removed - use local backend only
import OptimizedImage from '../components/OptimizedImage';
import FacilitiesTab from '../components/FacilitiesTab';
import ReviewList from '../components/ReviewList';
import CoffeeShopCard from '../components/CoffeeShopCard';
import ShopVotesSummary from '../components/ShopVotesSummary';
import ShopVoteModal from '../components/ShopVoteModal';
import ShopProsCons from '../components/ShopProsCons';
import { addToRecentlyViewed } from '../utils/recentlyViewed';
import { getCoffeeShopImage } from '../utils/coffeeShopImages';
import ShopPlacesMetaChips from '../components/ShopPlacesMetaChips';
import ShopOpeningHoursBlock from '../components/ShopOpeningHoursBlock';
import ShopLocationMap from '../components/ShopLocationMap';
import {
  mergePlacesMetaWithReviewSummary,
  parseJsonField,
  resolveShopPlacesMeta,
} from '../utils/googlePlacesDisplay';
import LazyFadeIn from '../components/ui/LazyFadeIn';
import PageLoadingShell from '../components/ui/PageLoadingShell';
import ShopDetailQuickActions from '../components/ShopDetailQuickActions';

// API Configuration (samakan sumber data dengan homepage)
import { API_BASE } from '../config/apiBase.js';
import { authService } from '../services/authService';
// Using Supabase only - photos stored in Supabase Storage
const MIN_REVIEWS = 15; // Maksimal jumlah reviews yang ditampilkan

/** Map bintang 1–5 (reviews.rating) ke bucket tampilan love/like/… */
function normalizeReviewRatingSummary(raw) {
  if (!raw) return null;
  return {
    star_counts: raw.star_counts || {},
    review_star_total: raw.review_star_total ?? 0,
    average_rating: raw.average_rating ?? null,
  };
}

function starCountsToRatingCounts(starCounts) {
  const stars = starCounts || {};
  return {
    love: Number(stars['5']) || 0,
    like: Number(stars['4']) || 0,
    ok: Number(stars['3']) || 0,
    dislike: Number(stars['2']) || 0,
    hate: Number(stars['1']) || 0,
  };
}

function ShopDetail() {
  const { id: routeParam } = useParams(); // place_id dari URL
  const placeIdFromRoute = useMemo(
    () => (routeParam ? decodeURIComponent(String(routeParam)).trim() : ''),
    [routeParam],
  );
  const location = useLocation();
  const navigate = useNavigate();
  const { isAuthenticated, user } = useAuth();
  const [shop, setShop] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isFavorite, setIsFavorite] = useState(false);
  const [isWantToVisit, setIsWantToVisit] = useState(false);
  const [notification, setNotification] = useState(null);
  const [showLoginModal, setShowLoginModal] = useState(false);
  const [pendingAction, setPendingAction] = useState(null); // 'favorite' or 'wantToVisit'
  const [newReview, setNewReview] = useState(null); // For triggering ReviewList update
  const [voteSummary, setVoteSummary] = useState(null);
  const [reviewRatingSummary, setReviewRatingSummary] = useState(null);
  const [myVote, setMyVote] = useState(null);
  const [isVoteModalOpen, setIsVoteModalOpen] = useState(false);
  const [isSubmittingVote, setIsSubmittingVote] = useState(false);
  const reviewFormRef = useRef(null); // Ref untuk scroll ke review form

  const placeIdForApi = useMemo(() => {
    if (shop?.place_id != null && String(shop.place_id).trim() !== '') {
      return String(shop.place_id).trim();
    }
    return placeIdFromRoute;
  }, [shop?.place_id, placeIdFromRoute]);

  const reviewRatingVoteSummary = useMemo(
    () => ({
      rating_counts: starCountsToRatingCounts(reviewRatingSummary?.star_counts),
    }),
    [reviewRatingSummary],
  );

  const displayPlacesMeta = useMemo(
    () => mergePlacesMetaWithReviewSummary(shop?.placesMeta, reviewRatingSummary),
    [shop?.placesMeta, reviewRatingSummary],
  );

  // Handle scroll to review form setelah login
  useEffect(() => {
    // Check if user just logged in and should scroll to review form
    const shouldScrollToReview = location.state?.scrollToReview || 
                                  new URLSearchParams(location.search).get('scrollToReview') === 'true';
    
    if (shouldScrollToReview && isAuthenticated && shop && !isLoading && reviewFormRef.current) {
      // Wait a bit for page to fully render, then scroll
      const scrollTimeout = setTimeout(() => {
        if (reviewFormRef.current) {
          // Calculate offset untuk navbar (jika ada)
          const navbarHeight = 60; // Approximate navbar height
          const elementPosition = reviewFormRef.current.getBoundingClientRect().top;
          const offsetPosition = elementPosition + window.pageYOffset - navbarHeight;
          
          window.scrollTo({
            top: offsetPosition,
            behavior: 'smooth'
          });
          
          console.log('[ShopDetail] Scrolled to review form after login');
          
          // Clear the state to prevent re-scrolling on refresh
          if (location.state?.scrollToReview) {
            window.history.replaceState({}, '', location.pathname);
          }
        }
      }, 800); // Increased timeout untuk memastikan semua content ter-render
      
      return () => clearTimeout(scrollTimeout);
    }
  }, [isAuthenticated, shop, isLoading, location]);

  // Title halaman: (nama coffee shop) - Cofind
  useEffect(() => {
    if (shop?.name) {
      document.title = `${shop.name} - Cofind`;
      return () => { document.title = 'Cofind'; };
    }
  }, [shop?.name]);

  useEffect(() => {
    const loadShop = async () => {
      try {
        setIsLoading(true);
        setError(null);
        if (!placeIdFromRoute) {
          throw new Error('place_id tidak valid.');
        }

        // ✅ PRIMARY: Fetch from local backend (same source as homepage)
        try {
          const detailUrl = `${API_BASE}/api/coffeeshops/place/${encodeURIComponent(placeIdFromRoute)}`;
          console.log('[ShopDetail] Fetching from backend:', detailUrl);

          const response = await fetch(detailUrl);

          if (!response.ok) {
            throw new Error(`API returned status ${response.status}`);
          }

          const payload = await response.json();

          if (payload?.status === 'success' && payload?.data) {
            const detail = payload.data;
            const googleSnapshot = parseJsonField(detail.google_places_snapshot);
            const facilities = parseJsonField(detail.facilities);
            const placesMeta = resolveShopPlacesMeta(
              { ...detail, opening_hours: googleSnapshot?.opening_hours },
              googleSnapshot,
            );
            const normalized = {
              place_id: detail.place_id,
              name: detail.name,
              address: detail.address,
              rating: placesMeta.rating,
              user_ratings_total: placesMeta.userRatingsTotal,
              total_reviews: placesMeta.userRatingsTotal,
              price_level_label: placesMeta.priceLevelLabel,
              location: detail.location || null,
              latitude: detail.latitude ?? null,
              longitude: detail.longitude ?? null,
              photos: [],
              business_status_label: placesMeta.businessStatusLabel,
              phone: detail.phone || googleSnapshot?.phone || null,
              website: detail.website || googleSnapshot?.website || null,
              google_maps_url: detail.google_maps_url || googleSnapshot?.google_maps_url || null,
              map_embed_url: detail.map_embed_url || null,
              opening_hours_display: detail.opening_hours_display ?? '',
              opening_hours:
                googleSnapshot?.opening_hours
                ?? (placesMeta.openNow !== undefined ? { open_now: placesMeta.openNow } : null),
              placesMeta,
              facilities,
              google_places_snapshot: googleSnapshot,
            };

            setShop(normalized);
            if (detail.review_rating_summary) {
              setReviewRatingSummary(normalizeReviewRatingSummary(detail.review_rating_summary));
            }
            addToRecentlyViewed(normalized);
            setIsLoading(false);
            return;
          }
        } catch (apiErr) {
          console.error('[ShopDetail] Failed to load from backend:', apiErr?.message);
        }

        // If all methods fail
        throw new Error('Tidak dapat memuat detail coffee shop. Pastikan koneksi internet dan konfigurasi database sudah benar.');
      } catch (err) {
        console.error("Load Error:", err);
        setError(err.message || 'Gagal memuat detail toko');
        setShop(null);
        setIsLoading(false);
      }
    };

    loadShop();
  }, [placeIdFromRoute]);

  // Check if shop is favorited or in want-to-visit (local backend or localStorage)
  useEffect(() => {
    const checkFavoriteStatus = async () => {
      const pid = placeIdForApi;
      if (!pid) return;

      if (isAuthenticated && user?.id) {
        const uid = Number(user.id);
        try {
          const response = await fetch(
            `${API_BASE}/api/coffeeshops/${encodeURIComponent(pid)}/favorite-status?user_id=${uid}`,
            { headers: authService.getAuthHeaders() },
          );
          if (response.ok) {
            const payload = await response.json();
            setIsFavorite(!!payload?.is_favorite);
          } else {
            setIsFavorite(false);
          }
        } catch (err) {
          console.error('[ShopDetail] Error checking favorite status:', err);
          setIsFavorite(false);
        }

        try {
          const response = await fetch(
            `${API_BASE}/api/coffeeshops/${encodeURIComponent(pid)}/want-to-visit-status?user_id=${uid}`,
            { headers: authService.getAuthHeaders() },
          );
          if (response.ok) {
            const payload = await response.json();
            setIsWantToVisit(!!payload?.is_want_to_visit);
          } else {
            setIsWantToVisit(false);
          }
        } catch (err) {
          console.error('[ShopDetail] Error checking want-to-visit status:', err);
          setIsWantToVisit(false);
        }
        return;
      }

      // Guest mode: use localStorage
      const favorites = JSON.parse(localStorage.getItem('favoriteShops') || '[]');
      setIsFavorite(favorites.includes(pid));

      const wantToVisit = JSON.parse(localStorage.getItem('wantToVisitShops') || '[]');
      setIsWantToVisit(wantToVisit.includes(pid));
    };
    
    checkFavoriteStatus();
  }, [placeIdForApi, isAuthenticated, user?.id]);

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

  // Fetch vote summary (agregat semua user) untuk coffee shop ini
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

  // Fetch vote milik user yang sedang login untuk coffee shop ini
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
    if (!placeIdForApi) return;
    fetchVoteSummary(placeIdForApi);
    fetchMyVote(placeIdForApi);
    fetchReviewRatingSummary(placeIdForApi);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [placeIdForApi, isAuthenticated, user?.id]);

  useEffect(() => {
    if (!placeIdForApi || !newReview) return;
    // Rating + ulasan satu kesatuan: ulasan baru juga mengubah rating pengguna dan ringkasan vote.
    fetchReviewRatingSummary(placeIdForApi);
    fetchVoteSummary(placeIdForApi);
    fetchMyVote(placeIdForApi);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [newReview, placeIdForApi]);

  const openVoteModal = () => {
    if (!isAuthenticated || !user?.id) {
      setPendingAction('vote');
      setShowLoginModal(true);
      return;
    }
    setIsVoteModalOpen(true);
  };

  const handleSubmitVote = async (voteData) => {
    const pid = placeIdForApi;
    if (!pid || !user?.id) return;

    // Rating wajib; ulasan teks opsional.
    if (!voteData?.rating) {
      setNotification({ type: 'error', message: 'Pilih rating terlebih dahulu.' });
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
        setNotification({ type: 'error', message: payload?.message || 'Gagal menyimpan rating' });
        return;
      }
      setNotification({ type: 'added', message: 'Rating dan ulasan berhasil disimpan!' });
      setIsVoteModalOpen(false);
      await Promise.all([fetchVoteSummary(pid), fetchMyVote(pid)]);
    } catch (err) {
      console.error('[ShopDetail] Error submitting vote:', err);
      setNotification({ type: 'error', message: 'Terjadi kesalahan saat menyimpan vote' });
    } finally {
      setIsSubmittingVote(false);
    }
  };

  const toggleFavorite = async () => {
    // If guest, show login modal
    if (!isAuthenticated || !user?.id) {
      setPendingAction('favorite');
      setShowLoginModal(true);
      return;
    }

    const pid = placeIdForApi;
    if (!pid) {
      setNotification({ type: 'error', message: 'Data toko belum siap. Tunggu sebentar lalu coba lagi.' });
      return;
    }
    const uid = Number(user.id);
    const wasFavorite = isFavorite;
    const nextFavorite = !wasFavorite;

    setIsFavorite(nextFavorite);
    if (nextFavorite) {
      setNotification({ type: 'added', message: 'Ditambahkan ke favorit!' });
    } else {
      setNotification({ type: 'removed', message: 'Dihapus dari favorit' });
    }

    try {
      if (wasFavorite) {
        const response = await fetch(`${API_BASE}/api/favorites/${encodeURIComponent(pid)}`, {
          method: 'DELETE',
          headers: authService.getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ user_id: uid }),
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          setIsFavorite(wasFavorite);
          setNotification({
            type: 'error',
            message: payload.message || 'Gagal menghapus dari favorit',
          });
        }
      } else {
        const response = await fetch(`${API_BASE}/api/favorites`, {
          method: 'POST',
          headers: authService.getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ user_id: uid, place_id: pid }),
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          setIsFavorite(wasFavorite);
          setNotification({
            type: 'error',
            message: payload.message || 'Gagal menambahkan ke favorit',
          });
        }
      }
    } catch (err) {
      console.error('[ShopDetail] Error toggling favorite:', err);
      setIsFavorite(wasFavorite);
      setNotification({ type: 'error', message: 'Terjadi kesalahan saat mengubah favorit' });
    }
  };

  const toggleWantToVisit = async () => {
    // If guest, show login modal
    if (!isAuthenticated || !user?.id) {
      setPendingAction('wantToVisit');
      setShowLoginModal(true);
      return;
    }

    const pid = placeIdForApi;
    if (!pid) {
      setNotification({ type: 'error', message: 'Data toko belum siap. Tunggu sebentar lalu coba lagi.' });
      return;
    }
    const uid = Number(user.id);

    const wasWantToVisit = isWantToVisit;
    const nextWantToVisit = !wasWantToVisit;

    setIsWantToVisit(nextWantToVisit);
    if (nextWantToVisit) {
      setNotification({ type: 'added', message: 'Ditambahkan ke rencana kunjungan!' });
    } else {
      setNotification({ type: 'removed', message: 'Dihapus dari rencana kunjungan' });
    }

    try {
      if (wasWantToVisit) {
        const response = await fetch(`${API_BASE}/api/want-to-visit/${encodeURIComponent(pid)}`, {
          method: 'DELETE',
          headers: authService.getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ user_id: uid }),
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          setIsWantToVisit(wasWantToVisit);
          setNotification({
            type: 'error',
            message: payload.message || 'Gagal menghapus dari rencana kunjungan',
          });
        }
      } else {
        const response = await fetch(`${API_BASE}/api/want-to-visit`, {
          method: 'POST',
          headers: authService.getAuthHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ user_id: uid, place_id: pid }),
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          setIsWantToVisit(wasWantToVisit);
          setNotification({
            type: 'error',
            message: payload.message || 'Gagal menambahkan ke rencana kunjungan',
          });
        }
      }
    } catch (err) {
      console.error('[ShopDetail] Error toggling want to visit:', err);
      setIsWantToVisit(wasWantToVisit);
      setNotification({ type: 'error', message: 'Terjadi kesalahan saat mengubah rencana kunjungan' });
    }
  };

  // Auto-hide notification setelah 3 detik
  useEffect(() => {
    if (notification) {
      const timer = setTimeout(() => setNotification(null), 3000);
      return () => clearTimeout(timer);
    }
  }, [notification]);

  if (isLoading) return <PageLoadingShell variant="detail" />;
  if (error) return (
    <div className="text-center mt-8 sm:mt-10 px-4">
      <p className="text-lg sm:text-xl text-red-600 dark:text-red-400">{error}</p>
    </div>
  );
  if (!shop) return (
    <div className="text-center mt-8 sm:mt-10 px-4">
      <p className="text-lg sm:text-xl text-red-600 dark:text-red-400">Data Toko tidak tersedia.</p>
    </div>
  );

  const notificationToneClass =
    notification?.type === 'added'
      ? 'bg-green-600 text-white dark:bg-green-600'
      : notification?.type === 'error'
        ? 'bg-red-600 text-white dark:bg-red-600'
        : 'bg-orange-500 text-white dark:bg-orange-600';

  return (
    <>
      {notification ? (
        <div
          data-testid="shop-notification"
          role="status"
          aria-live="polite"
          className={`pointer-events-none fixed left-1/2 top-[max(4.25rem,calc(env(safe-area-inset-top)+3.5rem))] z-[110] w-[min(calc(100vw-2rem),22rem)] -translate-x-1/2 animate-fade-in rounded-panel border border-white/15 px-4 py-2.5 text-center text-sm font-medium shadow-cofind-lg transition-opacity duration-300 ${notificationToneClass}`}
        >
          {notification.message}
        </div>
      ) : null}

    <div className="w-full max-w-[72rem] mx-auto py-3 sm:py-5 px-4 sm:px-6 relative">
      <LazyFadeIn className="mb-3">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 rounded-control border border-cofind-rule bg-cofind-surface px-3 py-1.5 text-sm font-medium text-cofind-ink shadow-cofind-sm hover:bg-cofind-paper transition-colors duration-200 dark:border-zinc-600 dark:bg-zinc-800 dark:text-gray-200 dark:hover:bg-zinc-700"
        >
          <svg className="h-4 w-4" fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
            <path d="M10 19l-7-7m0 0l7-7m-7 7h18" />
          </svg>
          <span>Kembali ke Daftar</span>
        </Link>
      </LazyFadeIn>
      <LazyFadeIn className="relative z-20 mb-5 sm:mb-6">
        <article className="rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-sm dark:border-zinc-700 dark:bg-zinc-800">
          <div className="md:grid md:grid-cols-5 md:items-stretch">
            <div className="relative h-40 overflow-hidden rounded-t-panel sm:h-48 md:col-span-2 md:h-auto md:min-h-[12.5rem] md:rounded-l-panel md:rounded-tr-none">
              <OptimizedImage
                src={getCoffeeShopImage(shop.place_id || shop.name)}
                alt={shop.name}
                className="absolute inset-0 h-full w-full object-cover object-center"
                fallbackColor={(() => {
                  const seed = (shop.name || 'Coffee Shop').length % 10;
                  const colors = ['#5c3d2e', '#1f6b5c', '#78716c', '#b45309', '#0f766e', '#44403c', '#57534e', '#92400e', '#115e59', '#713f12'];
                  return colors[seed % colors.length];
                })()}
                shopName={shop.name}
              />
            </div>

            <div className="space-y-3 p-3 sm:p-4 md:col-span-3 md:p-5">
              <header>
                <h1 className="font-display text-xl font-bold leading-snug text-cofind-ink break-words sm:text-2xl dark:text-white">
                  {shop.name}
                </h1>
                <div className="mt-2">
                  <ShopPlacesMetaChips meta={displayPlacesMeta} />
                </div>
              </header>

              <div className="space-y-2.5 border-t border-cofind-rule/80 pt-2.5 text-sm dark:border-zinc-600">
                <div className="flex items-start gap-2 text-cofind-ink dark:text-gray-300">
                  <svg className="mt-0.5 h-4 w-4 shrink-0 text-cofind-muted" fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
                    <path d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
                    <path d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
                  </svg>
                  <p className="min-w-0 flex-1 break-words leading-relaxed">{shop.address}</p>
                </div>

                <ShopOpeningHoursBlock shop={shop} />

                <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
                  {shop.phone && (
                    <a
                      href={`tel:${shop.phone}`}
                      className="inline-flex min-h-[2.5rem] flex-1 items-center gap-2 rounded-control border border-cofind-rule bg-cofind-paper/60 px-3 py-2 text-cofind-ink hover:border-cofind-secondary/40 dark:border-zinc-600 dark:bg-zinc-900/40 dark:text-gray-200"
                    >
                      <svg className="h-4 w-4 shrink-0 text-cofind-secondary" fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
                        <path d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z" />
                      </svg>
                      <span className="break-all">{shop.phone}</span>
                    </a>
                  )}

                  {shop.google_maps_url && (
                    <a
                      href={shop.google_maps_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[2.5rem] flex-1 items-center justify-center gap-1.5 rounded-control border border-cofind-rule bg-cofind-surface px-3 py-2 font-medium text-cofind-ink hover:bg-cofind-paper dark:border-zinc-600 dark:bg-zinc-900 dark:text-gray-100 dark:hover:bg-zinc-700"
                    >
                      Google Maps
                    </a>
                  )}

                  {shop.website && (
                    <a
                      href={shop.website}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[2.5rem] flex-1 items-center justify-center gap-1.5 rounded-control bg-cofind-primary px-3 py-2 font-medium text-cofind-on-primary shadow-cofind-sm hover:bg-cofind-primary-hover transition-colors duration-200"
                    >
                      <span>Website</span>
                      <svg className="h-3.5 w-3.5" fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
                        <path d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
                      </svg>
                    </a>
                  )}
                </div>
              </div>
            </div>
          </div>
        </article>
      </LazyFadeIn>

      {shop?.latitude != null && shop?.longitude != null && (
        <LazyFadeIn className="mt-6 sm:mt-8" defer placeholderClassName="min-h-[16rem]">
          <ShopLocationMap shop={shop} />
        </LazyFadeIn>
      )}

      {/* Votes Section — ringkasan bintang ulasan (terbuka untuk guest) */}
      {shop?.place_id && (
        <LazyFadeIn className="mt-6 sm:mt-8">
        <div className="mt-6 sm:mt-8">
          <div className="mb-4">
            <h2 className="text-xl sm:text-2xl font-bold text-gray-900 dark:text-white">
              Ratings
            </h2>
            {reviewRatingSummary?.review_star_total > 0
              && reviewRatingSummary?.average_rating != null && (
              <p className="mt-1 text-sm text-cofind-muted">
                Rata-rata{' '}
                <span className="font-semibold text-cofind-ink tabular-nums">
                  {Number(reviewRatingSummary.average_rating).toFixed(1)}
                </span>
                {' '}dari{' '}
                {Number(reviewRatingSummary.review_star_total).toLocaleString('id-ID')}{' '}
                ulasan di database
              </p>
            )}
          </div>
          <ShopVotesSummary
            summary={reviewRatingVoteSummary}
            readOnly
          />
        </div>
        </LazyFadeIn>
      )}

      {/* Ringkasan facilities (popular_for, highlights, atmosphere, amenities) */}
      {shop?.place_id && (shop.facilities || shop.google_places_snapshot) && (
        <LazyFadeIn className="mt-6 sm:mt-8">
        <div className="mt-6 sm:mt-8">
          <h2 className="text-xl sm:text-2xl font-bold text-gray-900 dark:text-white mb-4">
            Fasilitas
          </h2>
          <FacilitiesTab
            facilities={shop.facilities}
            googleSnapshot={shop.google_places_snapshot}
          />
        </div>
        </LazyFadeIn>
      )}

      {/* Guest: Pros & Cons + Ulasan diburamkan (konten asli tidak dirender) */}
      {shop?.place_id && !isAuthenticated && (
        <div className="relative mt-6 sm:mt-8 overflow-hidden rounded-2xl">
          <div className="pointer-events-none select-none blur-md opacity-70" aria-hidden="true">
            <div className="grid gap-4 sm:grid-cols-2">
              {['Kelebihan', 'Kekurangan'].map((t) => (
                <div key={t} className="rounded-xl border border-gray-200 dark:border-zinc-700 p-4 space-y-3">
                  <h3 className="font-bold text-gray-900 dark:text-white">{t}</h3>
                  {[80, 65, 90, 55].map((w) => (
                    <div key={w} className="h-4 rounded bg-gray-300 dark:bg-zinc-600" style={{ width: `${w}%` }} />
                  ))}
                </div>
              ))}
            </div>
            <h2 className="mt-6 mb-3 text-xl font-bold text-gray-900 dark:text-white">Ulasan</h2>
            {[0, 1, 2].map((i) => (
              <div key={i} className="mb-3 rounded-xl border border-gray-200 dark:border-zinc-700 p-4 space-y-2">
                <div className="h-4 w-1/3 rounded bg-gray-300 dark:bg-zinc-600" />
                <div className="h-3 w-full rounded bg-gray-200 dark:bg-zinc-700" />
                <div className="h-3 w-5/6 rounded bg-gray-200 dark:bg-zinc-700" />
              </div>
            ))}
          </div>
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-white/40 dark:bg-zinc-900/40 p-4 text-center">
            <p className="text-base sm:text-lg font-semibold text-gray-900 dark:text-white">
              Login untuk melihat Kelebihan &amp; Kekurangan serta Ulasan
            </p>
            <button
              type="button"
              onClick={() => navigate('/login', {
                state: {
                  redirectTo: placeIdFromRoute ? `/shop/${placeIdFromRoute}` : '/',
                  scrollToReview: false,
                },
              })}
              className="px-5 py-2 text-sm font-medium text-white bg-amber-600 rounded-lg hover:bg-amber-700 transition-colors"
            >
              Login
            </button>
          </div>
        </div>
      )}

      {/* Pros & Cons (What People Say) */}
      {shop?.place_id && isAuthenticated && (
        <LazyFadeIn>
        <ShopProsCons
          placeId={placeIdForApi}
          user={user}
          isAuthenticated={isAuthenticated}
          onRequireLogin={() => {
            setPendingAction('vote');
            setShowLoginModal(true);
          }}
        />
        </LazyFadeIn>
      )}

      {/* Reviews Section */}
      {shop?.place_id && isAuthenticated ? (
        <LazyFadeIn className="mt-5 sm:mt-6">
          <section ref={reviewFormRef} className="scroll-mt-24">
            <header className="mb-3">
              <h2 className="font-display text-lg font-bold text-cofind-ink sm:text-xl dark:text-white">
                Ulasan
              </h2>
              <p className="mt-0.5 text-xs text-cofind-muted">
                {isAuthenticated
                  ? 'Pengalaman dari komunitas Cofind dan ulasan Google.'
                  : 'Masuk untuk membaca ulasan komunitas.'}
              </p>
            </header>
            <ReviewList
              layout="compact"
              placeId={shop.place_id}
              shopName={shop.name}
              newReview={newReview}
              onReviewSubmitted={(review) => {
                setNewReview(review);
              }}
            />
          </section>
        </LazyFadeIn>
      ) : null}

      {/* Vote Modal */}
      <ShopVoteModal
        isOpen={isVoteModalOpen}
        onClose={() => setIsVoteModalOpen(false)}
        shopName={shop?.name}
        summary={voteSummary}
        myVote={myVote}
        onSubmit={handleSubmitVote}
        isSubmitting={isSubmittingVote}
      />

      {/* Login Modal untuk Guest */}
      {showLoginModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-zinc-800 rounded-xl p-6 max-w-md w-full shadow-2xl">
            <h3 className="text-xl font-semibold text-gray-900 dark:text-white mb-4">
              Login Diperlukan
            </h3>
            <p className="text-gray-700 dark:text-gray-300 mb-6">
              Untuk {pendingAction === 'favorite'
                ? 'menambahkan ke favorit'
                : pendingAction === 'vote'
                  ? 'memberikan vote'
                  : 'menyimpan rencana kunjungan'}, 
              Anda perlu login terlebih dahulu. Apakah Anda ingin login sekarang?
            </p>
            <div className="flex justify-end gap-3">
              <button
                onClick={() => {
                  setShowLoginModal(false);
                  setPendingAction(null);
                }}
                className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 bg-gray-100 dark:bg-zinc-700 rounded-lg hover:bg-gray-200 dark:hover:bg-zinc-600 transition-colors"
              >
                Tidak
              </button>
              <button
                onClick={() => {
                  setShowLoginModal(false);
                  setPendingAction(null);
                  // Navigate to login dengan state untuk redirect kembali
                  navigate('/login', { 
                    state: { 
                      redirectTo: placeIdFromRoute ? `/shop/${placeIdFromRoute}` : '/',
                      scrollToReview: false
                    } 
                  });
                }}
                className="px-4 py-2 text-sm font-medium text-white bg-amber-600 rounded-lg hover:bg-amber-700 transition-colors"
              >
                Ya, Login
              </button>
            </div>
          </div>
        </div>
      )}
    </div>

    <ShopDetailQuickActions
      isFavorite={isFavorite}
      isWantToVisit={isWantToVisit}
      onToggleFavorite={toggleFavorite}
      onToggleWantToVisit={toggleWantToVisit}
    />
    </>
  );
}

export default ShopDetail;
