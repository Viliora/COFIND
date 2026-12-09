/**
 * Fungsi murni untuk katalog Beranda: urutan, Featured, Top Rated, statistik,
 * jarak (radius peta), dan sanitasi kata kunci. Tidak ada state React di sini.
 */

export const CATALOG_PAGE_SIZE = 10;
export const MAX_SEARCH_KEYWORD_CHARS = 100;

/** Sama seperti CoffeeShopCard: rating & total ulasan dari data Google Maps. */
export function getGoogleRating(shop) {
  return shop?.rating != null ? Number(shop.rating) : 0;
}

export function getGoogleReviewCount(shop) {
  const n = Number(shop?.total_reviews ?? shop?.user_ratings_total ?? 0);
  return Number.isFinite(n) ? n : 0;
}

export function normalizeMatchText(value) {
  return String(value ?? '').trim().toLowerCase();
}

/** Urut katalog utama: rating tertinggi dulu, lalu jumlah review Google (banyak → sedikit). */
export function sortShopsByGoogleMaps(shops) {
  return [...shops].sort((a, b) => {
    const rDiff = getGoogleRating(b) - getGoogleRating(a);
    if (rDiff !== 0) return rDiff;
    return getGoogleReviewCount(b) - getGoogleReviewCount(a);
  });
}

/**
 * Featured: 5 teratas (rating Google ≥ 4.0) menurut skor
 * rating (40%) + popularitas (30%) + kelengkapan data (30%).
 */
export function pickFeaturedShops(shops) {
  if (shops.length === 0) return [];

  const calculateFeaturedScore = (shop) => {
    const rating = getGoogleRating(shop);
    const reviews = getGoogleReviewCount(shop);
    const maxReviews = Math.max(...shops.map((s) => getGoogleReviewCount(s)), 0);
    const normalizedReviews = maxReviews > 0 ? reviews / maxReviews : 0;
    const hasCompleteData = shop.address && rating > 0 && reviews > 0 ? 1 : 0.5;
    return (rating * 0.4) + (normalizedReviews * 5 * 0.3) + (hasCompleteData * 5 * 0.3);
  };

  return shops
    .filter((shop) => getGoogleRating(shop) >= 4.0)
    .map((shop) => ({ ...shop, featuredScore: calculateFeaturedScore(shop) }))
    .sort((a, b) => b.featuredScore - a.featuredScore)
    .slice(0, 5);
}

/** Top Rated: rating 4.5–5.0, urut rating lalu jumlah review. */
export function pickTopRatedShops(shops) {
  if (shops.length === 0) return [];

  return shops
    .filter((shop) => {
      const rating = getGoogleRating(shop);
      return rating >= 4.5 && rating <= 5.0;
    })
    .sort((a, b) => {
      const ratingA = getGoogleRating(a);
      const ratingB = getGoogleRating(b);
      if (ratingB !== ratingA) {
        return ratingB - ratingA;
      }
      return getGoogleReviewCount(b) - getGoogleReviewCount(a);
    });
}

/** Statistik beranda: agregat SQL dari DB (catalog_stats), fallback dari katalog yang dimuat. */
export function computeCatalogStats(catalogStats, shops) {
  if (catalogStats) {
    const avg = Number(catalogStats.avg_rating);
    return {
      total: Number(catalogStats.total_shops) || 0,
      avgRating: Number.isFinite(avg) ? avg.toFixed(1) : '0',
      topRated: Number(catalogStats.top_rated) || 0,
      totalReviews: Number(catalogStats.total_cofind_reviews) || 0,
    };
  }
  const rated = shops.filter((shop) => getGoogleRating(shop) > 0);
  const total = shops.length;
  const sumRating = rated.reduce((sum, shop) => sum + getGoogleRating(shop), 0);
  const avgRating = rated.length > 0 ? (sumRating / rated.length).toFixed(1) : '0';
  const topRated = shops.filter((shop) => {
    const r = getGoogleRating(shop);
    return r >= 4.5 && r <= 5;
  }).length;
  return { total, avgRating, topRated, totalReviews: 0 };
}

/** Jarak Haversine (km) antara dua koordinat. */
export function haversineKm(lat1, lng1, lat2, lng2) {
  const R = 6371;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLng = (lng2 - lng1) * Math.PI / 180;
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
    Math.sin(dLng / 2) * Math.sin(dLng / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
}

/** Coffee shop dalam radius (meter) dari lokasi pengguna, terdekat dulu. Kosong bila belum ada lokasi. */
export function shopsWithinRadius(shops, userLocation, radiusMeters) {
  if (!userLocation || !shops.length) return [];
  const radiusKm = radiusMeters / 1000;
  return shops
    .filter((shop) => shop.latitude != null && shop.longitude != null)
    .map((shop) => ({
      ...shop,
      _distanceKm: haversineKm(userLocation.lat, userLocation.lng, shop.latitude, shop.longitude),
    }))
    .filter((shop) => shop._distanceKm <= radiusKm)
    .sort((a, b) => a._distanceKm - b._distanceKm);
}

/** Peta shop berdasarkan place_id dan nama ternormalisasi (untuk modal rekomendasi). */
export function buildShopsByKey(shops) {
  const map = {};
  shops.forEach((shop) => {
    if (shop.place_id) map[shop.place_id] = shop;
    if (shop.name) map[normalizeMatchText(shop.name)] = shop;
  });
  return map;
}

/** Kata kunci bebas: hanya huruf, angka, koma, dan spasi; maks. 100 karakter. */
export function sanitizeFreeTextQuery(value) {
  return String(value || '')
    .replace(/[^A-Za-z0-9, ]/g, '')
    .slice(0, MAX_SEARCH_KEYWORD_CHARS);
}
