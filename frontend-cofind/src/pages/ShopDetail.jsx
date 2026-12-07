/**
 * Halaman detail coffee shop.
 *
 * Halaman ini hanya merakit potongan di `pages/detail/`:
 * - hook: `useShopDetail` (muat detail + judul tab + Just Seen), `useSavedToggles`
 *   (favorit + rencana kunjungan), `useShopRatings` (ringkasan bintang, vote, refetch
 *   setelah ulasan baru), `useNotification` (toast);
 * - `normalizeShop.js` berisi fungsi murni pembentuk objek shop dari payload backend;
 * - `sections/` merender tiap blok halaman, `modals/` merender dialog dan toast.
 */
import React, { useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../context/authContext';
import ShopDetailQuickActions from '../components/ShopDetailQuickActions';
import ShopLocationMap from '../components/ShopLocationMap';
import ShopProsCons from '../components/ShopProsCons';
import ShopVoteModal from '../components/ShopVoteModal';
import LazyFadeIn from '../components/ui/LazyFadeIn';
import PageLoadingShell from '../components/ui/PageLoadingShell';
import { mergePlacesMetaWithReviewSummary } from '../utils/googlePlacesDisplay';
import { useNotification } from './detail/useNotification';
import { useSavedToggles } from './detail/useSavedToggles';
import { useShopDetail } from './detail/useShopDetail';
import { useShopRatings } from './detail/useShopRatings';
import ShopHeaderCard from './detail/sections/ShopHeaderCard';
import RatingsSection from './detail/sections/RatingsSection';
import FacilitiesSection from './detail/sections/FacilitiesSection';
import GuestLockedPreview from './detail/sections/GuestLockedPreview';
import ReviewsSection from './detail/sections/ReviewsSection';
import LoginPromptModal from './detail/modals/LoginPromptModal';
import ShopNotification from './detail/modals/ShopNotification';

function PageMessage({ children }) {
  return (
    <div className="text-center mt-8 sm:mt-10 px-4">
      <p className="text-lg sm:text-xl text-red-600 dark:text-red-400">{children}</p>
    </div>
  );
}

function ShopDetail() {
  const { id: routeParam } = useParams(); // place_id dari URL
  const placeIdFromRoute = useMemo(
    () => (routeParam ? decodeURIComponent(String(routeParam)).trim() : ''),
    [routeParam],
  );
  const navigate = useNavigate();
  const { isAuthenticated, user } = useAuth();

  /** Aksi tamu yang memicu modal login: 'favorite' | 'wantToVisit' | 'vote'; null = tertutup. */
  const [loginPromptAction, setLoginPromptAction] = useState(null);

  const detail = useShopDetail(placeIdFromRoute);
  const { shop, placeIdForApi, reviewRatingSummary } = detail;
  const { notification, notify } = useNotification();
  const saved = useSavedToggles({
    placeId: placeIdForApi,
    isAuthenticated,
    user,
    notify,
    requireLogin: setLoginPromptAction,
  });
  const ratings = useShopRatings({
    placeId: placeIdForApi,
    isAuthenticated,
    user,
    setReviewRatingSummary: detail.setReviewRatingSummary,
    notify,
  });

  const displayPlacesMeta = useMemo(
    () => mergePlacesMetaWithReviewSummary(shop?.placesMeta, reviewRatingSummary),
    [shop?.placesMeta, reviewRatingSummary],
  );

  const goToLogin = () => navigate('/login', {
    state: {
      redirectTo: placeIdFromRoute ? `/shop/${placeIdFromRoute}` : '/',
      scrollToReview: false,
    },
  });

  if (detail.isLoading) return <PageLoadingShell variant="detail" />;
  if (detail.error) return <PageMessage>{detail.error}</PageMessage>;
  if (!shop) return <PageMessage>Data Toko tidak tersedia.</PageMessage>;

  const hasPlaceId = Boolean(shop.place_id);

  return (
    <>
      <ShopNotification notification={notification} />

    <div className="w-full max-w-[72rem] mx-auto py-3 sm:py-5 px-4 sm:px-6 relative">
      <ShopHeaderCard shop={shop} placesMeta={displayPlacesMeta} />

      {shop.latitude != null && shop.longitude != null && (
        <LazyFadeIn className="mt-6 sm:mt-8" defer placeholderClassName="min-h-[16rem]">
          <ShopLocationMap shop={shop} />
        </LazyFadeIn>
      )}

      {hasPlaceId && <RatingsSection summary={reviewRatingSummary} />}

      {hasPlaceId && (shop.facilities || shop.google_places_snapshot) && (
        <FacilitiesSection shop={shop} />
      )}

      {hasPlaceId && !isAuthenticated && <GuestLockedPreview onLogin={goToLogin} />}

      {hasPlaceId && isAuthenticated && (
        <LazyFadeIn>
        <ShopProsCons
          placeId={placeIdForApi}
          user={user}
          isAuthenticated={isAuthenticated}
          onRequireLogin={() => setLoginPromptAction('vote')}
        />
        </LazyFadeIn>
      )}

      {hasPlaceId && isAuthenticated ? (
        <ReviewsSection
          shop={shop}
          newReview={ratings.newReview}
          onReviewSubmitted={ratings.handleReviewSubmitted}
        />
      ) : null}

      {/* Modal vote: belum ada tombol pembuka (lihat T20 di docs/refactor/temuan.md). */}
      <ShopVoteModal
        isOpen={ratings.isVoteModalOpen}
        onClose={ratings.closeVoteModal}
        shopName={shop.name}
        summary={ratings.voteSummary}
        myVote={ratings.myVote}
        onSubmit={ratings.handleSubmitVote}
        isSubmitting={ratings.isSubmittingVote}
      />

      <LoginPromptModal
        action={loginPromptAction}
        onCancel={() => setLoginPromptAction(null)}
        onConfirm={() => {
          setLoginPromptAction(null);
          goToLogin();
        }}
      />
    </div>

    <ShopDetailQuickActions
      isFavorite={saved.isFavorite}
      isWantToVisit={saved.isWantToVisit}
      onToggleFavorite={saved.toggleFavorite}
      onToggleWantToVisit={saved.toggleWantToVisit}
    />
    </>
  );
}

export default ShopDetail;
