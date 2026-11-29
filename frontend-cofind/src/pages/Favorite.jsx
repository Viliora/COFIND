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

import { API_BASE } from '../config/apiBase.js';
import { authService } from '../services/authService';

const Favorite = () => {
  const { isAuthenticated, user, initialized, loading: authLoading } = useAuth();
  const [favoriteShops, setFavoriteShops] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  const loadFavorites = useCallback(async () => {
    if (!isAuthenticated || !user?.id) return;

    try {
      setIsLoading(true);
      setLoadError('');
      const response = await fetch(`${API_BASE}/api/users/${user.id}/favorites`, {
        method: 'GET',
        headers: authService.getAuthHeaders(),
      });
      if (!response.ok) {
        throw new Error(`API error: ${response.status}`);
      }
      const payload = await response.json();
      const favorites = Array.isArray(payload.favorites) ? payload.favorites : [];
      const shops = favorites
        .filter((fav) => fav.shop)
        .map((fav) => ({
          place_id: fav.place_id,
          name: fav.shop.name,
          address: fav.shop.address,
          vicinity: fav.shop.address,
          rating: fav.shop.rating,
          user_ratings_total: fav.shop.user_ratings_total,
          photos: fav.shop.photos || null,
        }));

      ensureCoffeeShopImageMap(shops);
      setFavoriteShops(shops);
    } catch (err) {
      console.error('Error loading favorites:', err);
      setLoadError(err.message || 'Gagal memuat favorit');
      setFavoriteShops([]);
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
    loadFavorites();
  }, [initialized, authLoading, isAuthenticated, loadFavorites]);

  useEffect(() => {
    document.title = 'Favorit - Cofind';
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
        variant="favorite"
        pageLabel="Favorit"
        title="Login diperlukan"
        description="Masuk ke akun Cofind untuk melihat dan mengelola coffee shop favorit Anda."
        returnPath="/favorite"
      />
    );
  }

  if (isLoading) {
    return <CollectionLoading message="Memuat favorit..." />;
  }

  if (loadError) {
    return (
      <CollectionPageLayout>
        <div className="py-12 text-center">
          <p className="text-sm text-red-600">{loadError}</p>
          <button
            type="button"
            onClick={loadFavorites}
            className="mt-4 rounded-control bg-cofind-primary px-4 py-2 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover"
          >
            Coba lagi
          </button>
        </div>
      </CollectionPageLayout>
    );
  }

  if (favoriteShops.length === 0) {
    return (
      <CollectionEmptyState
        icon={
          <svg
            className="mx-auto h-16 w-16 text-cofind-primary sm:h-20 sm:w-20 md:h-24 md:w-24"
            fill="none"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="1.5"
            stroke="currentColor"
            viewBox="0 0 24 24"
            aria-hidden
          >
            <path d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z" />
          </svg>
        }
        title="Belum ada favorit"
        description="Tandai coffee shop dari halaman detail untuk disimpan di sini."
        primaryTo="/"
        primaryLabel="Jelajahi coffee shop"
      />
    );
  }

  return (
    <CollectionPageLayout>
      <CollectionPageHeader
        title="Favorit Saya"
        subtitle={`${favoriteShops.length} coffee shop yang Anda sukai`}
        icon={
          <svg
            className="h-9 w-9 text-cofind-primary sm:h-10 sm:w-10"
            fill="none"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="1.75"
            stroke="currentColor"
            viewBox="0 0 24 24"
            aria-hidden
          >
            <path d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z" />
          </svg>
        }
      />
      <div className={SHOP_CATALOG_GRID_CLASS}>
        {favoriteShops.map((shop) => (
          <div key={shop.place_id}>
            <CoffeeShopCard shop={shop} />
          </div>
        ))}
      </div>
    </CollectionPageLayout>
  );
};

export default Favorite;