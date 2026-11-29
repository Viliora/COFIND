/** place_id sentinel: umpan balik untuk satu sesi/modal rekomendasi, bukan per toko. */
export const SESSION_FEEDBACK_PLACE_ID = '__recommendation_session__';

/**
 * Gabungkan aktivitas, atribut fasilitas, dan kata kunci agar kunci feedback
 * selaras dengan konteks permintaan rekomendasi.
 */
export function buildFeedbackPreferences(activityPills = [], attributePills = [], searchKeyword = '') {
  const merged = [];
  const seen = new Set();
  const push = (value) => {
    const v = String(value || '').trim().toLowerCase();
    if (!v || seen.has(v)) return;
    seen.add(v);
    merged.push(v);
  };
  (Array.isArray(activityPills) ? activityPills : []).forEach(push);
  (Array.isArray(attributePills) ? attributePills : []).forEach(push);
  const kw = String(searchKeyword || '').trim().toLowerCase();
  if (kw) push(`q:${kw.slice(0, 80)}`);
  if (!merged.length) merged.push('general');
  return merged;
}