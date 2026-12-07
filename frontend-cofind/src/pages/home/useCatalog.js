import { useEffect, useMemo, useRef, useState } from 'react';
import { readCatalogCache, writeCatalogCache } from '../../services/catalogCache';
import { ensureCoffeeShopImageMap } from '../../utils/coffeeShopImages';
import { preloadFeaturedImages } from '../../utils/imagePreloader';
import { getRecentlyViewedWithDetails } from '../../utils/recentlyViewed';
import { API_BASE } from '../../config/apiBase.js';
import {
  computeCatalogStats,
  pickFeaturedShops,
  pickTopRatedShops,
  sortShopsByGoogleMaps,
} from './catalog';

const CATALOG_TIMEOUT_MS = 45000;

/**
 * Muat katalog `/api/coffeeshops` sekali setelah auth siap (stale-while-revalidate:
 * cache lokal tampil seketika, lalu disegarkan dari API), beserta turunannya untuk Beranda.
 */
export function useCatalog(authLoading) {
  const [coffeeShops, setCoffeeShops] = useState([]);
  /** Agregat dari DB (catalog_stats di respons /api/coffeeshops). */
  const [catalogStats, setCatalogStats] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const hasLoadedRef = useRef(false);

  useEffect(() => {
    if (authLoading) {
      return undefined;
    }
    if (hasLoadedRef.current) {
      return undefined;
    }

    let isMounted = true;
    const controller = new AbortController();
    let timedOut = false;

    const timeoutId = setTimeout(() => {
      if (!isMounted || hasLoadedRef.current) {
        return;
      }
      timedOut = true;
      controller.abort();
    }, CATALOG_TIMEOUT_MS);

    const applyCatalog = (result) => {
      ensureCoffeeShopImageMap(result.data);
      setCoffeeShops(result.data);
      setCatalogStats(
        result.catalog_stats && typeof result.catalog_stats === 'object' ? result.catalog_stats : null,
      );
    };

    const showLoadError = (message) => {
      setError(message);
      setCoffeeShops([]);
      setCatalogStats(null);
      setIsLoading(false);
      hasLoadedRef.current = true;
    };

    const loadShops = async () => {
      const cached = readCatalogCache();
      if (cached) {
        applyCatalog(cached);
        setIsLoading(false);
        hasLoadedRef.current = true;
      }
      try {
        setError(null);

        // Tanpa header Content-Type di GET: menghindari preflight CORS; ETag ditangani cache HTTP browser.
        const response = await fetch(`${API_BASE}/api/coffeeshops`, {
          method: 'GET',
          signal: controller.signal,
        });

        if (!response.ok) {
          throw new Error(`API error: ${response.status}`);
        }

        const result = await response.json();

        if (!isMounted) {
          return;
        }

        if (result.status === 'success' && result.data) {
          applyCatalog(result);
          writeCatalogCache(result);
          setIsLoading(false);
          hasLoadedRef.current = true;
        } else {
          throw new Error(result.message || 'Failed to load shops');
        }
      } catch (err) {
        if (!isMounted) {
          return;
        }
        if (cached) {
          // Katalog tersimpan sudah tampil; kegagalan penyegaran tidak perlu mengganggu pengguna.
          console.warn('[ShopList] Revalidasi katalog gagal, memakai cache:', err);
          return;
        }
        if (err?.name === 'AbortError') {
          if (timedOut && !hasLoadedRef.current) {
            showLoadError('Server tidak merespons. Pastikan Flask jalan, lalu coba lagi.');
          }
          return;
        }
        console.error('[ShopList] Error loading data:', err);
        showLoadError(err.message || 'Failed to load coffee shops');
      }
    };

    loadShops();

    return () => {
      isMounted = false;
      clearTimeout(timeoutId);
      controller.abort();
    };
  }, [authLoading]);

  /** Urutan katalog utama (rating Google + total review) — untuk hero dan grid. */
  const sortedShops = useMemo(() => sortShopsByGoogleMaps(coffeeShops), [coffeeShops]);
  const featuredShops = useMemo(() => pickFeaturedShops(coffeeShops), [coffeeShops]);
  const topRatedShops = useMemo(() => pickTopRatedShops(coffeeShops), [coffeeShops]);
  const recentlyViewedShops = useMemo(() => getRecentlyViewedWithDetails(coffeeShops), [coffeeShops]);
  const stats = useMemo(() => computeCatalogStats(catalogStats, coffeeShops), [catalogStats, coffeeShops]);

  // Preload gambar Featured dengan jeda kecil agar tidak mengganggu render awal.
  useEffect(() => {
    if (featuredShops.length > 0 && !isLoading) {
      const timer = setTimeout(() => {
        preloadFeaturedImages(featuredShops)
          .then(() => {
            console.log('[ShopList] Featured images preloaded successfully');
          })
          .catch((err) => {
            console.warn('[ShopList] Some featured images failed to preload:', err);
          });
      }, 100);

      return () => clearTimeout(timer);
    }
  }, [featuredShops, isLoading]);

  return {
    coffeeShops,
    isLoading,
    error,
    sortedShops,
    featuredShops,
    topRatedShops,
    recentlyViewedShops,
    stats,
  };
}
