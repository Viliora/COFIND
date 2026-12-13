import { useEffect, useMemo, useState } from 'react';
import { authService } from '../../services/authService';
import { streamRecommendations } from '../../services/recommendationStream';
import { trackEvent } from '../../services/eventTracker';
import { CONTEXT_PILL_OPTIONS, FACILITY_ATTRIBUTE_OPTIONS } from '../../constants/reviewPills';
import { buildFeedbackPreferences } from '../../constants/recommendationFeedback';
import {
  applyLastRecommendationSession,
  loadLastRecommendationSession,
  saveLastRecommendationSession,
} from '../../utils/lastRecommendationSession';
import { LOCATION_CONSENT_GRANTED } from '../../utils/locationConsent';
import { API_BASE } from '../../config/apiBase.js';
import { sanitizeFreeTextQuery } from './catalog';

const LOGIN_REQUIRED_MESSAGE = 'Silakan login untuk mendapatkan rekomendasi konteks.';
const NOTIFICATION_MS = 3200;

function elapsedSeconds(startedAtMs) {
  return Math.max(0, Math.round((Date.now() - startedAtMs) / 1000));
}

/** Tolak respons stream yang tidak bisa dipakai (HTTP gagal atau body kosong). */
function assertReadableResponse(statusCode, data) {
  if (statusCode < 200 || statusCode >= 300) {
    throw new Error(data?.message || 'Rekomendasi AI sedang gagal diproses. Coba lagi.');
  }
  if (!data) {
    throw new Error('Rekomendasi AI mengirim respons yang tidak bisa dibaca.');
  }
}

/**
 * Alur rekomendasi Beranda: pilihan pill/fasilitas atau kata kunci → OK → (pilihan lokasi)
 * → stream `recommend-by-preferences` → modal hasil. Juga memegang modal login untuk tamu,
 * toast notifikasi, dan sesi rekomendasi terakhir (sessionStorage per user).
 *
 * @param {{user: object|null, authLoading: boolean, location: ReturnType<import('./useUserLocation').useUserLocation>}} args
 */
export function useRecommendationFlow({ user, authLoading, location }) {
  // Pilihan pengguna (draft) dan konteks yang sudah dikonfirmasi lewat OK.
  const [selectedPills, setSelectedPills] = useState([]);
  const [confirmedPills, setConfirmedPills] = useState([]);
  const [selectedAttributes, setSelectedAttributes] = useState([]);
  const [confirmedAttributes, setConfirmedAttributes] = useState([]);
  const [searchKeyword, setSearchKeyword] = useState('');
  const [confirmedSearchKeyword, setConfirmedSearchKeyword] = useState('');

  // Hasil dan status run rekomendasi.
  const [llmRecommendations, setLlmRecommendations] = useState([]);
  const [pillRecommendLoading, setPillRecommendLoading] = useState(false);
  const [pillRecommendProgress, setPillRecommendProgress] = useState(null);
  /** Timestamp ms saat overlay SSE dibuka (awal stream rekomendasi). */
  const [recommendationRunStartedAt, setRecommendationRunStartedAt] = useState(null);
  /** Total detik run terakhir yang sukses — ditampilkan di RecommendationModal. */
  const [recommendationTotalSeconds, setRecommendationTotalSeconds] = useState(null);
  const [pillRecommendError, setPillRecommendError] = useState('');
  /** Pesan framing dari backend (negatif / abstention parsial), ditampilkan di modal. */
  const [recommendationResponseNotice, setRecommendationResponseNotice] = useState('');
  const [recommendationIntentOpening, setRecommendationIntentOpening] = useState('');
  // run_id telemetri dari run terakhir; menghubungkan klik di modal dengan baris pipeline.
  const [recommendationRunId, setRecommendationRunId] = useState(null);
  const [recommendationNotification, setRecommendationNotification] = useState(null);

  // Modal.
  const [showRecommendationModal, setShowRecommendationModal] = useState(false);
  const [showPillLoginModal, setShowPillLoginModal] = useState(false);
  /** 'pill' | 'free_text' — teks modal login */
  const [pillLoginModalContext, setPillLoginModalContext] = useState('pill');
  const [showLocationChoiceModal, setShowLocationChoiceModal] = useState(false);
  const [locationChoiceSubmitting, setLocationChoiceSubmitting] = useState(false);

  const isPillPreferenceAvailable = Boolean(user) && !authLoading;

  useEffect(() => {
    const validActivities = new Set(CONTEXT_PILL_OPTIONS.map((p) => p.value));
    const validAttrs = new Set(FACILITY_ATTRIBUTE_OPTIONS.map((p) => p.value));
    const prune = (list, allowed) => list.filter((value) => allowed.has(value));
    setSelectedPills((prev) => prune(prev, validActivities));
    setConfirmedPills((prev) => prune(prev, validActivities));
    setSelectedAttributes((prev) => prune(prev, validAttrs));
    setConfirmedAttributes((prev) => prune(prev, validAttrs));
  }, []);

  // Pill + rekomendasi konteks hanya untuk pengguna login; bersihkan saat logout.
  useEffect(() => {
    if (authLoading) return;
    if (user) return;
    setSelectedPills([]);
    setConfirmedPills([]);
    setSelectedAttributes([]);
    setConfirmedAttributes([]);
    setLlmRecommendations([]);
    setPillRecommendError('');
    setShowRecommendationModal(false);
    setRecommendationNotification(null);
    setShowPillLoginModal(false);
  }, [authLoading, user]);

  useEffect(() => {
    if (user) setShowPillLoginModal(false);
  }, [user]);

  // Pulihkan rekomendasi AI terakhir saat user login / kembali ke beranda.
  useEffect(() => {
    if (authLoading || !user?.id) return;
    const session = loadLastRecommendationSession(user.id);
    if (!session) return;
    applyLastRecommendationSession(session, {
      setLlmRecommendations,
      setConfirmedPills,
      setConfirmedAttributes,
      setConfirmedSearchKeyword,
      setRecommendationTotalSeconds,
      setIntentOpening: setRecommendationIntentOpening,
    });
  }, [authLoading, user?.id]);

  // Modal login: kunci scroll body dan tutup dengan Escape.
  useEffect(() => {
    if (!showPillLoginModal) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setShowPillLoginModal(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [showPillLoginModal]);

  useEffect(() => {
    if (!recommendationNotification) return undefined;
    const timer = setTimeout(() => setRecommendationNotification(null), NOTIFICATION_MS);
    return () => clearTimeout(timer);
  }, [recommendationNotification]);

  const notifyError = (message) => setRecommendationNotification({ type: 'error', message });

  // --- Input preferensi (pill dan kata kunci saling eksklusif) ---

  const guardPillPreferenceAuth = () => {
    if (authLoading) return false;
    if (!user) {
      setPillLoginModalContext('pill');
      setShowPillLoginModal(true);
      trackEvent('login_prompt', { context: 'pill' });
      return false;
    }
    return true;
  };

  const changePillSelection = (setSelection) => (next) => {
    if (!guardPillPreferenceAuth()) return;
    if (pillRecommendLoading) return;
    setPillRecommendError('');
    if (searchKeyword.trim()) setSearchKeyword('');
    setSelection(next);
  };

  const openLoginModalForFreeText = () => {
    if (authLoading || user) return;
    setPillLoginModalContext('free_text');
    setShowPillLoginModal(true);
    trackEvent('login_prompt', { context: 'free_text' });
  };

  const handleSearchKeywordChange = (value) => {
    if (!user) return;
    const next = sanitizeFreeTextQuery(value);
    setSearchKeyword(next);
    if (next.trim() && (selectedPills.length > 0 || selectedAttributes.length > 0)) {
      setSelectedPills([]);
      setSelectedAttributes([]);
    }
  };

  // --- Status turunan untuk panel preferensi ---

  const hasConfirmedRecommendation = useMemo(
    () => confirmedPills.length > 0 || confirmedSearchKeyword.trim().length > 0,
    [confirmedPills, confirmedSearchKeyword],
  );

  const hasViewableLastRecommendation = useMemo(
    () => Array.isArray(llmRecommendations) && llmRecommendations.length > 0,
    [llmRecommendations],
  );

  const hasPendingPillChanges = useMemo(() => {
    const selectedKey = [...selectedPills, ...selectedAttributes].sort().join('|');
    const confirmedKey = [...confirmedPills, ...confirmedAttributes].sort().join('|');
    return (
      selectedKey !== confirmedKey
      || searchKeyword.trim() !== confirmedSearchKeyword.trim()
    );
  }, [selectedPills, selectedAttributes, confirmedPills, confirmedAttributes, searchKeyword, confirmedSearchKeyword]);

  /** Banner + tombol utama untuk membuka modal rekomendasi tersimpan. */
  const showLastRecommendationBanner = isPillPreferenceAvailable && hasViewableLastRecommendation;

  /**
   * Baris status hijau di bawah OK — hanya jika tidak ada banner (hindari duplikasi)
   * dan analisis masih sesuai konteks yang dikonfirmasi (bukan draft pill baru).
   */
  const showLastAnalysisStatusLine =
    hasViewableLastRecommendation
    && !pillRecommendLoading
    && !showRecommendationModal
    && !hasPendingPillChanges
    && !showLastRecommendationBanner;

  const showRecommendationStatusSection =
    hasConfirmedRecommendation
    || hasViewableLastRecommendation
    || (!!pillRecommendError && !pillRecommendLoading);

  const hasRecommendableInput =
    selectedPills.length > 0
    || selectedAttributes.length > 0
    || searchKeyword.trim().length > 0;

  const recommendationFeedbackPreferences = useMemo(
    () => buildFeedbackPreferences(confirmedPills, confirmedAttributes, confirmedSearchKeyword),
    [confirmedPills, confirmedAttributes, confirmedSearchKeyword],
  );

  // --- Run rekomendasi (stream) ---

  /** Gagal: kosongkan hasil, tutup modal, dan (bila ada pesan) tampilkan toast. */
  const failRun = (errorText, notifyMessage) => {
    setPillRecommendError(errorText);
    setLlmRecommendations([]);
    setShowRecommendationModal(false);
    if (notifyMessage) notifyError(notifyMessage);
  };

  const applySuccessfulRun = (data, confirmed, runStartedAt) => {
    const recommendations = data.recommendations;
    setRecommendationRunId(data?.llm_pipeline?.run_id || null);
    const intentOpening = String(data.intent_opening || '').trim();
    setLlmRecommendations(recommendations);
    setRecommendationIntentOpening(intentOpening);
    if (recommendations.length === 0) {
      setRecommendationResponseNotice('');
      const emptyMessage = data?.message
        || 'Maaf, saat ini belum ada coffee shop yang cocok dengan konteks ini. Coba konteks lain.';
      setPillRecommendError(emptyMessage);
      notifyError(emptyMessage);
    } else {
      setRecommendationResponseNotice(data?.message ? String(data.message) : '');
      if (user?.id) {
        saveLastRecommendationSession({
          userId: user.id,
          recommendations,
          otherOptions: Array.isArray(data.other_options) ? data.other_options : [],
          confirmedPills: confirmed.pills,
          confirmedAttributes: confirmed.attributes,
          confirmedSearchKeyword: confirmed.keyword,
          totalDurationSeconds: elapsedSeconds(runStartedAt),
          intentOpening,
        });
      }
    }
    setRecommendationTotalSeconds(elapsedSeconds(runStartedAt));
    setShowRecommendationModal(true);
  };

  const requestPillRecommendations = async (pillValues, attributeValues = [], queryText = '') => {
    if (!isPillPreferenceAvailable) return;
    const trimmedQueryText = String(queryText || '').trim();
    const hasActivities = Array.isArray(pillValues) && pillValues.length > 0;
    const hasAttributes = Array.isArray(attributeValues) && attributeValues.length > 0;
    const hasQueryText = trimmedQueryText.length > 0;
    if (!hasActivities && !hasAttributes && !hasQueryText) return;
    const token = authService.getToken();
    if (!token) {
      setPillRecommendError(LOGIN_REQUIRED_MESSAGE);
      notifyError(LOGIN_REQUIRED_MESSAGE);
      return;
    }
    const confirmed = {
      pills: hasActivities ? [...pillValues] : [],
      attributes: hasAttributes ? [...attributeValues] : [],
      keyword: hasQueryText ? trimmedQueryText : '',
    };
    setConfirmedPills(confirmed.pills);
    setConfirmedAttributes(confirmed.attributes);
    setConfirmedSearchKeyword(confirmed.keyword);
    const runStartedAt = Date.now();
    setRecommendationRunStartedAt(runStartedAt);
    setRecommendationTotalSeconds(null);
    setPillRecommendLoading(true);
    setPillRecommendProgress(null);
    setPillRecommendError('');
    setLlmRecommendations([]);
    setRecommendationRunId(null);
    setShowRecommendationModal(false);
    try {
      const { statusCode, body: data } = await streamRecommendations({
        apiBase: API_BASE,
        token,
        preferences: hasActivities ? pillValues : [],
        attributes: hasAttributes ? attributeValues : [],
        queryText: confirmed.keyword,
        onProgress: setPillRecommendProgress,
      });
      assertReadableResponse(statusCode, data);

      if (data.status === 'success' && Array.isArray(data.recommendations)) {
        applySuccessfulRun(data, confirmed, runStartedAt);
      } else {
        failRun(data?.message || 'Rekomendasi AI belum bisa ditampilkan.', data?.message);
      }
    } catch (err) {
      console.error('[ShopList] recommend-by-preferences error:', err);
      const message = err.message || 'Gagal menghubungi layanan rekomendasi AI.';
      failRun(message, message);
    } finally {
      setPillRecommendLoading(false);
      setPillRecommendProgress(null);
      setRecommendationRunStartedAt(null);
    }
  };

  const runWithCurrentSelection = () =>
    requestPillRecommendations(selectedPills, selectedAttributes, searchKeyword);

  // --- Tombol OK dan dialog pilihan lokasi ---

  const handleConfirmPills = async () => {
    if (!isPillPreferenceAvailable || !hasRecommendableInput) return;
    location.setLocationError(null);

    // Sudah menyetujui lokasi di notifikasi sticky: langsung minta rekomendasi, tanpa konfirmasi lagi.
    if (location.locationConsent === LOCATION_CONSENT_GRANTED) {
      setLocationChoiceSubmitting(true);
      try {
        if (!location.userLocation) await location.requestLocation();
      } catch {
        // Lokasi gagal diambil (mis. izin dicabut): tanyakan lagi lewat dialog pilihan.
        setLocationChoiceSubmitting(false);
        setShowLocationChoiceModal(true);
        return;
      }
      try {
        await runWithCurrentSelection();
      } finally {
        setLocationChoiceSubmitting(false);
      }
      return;
    }

    // Belum menjawab / menolak: tanyakan per permintaan.
    setShowLocationChoiceModal(true);
  };

  const handleRecommendWithLocation = async () => {
    if (!isPillPreferenceAvailable || !hasRecommendableInput) return;
    setLocationChoiceSubmitting(true);
    location.setLocationError(null);
    try {
      if (!location.userLocation) {
        await location.requestLocation();
      }
      location.updateLocationConsent(LOCATION_CONSENT_GRANTED);
      setShowLocationChoiceModal(false);
      await runWithCurrentSelection();
    } catch (err) {
      location.setLocationError(err?.message || 'Tidak dapat mengambil lokasi.');
    } finally {
      setLocationChoiceSubmitting(false);
    }
  };

  const handleRecommendWithoutLocation = async () => {
    if (!isPillPreferenceAvailable || !hasRecommendableInput) return;
    setLocationChoiceSubmitting(true);
    setShowLocationChoiceModal(false);
    try {
      await runWithCurrentSelection();
    } finally {
      setLocationChoiceSubmitting(false);
    }
  };

  const closeLocationChoiceModal = () => {
    if (locationChoiceSubmitting || pillRecommendLoading) return;
    setShowLocationChoiceModal(false);
    location.setLocationError(null);
  };

  return {
    // input
    selectedPills,
    selectedAttributes,
    searchKeyword,
    onActivitiesChange: changePillSelection(setSelectedPills),
    onFacilitiesChange: changePillSelection(setSelectedAttributes),
    handleSearchKeywordChange,
    openLoginModalForFreeText,
    isPillPreferenceAvailable,
    hasRecommendableInput,
    // hasil + status
    llmRecommendations,
    confirmedPills,
    confirmedAttributes,
    confirmedSearchKeyword,
    pillRecommendLoading,
    pillRecommendProgress,
    recommendationRunStartedAt,
    recommendationTotalSeconds,
    pillRecommendError,
    recommendationResponseNotice,
    recommendationIntentOpening,
    recommendationRunId,
    recommendationNotification,
    recommendationFeedbackPreferences,
    hasConfirmedRecommendation,
    hasViewableLastRecommendation,
    hasPendingPillChanges,
    showLastRecommendationBanner,
    showLastAnalysisStatusLine,
    showRecommendationStatusSection,
    // modal
    showRecommendationModal,
    openSavedRecommendationModal: () => {
      if (!hasViewableLastRecommendation) return;
      setShowRecommendationModal(true);
    },
    closeRecommendationModal: () => setShowRecommendationModal(false),
    showPillLoginModal,
    pillLoginModalContext,
    closeLoginModal: () => setShowPillLoginModal(false),
    showLocationChoiceModal,
    locationChoiceSubmitting,
    closeLocationChoiceModal,
    handleConfirmPills,
    handleRecommendWithLocation,
    handleRecommendWithoutLocation,
  };
}
