/**
 * Beranda: katalog coffee shop dan alur rekomendasi berbasis ulasan.
 *
 * Halaman ini hanya merakit potongan di `pages/home/`:
 * - hook memegang state dan efek: `useCatalog` (muat katalog + turunannya),
 *   `useUserLocation` (geolokasi + persetujuan), `useRecommendationFlow`
 *   (pill/kata kunci → OK → stream rekomendasi), `useOnlineStatus`;
 * - `catalog.js` berisi fungsi murni (urutan, Featured, Top Rated, statistik, radius);
 * - `sections/` merender tiap blok halaman, `modals/` merender dialog dan toast.
 */
import React, { useEffect, useMemo } from 'react';
import HeroSwiper from '../components/HeroSwiper';
import CoffeeShopMap from '../components/CoffeeShopMap';
import LocationConsentBanner from '../components/LocationConsentBanner';
import RecommendationModal from '../components/RecommendationModal';
import RecommendationProgressOverlay from '../components/RecommendationProgressOverlay';
import LazyFadeIn from '../components/ui/LazyFadeIn';
import PageLoadingShell from '../components/ui/PageLoadingShell';
import { useAuth } from '../context/authContext';
import { buildShopsByKey, shopsWithinRadius } from './home/catalog';
import { useCatalog } from './home/useCatalog';
import { useOnlineStatus } from './home/useOnlineStatus';
import { useRecommendationFlow } from './home/useRecommendationFlow';
import { useUserLocation } from './home/useUserLocation';
import StatsCards from './home/sections/StatsCards';
import PreferencePanel from './home/sections/PreferencePanel';
import ShopCarousel from './home/sections/ShopCarousel';
import HeroBanner from './home/sections/HeroBanner';
import RecentlyViewed from './home/sections/RecentlyViewed';
import CatalogGrid from './home/sections/CatalogGrid';
import RecommendationToast from './home/modals/RecommendationToast';
import LoginRequiredModal from './home/modals/LoginRequiredModal';
import LocationChoiceModal from './home/modals/LocationChoiceModal';

export default function ShopList() {
  const { loading: authLoading, user } = useAuth();

  useEffect(() => {
    document.title = 'Beranda - Cofind';
    return () => { document.title = 'Cofind'; };
  }, []);

  const catalog = useCatalog(authLoading);
  const isOnline = useOnlineStatus();
  const location = useUserLocation();
  const flow = useRecommendationFlow({ user, authLoading, location });

  const { coffeeShops, isLoading, error } = catalog;
  const shopsInRadius = useMemo(
    () => shopsWithinRadius(coffeeShops, location.userLocation, location.radiusMeters),
    [coffeeShops, location.userLocation, location.radiusMeters],
  );
  const shopsByKey = useMemo(() => buildShopsByKey(coffeeShops), [coffeeShops]);

  if (isLoading && coffeeShops.length === 0) {
    return <PageLoadingShell variant="home" />;
  }

  const catalogReady = !error && !isLoading && coffeeShops.length > 0;
  const listReady = !error && !isLoading;

  return (
    <div className="w-full pb-6 sm:pb-8">
      <RecommendationToast notification={flow.recommendationNotification} />

      {catalogReady && (
        <LazyFadeIn eager>
          <HeroSwiper coffeeShops={catalog.sortedShops} />
        </LazyFadeIn>
      )}

      <main className="w-full py-4 sm:py-6 md:py-8 px-4 sm:px-6">
        <div className="min-w-0 w-full max-w-full">
        {catalogReady && <StatsCards stats={catalog.stats} />}

        {catalogReady && (
          <PreferencePanel
            flow={flow}
            user={user}
            authLoading={authLoading}
            userLocation={location.userLocation}
          />
        )}

        {listReady && catalog.featuredShops.length > 0 && (
          <ShopCarousel
            icon="🏆"
            title="Featured Coffee Shops"
            subtitle="Dipilih berdasarkan rating tinggi, popularitas, dan kelengkapan informasi"
            shops={catalog.featuredShops}
            ranked
          />
        )}

        {catalogReady && <HeroBanner shopCount={coffeeShops.length} />}

        {listReady && catalog.topRatedShops.length > 0 && (
          <ShopCarousel
            icon="⭐"
            title="Top Rated Coffee Shops"
            subtitle="Coffee shop dengan rating tertinggi"
            shops={catalog.topRatedShops}
          />
        )}

        {listReady && catalog.recentlyViewedShops.length > 0 && (
          <RecentlyViewed shops={catalog.recentlyViewedShops} />
        )}

        {catalogReady && (
          <LazyFadeIn className="mb-8" defer placeholderClassName="min-h-[24rem]">
          <CoffeeShopMap
            coffeeShops={coffeeShops}
            userLocation={location.userLocation}
            radiusMeters={location.radiusMeters}
            setRadiusMeters={location.setRadiusMeters}
            locationLoading={location.locationLoading}
            locationError={location.locationError}
            getCurrentLocation={location.getCurrentLocation}
            shopsInRadius={shopsInRadius}
          />
          </LazyFadeIn>
        )}

        <CatalogGrid
          shops={catalog.sortedShops}
          error={error}
          isLoading={isLoading}
          isOnline={isOnline}
          hasSelectedPills={flow.selectedPills.length > 0}
        />
        </div>
      </main>

      <LoginRequiredModal
        open={flow.showPillLoginModal}
        context={flow.pillLoginModalContext}
        onClose={flow.closeLoginModal}
      />

      <LocationChoiceModal
        open={flow.showLocationChoiceModal}
        error={location.locationError}
        locationLoading={location.locationLoading}
        submitting={flow.locationChoiceSubmitting}
        recommendLoading={flow.pillRecommendLoading}
        onUseLocation={flow.handleRecommendWithLocation}
        onWithoutLocation={flow.handleRecommendWithoutLocation}
        onCancel={flow.closeLocationChoiceModal}
      />

      <LocationConsentBanner
        visible={location.locationConsent === null && !isLoading}
        loading={location.locationLoading}
        error={location.consentError}
        onAccept={location.acceptConsent}
        onDecline={location.declineConsent}
      />

      <RecommendationProgressOverlay
        open={flow.pillRecommendLoading}
        progress={flow.pillRecommendProgress}
        startedAtMs={flow.recommendationRunStartedAt}
      />

      <RecommendationModal
        isOpen={flow.showRecommendationModal}
        onClose={flow.closeRecommendationModal}
        recommendations={flow.llmRecommendations}
        shopsByKey={shopsByKey}
        confirmedPills={flow.confirmedPills}
        confirmedAttributes={flow.confirmedAttributes}
        confirmedSearchKeyword={flow.confirmedSearchKeyword}
        userLocation={location.userLocation}
        totalDurationSeconds={flow.recommendationTotalSeconds}
        responseNotice={flow.recommendationResponseNotice}
        intentOpening={flow.recommendationIntentOpening}
        feedbackPreferences={flow.recommendationFeedbackPreferences}
        canSubmitFeedback={Boolean(user?.id)}
        runId={flow.recommendationRunId}
      />
    </div>
  );
}
