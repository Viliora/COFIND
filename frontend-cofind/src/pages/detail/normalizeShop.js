/**
 * Fungsi murni untuk halaman detail: bentuk ulang payload `/api/coffeeshops/place/<id>`
 * menjadi objek `shop` yang dipakai komponen, ringkasan bintang ulasan, dan warna fallback gambar.
 */
import { parseJsonField, resolveShopPlacesMeta } from '../../utils/googlePlacesDisplay';

/** Ringkasan bintang 1–5 dari tabel reviews (rating_summary backend). */
export function normalizeReviewRatingSummary(raw) {
  if (!raw) return null;
  return {
    star_counts: raw.star_counts || {},
    review_star_total: raw.review_star_total ?? 0,
    average_rating: raw.average_rating ?? null,
  };
}

/** Map bintang 1–5 ke bucket tampilan ShopVotesSummary (love/like/ok/dislike/hate). */
export function starCountsToRatingCounts(starCounts) {
  const stars = starCounts || {};
  return {
    love: Number(stars['5']) || 0,
    like: Number(stars['4']) || 0,
    ok: Number(stars['3']) || 0,
    dislike: Number(stars['2']) || 0,
    hate: Number(stars['1']) || 0,
  };
}

/**
 * Gabungkan kolom DB dengan snapshot Google Places (JSON string) menjadi objek shop.
 * Nilai DB diutamakan; snapshot hanya mengisi yang kosong.
 */
export function normalizeShopDetail(detail) {
  const googleSnapshot = parseJsonField(detail.google_places_snapshot);
  const facilities = parseJsonField(detail.facilities);
  const placesMeta = resolveShopPlacesMeta(
    { ...detail, opening_hours: googleSnapshot?.opening_hours },
    googleSnapshot,
  );
  return {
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
}

const FALLBACK_COLORS = ['#5c3d2e', '#1f6b5c', '#78716c', '#b45309', '#0f766e', '#44403c', '#57534e', '#92400e', '#115e59', '#713f12'];

/** Warna latar sementara gambar toko, stabil per nama. */
export function fallbackColorFor(name) {
  const seed = (name || 'Coffee Shop').length % 10;
  return FALLBACK_COLORS[seed % FALLBACK_COLORS.length];
}
