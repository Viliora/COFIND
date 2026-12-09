import { useEffect, useMemo, useState } from 'react';
import { API_BASE } from '../../config/apiBase.js';
import { addToRecentlyViewed } from '../../utils/recentlyViewed';
import { normalizeReviewRatingSummary, normalizeShopDetail } from './normalizeShop';

const LOAD_FAILED_MESSAGE =
  'Tidak dapat memuat detail coffee shop. Pastikan koneksi internet dan konfigurasi database sudah benar.';

/**
 * Muat detail satu coffee shop dari backend (sumber data sama dengan beranda),
 * set judul tab, dan catat ke "Just Seen". Ringkasan bintang ulasan ikut disimpan di sini
 * karena payload detail sudah membawanya; useShopRatings memperbaruinya kemudian.
 */
export function useShopDetail(placeIdFromRoute) {
  const [shop, setShop] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reviewRatingSummary, setReviewRatingSummary] = useState(null);

  // place_id kanonik dari backend bila sudah ada, selain itu dari URL.
  const placeIdForApi = useMemo(() => {
    if (shop?.place_id != null && String(shop.place_id).trim() !== '') {
      return String(shop.place_id).trim();
    }
    return placeIdFromRoute;
  }, [shop?.place_id, placeIdFromRoute]);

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
            const normalized = normalizeShopDetail(detail);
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

        throw new Error(LOAD_FAILED_MESSAGE);
      } catch (err) {
        console.error("Load Error:", err);
        setError(err.message || 'Gagal memuat detail toko');
        setShop(null);
        setIsLoading(false);
      }
    };

    loadShop();
  }, [placeIdFromRoute]);

  return { shop, isLoading, error, placeIdForApi, reviewRatingSummary, setReviewRatingSummary };
}
