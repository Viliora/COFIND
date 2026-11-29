import React, { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../context/authContext';
import CoffeeShopCard, { SHOP_CATALOG_GRID_CLASS } from '../components/CoffeeShopCard';
import { ensureCoffeeShopImageMap } from '../utils/coffeeShopImages';
import {
  CollectionEmptyState,
  CollectionLoading,
  CollectionLoginGate,
  CollectionPageHeader,
  CollectionPageLayout,
} from '../components/CollectionPageLayout';
import {
  RENCANA_KUNJUNGAN_PATH,
  RENCANA_KUNJUNGAN_TITLE,
} from '../constants/rencanaKunjungan';

import { API_BASE } from '../config/apiBase.js';
import { authService } from '../services/authService';

function mapWantEntryToShop(item) {
  if (!item?.place_id || !item?.shop?.name) return null;
  return {
    place_id: item.place_id,
    name: item.shop.name,
    address: item.shop.address,
    vicinity: item.shop.address,
    rating: item.shop.rating,
    user_ratings_total: item.shop.user_ratings_total,
    photos: item.shop.photos || null,
  };
}

const WantToVisit = () => {
  const { isAuthenticated, user, initialized, loading: authLoading } = useAuth();
  const [wantToVisitShops, setWantToVisitShops] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  const loadWantToVisit = useCallback(async () => {
    if (!isAuthenticated || !user?.id) return;

    try {
      setIsLoading(true);
      setLoadError('');
      const response = await fetch(`${API_BASE}/api/users/${user.id}/want-to-visit`, {
        method: 'GET',
        headers: authService.getAuthHeaders(),
      });
      if (!response.ok) {
        throw new Error(`API error: ${response.status}`);
      }
      const payload = await response.json();
      if (payload?.status !== 'success') {
        throw new Error(payload?.message || 'Gagal memuat rencana kunjungan');
      }
      const wantList = Array.isArray(payload.want_to_visit) ? payload.want_to_visit : [];
      const shops = wantList.map(mapWantEntryToShop).filter(Boolean);
      ensureCoffeeShopImageMap(shops);
      setWantToVisitShops(shops);
    } catch (err) {
      console.error('[RencanaKunjungan] Error loading:', err);
      setLoadError(err.message || 'Gagal memuat rencana kunjungan');
      setWantToVisitShops([]);
    } finally {
      setIsLoading(false);
    }
  }, [isAuthenticated, user?.id]);

  useEffect(() => {
    if (!initialized || authLoading) return;
    if (!isAuthenticated) {
      setIsLoading(false);
      return;
    }
    loadWantToVisit();
  }, [initialized, authLoading, isAuthenticated, loadWantToVisit]);

  useEffect(() => {
    const onFocus = () => {
      if (isAuthenticated && user?.id) loadWantToVisit();
    };
    window.addEventListener('focus', onFocus);
    return () => window.removeEventListener('focus', onFocus);
  }, [loadWantToVisit, isAuthenticated, user?.id]);

  useEffect(() => {
    document.title = `${RENCANA_KUNJUNGAN_TITLE} - Cofind`;
    return () => {
      document.title = 'Cofind';
    };
  }, []);

  if (!initialized || authLoading) {
    return <CollectionLoading message="Memuat..." />;
  }

  if (!isAuthenticated) {
    return (
      <CollectionLoginGate
        variant="want-to-visit"
        pageLabel={RENCANA_KUNJUNGAN_TITLE}
        title="Login diperlukan"
        description="Masuk ke akun Cofind untuk melihat dan mengelola daftar rencana kunjungan Anda."
        returnPath={RENCANA_KUNJUNGAN_PATH}
      />
    );
  }

  if (isLoading) {
    return <CollectionLoading message={`Memuat ${RENCANA_KUNJUNGAN_TITLE.toLowerCase()}…`} />;
  }

  if (loadError) {
    return (
      <CollectionPageLayout>
        <div className="py-12 text-center">
          <p className="text-sm text-red-600">{loadError}</p>
          <button
            type="button"
            onClick={loadWantToVisit}
            className="mt-4 rounded-control bg-cofind-primary px-4 py-2 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover"
          >
            Coba lagi
          </button>
        </div>
      </CollectionPageLayout>
    );
  }

  if (wantToVisitShops.length === 0) {
    return (
      <CollectionEmptyState
        icon={
          <svg
            className="mx-auto h-16 w-16 text-cofind-secondary sm:h-20 sm:w-20 md:h-24 md:w-24"
            fill="none"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="1.5"
            stroke="currentColor"
            viewBox="0 0 24 24"
            aria-hidden
          >
            <path d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" />
          </svg>
        }
        title={`Belum ada ${RENCANA_KUNJUNGAN_TITLE.toLowerCase()}`}
        description="Tandai coffee shop dari halaman detail untuk dikunjungi nanti."
        primaryTo="/"
        primaryLabel="Jelajahi coffee shop"
      />
    );
  }

  return (
    <CollectionPageLayout>
      <CollectionPageHeader
        title={RENCANA_KUNJUNGAN_TITLE}
        subtitle={`${wantToVisitShops.length} coffee shop dalam daftar Anda`}
        icon={
          <svg
            className="h-8 w-8 text-cofind-secondary sm:h-10 sm:w-10"
            fill="none"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="2"
            stroke="currentColor"
            viewBox="0 0 24 24"
            aria-hidden
          >
            <path d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" />
          </svg>
        }
      />
      <div className={SHOP_CATALOG_GRID_CLASS}>
        {wantToVisitShops.map((shop) => (
          <div key={shop.place_id}>
            <CoffeeShopCard shop={shop} />
          </div>
        ))}
      </div>
    </CollectionPageLayout>
  );
};

export default WantToVisit;