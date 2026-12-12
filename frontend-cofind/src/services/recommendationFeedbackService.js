import { SESSION_FEEDBACK_PLACE_ID } from '../constants/recommendationFeedback';

async function parseJson(res) {
  try {
    return await res.json();
  } catch {
    return null;
  }
}

/**
 * Vote saat ini untuk seluruh set rekomendasi dalam modal (satu baris per user + konteks).
 */
export async function fetchSessionRecommendationFeedback({ apiBase, token, preferences }) {
  if (!token || !Array.isArray(preferences) || preferences.length === 0) {
    return { vote: null };
  }
  const prefsQuery = encodeURIComponent(preferences.join(','));
  const placeQuery = encodeURIComponent(SESSION_FEEDBACK_PLACE_ID);
  const res = await fetch(
    `${apiBase}/api/recommend-by-preferences/feedback?preferences=${prefsQuery}&place_ids=${placeQuery}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    },
  );
  const body = await parseJson(res);
  if (!res.ok || body?.status !== 'success') {
    const message = body?.message || 'Gagal memuat feedback';
    throw new Error(message);
  }
  const entry = body.feedback_by_place_id?.[SESSION_FEEDBACK_PLACE_ID];
  return { vote: entry?.vote || null };
}

export async function submitSessionRecommendationFeedback({
  apiBase,
  token,
  preferences,
  vote,
}) {
  if (!token) throw new Error('Login diperlukan');
  const res = await fetch(`${apiBase}/api/recommend-by-preferences/feedback`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      place_id: SESSION_FEEDBACK_PLACE_ID,
      preferences,
      vote,
    }),
  });
  const body = await parseJson(res);
  if (!res.ok || body?.status !== 'success') {
    throw new Error(body?.message || 'Gagal menyimpan feedback');
  }
  return body.feedback;
}
