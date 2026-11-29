// src/components/RecommendationModal.jsx
import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CONTEXT_PILL_OPTIONS, FACILITY_ATTRIBUTE_LABELS, FACILITY_ATTRIBUTE_OPTIONS } from '../constants/reviewPills';
import RecommendationMap from './RecommendationMap';
import { distanceKmFromUser, formatDistanceKm, parseShopLatLng } from '../utils/geo';
import SummaryWithEvidenceLinks from './SummaryWithEvidenceLinks';
import { API_BASE } from '../config/apiBase';
import { authService } from '../services/authService';
import {
    fetchSessionRecommendationFeedback,
    submitSessionRecommendationFeedback,
} from '../services/recommendationFeedbackService';

function normalizeMatchText(value) {
    return String(value ?? '').trim().toLowerCase();
}

function pillLabelsFromValues(values) {
    const map = {
        ...FACILITY_ATTRIBUTE_LABELS,
        ...Object.fromEntries(CONTEXT_PILL_OPTIONS.map((p) => [p.value, p.label])),
    };
    return (Array.isArray(values) ? values : []).map((v) => map[v] || v).filter(Boolean);
}

function formatPreferenceContextLine(
    activityValues,
    attributeValues = [],
    searchKeyword = '',
) {
    const activityLabels = pillLabelsFromValues(activityValues);
    const attributeLabels = pillLabelsFromValues(attributeValues);
    const kw = String(searchKeyword || '').trim();
    const kwPart = kw ? `Kata kunci: "${kw}"` : '';
    if (!activityLabels.length && !attributeLabels.length) return kwPart;
    if (!attributeLabels.length) {
        return kwPart ? `${activityLabels.join(', ')} · ${kwPart}` : activityLabels.join(', ');
    }
    if (!activityLabels.length) {
        const attr = attributeLabels.join(', ');
        return kwPart ? `${attr} · ${kwPart}` : attr;
    }
    const pillPart = `${activityLabels.join(', ')} (${attributeLabels.join(', ')})`;
    return kwPart ? `${pillPart} · ${kwPart}` : pillPart;
}

function getShopDisplayName(rec, shop) {
    return String(rec?.name || shop?.name || 'Coffee shop').trim();
}

const FACILITY_ICON_BY_VALUE = Object.fromEntries(
    FACILITY_ATTRIBUTE_OPTIONS.map((option) => [option.value, option.icon]),
);

function getMatchedFacilityBadges(rec, confirmedPills = []) {
    const ev = rec?.supporting_evidence || {};
    const gate = ev.metadata_gate || {};
    const contradicted = new Set(
        (Array.isArray(gate.contradicted_pills) ? gate.contradicted_pills : []).map(String),
    );
    const selectedAttrs = new Set(
        (Array.isArray(confirmedPills) ? confirmedPills : [])
            .map(String)
            .filter((pill) => FACILITY_ATTRIBUTE_LABELS[pill]),
    );
    let pills = Array.isArray(rec?.matched_facility_pills) && rec.matched_facility_pills.length
        ? [...rec.matched_facility_pills]
        : (Array.isArray(gate.matched_attribute_pills) ? [...gate.matched_attribute_pills] : []);
    let labels = Array.isArray(rec?.matched_facility_labels) && rec.matched_facility_labels.length
        ? [...rec.matched_facility_labels]
        : (Array.isArray(gate.matched_attribute_labels) ? [...gate.matched_attribute_labels] : []);
    if (!pills.length) {
        const claimed = Array.isArray(gate.claimed_pills) ? gate.claimed_pills : [];
        pills = claimed.filter((pill) => FACILITY_ATTRIBUTE_LABELS[pill] && !contradicted.has(String(pill)));
        labels = pills.map((pill) => FACILITY_ATTRIBUTE_LABELS[pill] || pill);
    }

    return pills
        .map((pill, index) => {
            const key = String(pill);
            if (!FACILITY_ATTRIBUTE_LABELS[key] || contradicted.has(key)) return null;
            if (selectedAttrs.size && !selectedAttrs.has(key)) return null;
            return {
                pill: key,
                label: labels[index] || FACILITY_ATTRIBUTE_LABELS[key] || key,
                icon: FACILITY_ICON_BY_VALUE[key] || '',
            };
        })
        .filter(Boolean);
}

function getModalSummaryText(rec) {
    const ev = rec?.supporting_evidence || {};
    const fromQuotes = String(ev.modal_quote_summary || '').trim();
    if (fromQuotes) return fromQuotes;
    return String(rec?.explanation || '').trim();
}

function getRecommendationRankLabel(displayIndex) {
    if (displayIndex === 0) {
        return {
            text: 'Rekomendasi Utama',
            className:
                'border-cofind-secondary/50 bg-cofind-secondary/10 text-cofind-secondary dark:text-cofind-secondary',
        };
    }
    return {
        text: 'Alternatif',
        className:
            'border-gray-300 bg-white text-gray-600 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-300',
    };
}

function formatTotalDurationLabel(totalSec) {
    const n = Math.max(0, Math.floor(Number(totalSec) || 0));
    if (!Number.isFinite(n)) return null;
    return n === 1 ? '1 detik' : `${n} detik`;
}

function ThumbIcon({ up, className = '' }) {
    if (up) {
        return (
            <svg className={className} viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                <path d="M2 10.5a1.5 1.5 0 113 0v6a1.5 1.5 0 01-3 0v-6zM6 10.333v5.43a2 2 0 001.106 1.79l.05.025a4 4 0 002.496 0l.217-.108a2 2 0 001.685-1.982V8.317a1 1 0 00-.553-.894l-4.553-2.277a1 1 0 00-1.332.454L6 10.333zM16.5 7.5h-1.875a1.125 1.125 0 01-1.125-1.125v-1.5a3.375 3.375 0 00-6.75 0v8.25A3.375 3.375 0 009.75 13.5h5.085a2.25 2.25 0 001.99-1.206l.057-.113A2.25 2.25 0 0018 10.962V9.375A1.875 1.875 0 0016.125 7.5H16.5z" />
            </svg>
        );
    }
    return (
        <svg className={className} viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
            <path d="M18 9.5a1.5 1.5 0 11-3 0v-6a1.5 1.5 0 013 0v6zM14 9.667V4.237a2 2 0 00-1.106-1.79l-.05-.025a4 4 0 00-2.496 0l-.217.108a2 2 0 00-1.685 1.982v6.234a1 1 0 00.553.894l4.553 2.277a1 1 0 001.332-.454L14 9.667zM3.5 12.5h1.875A1.125 1.125 0 016.5 13.625v1.5a3.375 3.375 0 006.75 0v-8.25A3.375 3.375 0 0010.25 6.5H5.165a2.25 2.25 0 00-1.99 1.206l-.057.113A2.25 2.25 0 002 9.038V10.625A1.875 1.875 0 003.875 12.5H3.5z" />
        </svg>
    );
}

function sessionFeedbackChoiceClass(isActive, tone) {
    const base =
        'inline-flex min-h-11 min-w-[9.5rem] flex-1 items-center justify-center gap-2 rounded-control border px-3 py-2.5 text-sm font-medium transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 sm:min-w-[10.5rem] dark:focus-visible:ring-offset-gray-900';
    if (isActive && tone === 'helpful') {
        return `${base} border-cofind-secondary bg-cofind-secondary/15 text-cofind-secondary shadow-cofind-sm`;
    }
    if (isActive && tone === 'not_helpful') {
        return `${base} border-cofind-primary/50 bg-cofind-primary/10 text-cofind-primary`;
    }
    return `${base} border-transparent bg-cofind-surface text-cofind-ink hover:bg-cofind-paper`;
}

function RecommendationSessionFeedback({
    sessionVote,
    feedbackLoading,
    feedbackSaving,
    feedbackError,
    onVote,
}) {
    const busy = feedbackLoading || feedbackSaving;

    return (
        <div
            className="w-full min-w-0 rounded-panel border border-cofind-rule bg-cofind-paper px-4 py-3 sm:max-w-md"
            role="region"
            aria-labelledby="recommendation-feedback-title"
        >
            <p
                id="recommendation-feedback-title"
                className="font-display text-sm font-semibold text-cofind-ink"
            >
                Apakah rekomendasi ini membantu?
            </p>
            <p className="mt-1 text-xs leading-relaxed text-cofind-muted">
                Satu jawaban untuk seluruh daftar rekomendasi pada sesi ini.
            </p>

            <div
                className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-stretch"
                role="group"
                aria-label="Umpan balik rekomendasi"
            >
                <div className="flex w-full gap-1 rounded-panel border border-cofind-rule bg-cofind-surface p-1 sm:inline-flex sm:w-auto">
                    <button
                        type="button"
                        disabled={busy}
                        aria-pressed={sessionVote === 'helpful'}
                        onClick={() => onVote('helpful')}
                        className={sessionFeedbackChoiceClass(sessionVote === 'helpful', 'helpful')}
                    >
                        <ThumbIcon up className="h-5 w-5 shrink-0" />
                        <span>Membantu</span>
                    </button>
                    <button
                        type="button"
                        disabled={busy}
                        aria-pressed={sessionVote === 'not_helpful'}
                        onClick={() => onVote('not_helpful')}
                        className={sessionFeedbackChoiceClass(sessionVote === 'not_helpful', 'not_helpful')}
                    >
                        <ThumbIcon up={false} className="h-5 w-5 shrink-0" />
                        <span>Tidak membantu</span>
                    </button>
                </div>

                <div className="flex min-h-11 items-center sm:pl-1">
                    {feedbackLoading ? (
                        <span className="text-xs text-cofind-muted">Memuat pilihan Anda…</span>
                    ) : null}
                    {feedbackSaving ? (
                        <span className="text-xs text-cofind-muted">Menyimpan…</span>
                    ) : null}
                    {sessionVote && !feedbackSaving && !feedbackLoading ? (
                        <span className="text-xs font-medium text-cofind-secondary">Terima kasih.</span>
                    ) : null}
                </div>
            </div>

            {feedbackError ? (
                <p className="mt-2 text-xs text-red-700 dark:text-red-400" role="alert">
                    {feedbackError}
                </p>
            ) : null}
        </div>
    );
}

const RecommendationModal = ({
    isOpen,
    onClose,
    recommendations = [],
    shopsByKey = {},
    confirmedPills = [],
    confirmedAttributes = [],
    confirmedSearchKeyword = '',
    userLocation = null,
    totalDurationSeconds = null,
    responseNotice = '',
    feedbackPreferences = [],
    canSubmitFeedback = false,
}) => {
    useEffect(() => {
        if (!isOpen) return undefined;
        const originalOverflow = document.body.style.overflow;
        document.body.style.overflow = 'hidden';

        const handleKeyDown = (e) => {
            if (e.key === 'Escape') onClose?.();
        };
        window.addEventListener('keydown', handleKeyDown);

        return () => {
            document.body.style.overflow = originalOverflow;
            window.removeEventListener('keydown', handleKeyDown);
        };
    }, [isOpen, onClose]);

    const [sessionVote, setSessionVote] = useState(null);
    const [feedbackLoading, setFeedbackLoading] = useState(false);
    const [feedbackSaving, setFeedbackSaving] = useState(false);
    const [feedbackError, setFeedbackError] = useState('');

    useEffect(() => {
        if (!isOpen) {
            setSessionVote(null);
            setFeedbackError('');
            return undefined;
        }
        if (!canSubmitFeedback || !feedbackPreferences.length || !recommendations.length) {
            setSessionVote(null);
            return undefined;
        }
        const token = authService.getToken();
        if (!token) return undefined;

        let cancelled = false;
        setFeedbackLoading(true);
        setFeedbackError('');
        fetchSessionRecommendationFeedback({
            apiBase: API_BASE,
            token,
            preferences: feedbackPreferences,
        })
            .then(({ vote }) => {
                if (!cancelled) setSessionVote(vote);
            })
            .catch((err) => {
                if (!cancelled) setFeedbackError(err.message || 'Gagal memuat umpan balik');
            })
            .finally(() => {
                if (!cancelled) setFeedbackLoading(false);
            });

        return () => {
            cancelled = true;
        };
    }, [isOpen, canSubmitFeedback, feedbackPreferences, recommendations.length]);

    const handleSessionVote = async (vote) => {
        if (!canSubmitFeedback || feedbackSaving || feedbackLoading) return;
        const token = authService.getToken();
        if (!token) return;
        setFeedbackSaving(true);
        setFeedbackError('');
        try {
            await submitSessionRecommendationFeedback({
                apiBase: API_BASE,
                token,
                preferences: feedbackPreferences,
                vote,
            });
            setSessionVote(vote);
        } catch (err) {
            setFeedbackError(err.message || 'Gagal menyimpan umpan balik');
        } finally {
            setFeedbackSaving(false);
        }
    };

    if (!isOpen) return null;

    const items = recommendations
        .map((rec, apiIndex) => {
            const shop =
                (rec.place_id && shopsByKey[rec.place_id]) ||
                (rec.name && shopsByKey[normalizeMatchText(rec.name)]) ||
                null;
            return { rec, shop, apiIndex };
        })
        .filter((entry) => entry.shop)
        .filter((entry) => getModalSummaryText(entry.rec).length > 0)
        .sort((a, b) => {
            const fa = Number(a.rec?.final_score ?? a.rec?.score);
            const fb = Number(b.rec?.final_score ?? b.rec?.score);
            const na = Number.isFinite(fa) ? fa : -Infinity;
            const nb = Number.isFinite(fb) ? fb : -Infinity;
            if (nb !== na) return nb - na;
            return a.apiIndex - b.apiIndex;
        })
        .map(({ rec, shop }, displayIndex) => ({ rec, shop, displayIndex }));

    /** Koordinat ada di katalog `coffeeShops`, bukan di payload API rekomendasi. */
    const mapShops = items.map(({ rec, shop, displayIndex }) => ({
        ...shop,
        place_id: shop?.place_id || rec?.place_id,
        name: getShopDisplayName(rec, shop),
        address: shop?.address ?? rec?.address,
        _mapRank: displayIndex,
    }));
    const mapMarkerCount = mapShops.filter((s) => parseShopLatLng(s)).length;

    const confirmedContextLine = formatPreferenceContextLine(
        confirmedPills,
        confirmedAttributes,
        confirmedSearchKeyword,
    );

    return (
        <div
            className="fixed inset-0 z-[100] flex items-center justify-center p-4 sm:p-6"
            role="dialog"
            aria-modal="true"
            aria-labelledby="recommendation-modal-title"
        >
            <div
                className="absolute inset-0 bg-black/60 backdrop-blur-sm"
                onClick={onClose}
                aria-hidden="true"
            />

            <div className="relative z-10 w-full max-w-5xl max-h-[90vh] bg-white dark:bg-gray-900 rounded-2xl shadow-2xl flex flex-col overflow-hidden">
                <div className="flex items-start justify-between gap-3 px-5 sm:px-6 py-4 border-b border-cofind-rule bg-cofind-paper">
                    <div className="min-w-0">
                        <h2
                            id="recommendation-modal-title"
                            className="mt-1 text-lg sm:text-xl font-bold text-gray-900 dark:text-white"
                        >
                            Rekomendasi Coffee Shop Untuk Anda
                        </h2>
                        {responseNotice ? (
                            <p className="mt-2 text-xs sm:text-sm text-amber-900 dark:text-amber-100 bg-amber-50 dark:bg-amber-950/40 border border-amber-200/80 dark:border-amber-800/60 rounded-lg px-3 py-2">
                                {responseNotice}
                            </p>
                        ) : null}
                        {confirmedContextLine ? (
                            <p className="mt-1 text-xs sm:text-sm text-gray-600 dark:text-gray-300 line-clamp-2">
                                Konteks:{' '}
                                <span className="font-medium text-gray-800 dark:text-gray-100">
                                    {confirmedContextLine}
                                </span>
                            </p>
                        ) : null}
                        {totalDurationSeconds != null ? (
                            <p className="mt-1.5 text-xs text-cofind-muted tabular-nums">
                                Selesai dalam{' '}
                                <span className="font-semibold">
                                    {formatTotalDurationLabel(totalDurationSeconds)}
                                </span>
                                {' '}
                                sejak proses rekomendasi dimulai.
                            </p>
                        ) : null}
                    </div>
                    <button
                        type="button"
                        onClick={onClose}
                        className="flex-shrink-0 inline-flex h-9 w-9 items-center justify-center rounded-full bg-white/80 text-gray-600 hover:bg-white hover:text-gray-900 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700 shadow-sm transition-colors"
                        aria-label="Tutup rekomendasi"
                    >
                        <svg
                            className="w-5 h-5"
                            viewBox="0 0 20 20"
                            fill="currentColor"
                            aria-hidden="true"
                        >
                            <path
                                fillRule="evenodd"
                                d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                                clipRule="evenodd"
                            />
                        </svg>
                    </button>
                </div>

                <div className="flex-1 overflow-y-auto px-5 sm:px-6 py-5 bg-gray-50/60 dark:bg-gray-900">
                    {!items.length ? (
                        <div className="py-10 text-gray-600 dark:text-gray-400 text-sm text-center">
                            Belum ada rekomendasi untuk ditampilkan. Tutup modal dan coba konteks lain di beranda.
                        </div>
                    ) : (
                        <div className="space-y-4">
                            {mapShops.length > 0 && (
                                <div className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-700 dark:bg-gray-900/80">
                                    <div className="flex flex-wrap items-center justify-between gap-2">
                                        {userLocation ? (
                                            <span className="text-[11px] text-blue-600 dark:text-blue-400">
                                                Titik biru: lokasi Anda
                                            </span>
                                        ) : (
                                            <span className="text-[11px] text-amber-700 dark:text-amber-400">
                                                Aktifkan lokasi di beranda untuk melihat jarak
                                            </span>
                                        )}
                                    </div>
                                    {mapMarkerCount === 0 ? (
                                        <p className="mt-2 text-xs text-amber-800 dark:text-amber-300">
                                            Koordinat toko belum tersedia di katalog; marker tidak dapat
                                            ditampilkan.
                                        </p>
                                    ) : null}
                                    <RecommendationMap
                                        userLocation={userLocation}
                                        shops={mapShops}
                                    />
                                </div>
                            )}

                            <div className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-700 dark:bg-gray-900/80">
                                <ul className="space-y-4">
                                    {items.map(({ rec, shop, displayIndex }) => {
                                        const shopName = getShopDisplayName(rec, shop);
                                        const placeId = shop?.place_id || rec?.place_id;
                                        const summaryText = getModalSummaryText(rec);
                                        const facilityBadges = getMatchedFacilityBadges(rec, confirmedPills);
                                        const distanceKm = distanceKmFromUser(
                                            userLocation,
                                            shop || rec,
                                        );
                                        const distanceLabel = formatDistanceKm(distanceKm);
                                        const rankLabel = getRecommendationRankLabel(displayIndex);
                                        return (
                                            <li
                                                key={rec.place_id || `${rec.name}-${displayIndex}`}
                                                className="rounded-xl border border-gray-100 bg-gray-50/70 px-3 py-3 dark:border-gray-700 dark:bg-gray-900/50"
                                            >
                                                <div className="flex flex-wrap items-center gap-2">
                                                {placeId ? (
                                                    <Link
                                                        to={`/shop/${placeId}`}
                                                        onClick={() => onClose?.()}
                                                        className="inline-block text-sm font-semibold text-cofind-secondary hover:text-cofind-primary-hover hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-2 rounded dark:text-cofind-secondary dark:hover:text-cofind-paper dark:focus-visible:ring-offset-gray-900"
                                                    >
                                                        {shopName}
                                                    </Link>
                                                ) : (
                                                    <p className="text-sm font-semibold text-gray-900 dark:text-white">
                                                        {shopName}
                                                    </p>
                                                )}
                                                <span
                                                    className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${rankLabel.className}`}
                                                >
                                                    {rankLabel.text}
                                                </span>
                                                {distanceLabel ? (
                                                    <span
                                                        title="Jarak garis lurus dari lokasi Anda"
                                                        className="inline-flex items-center gap-1 rounded-full border border-cofind-rule bg-cofind-paper px-2 py-0.5 text-[11px] font-medium text-cofind-ink"
                                                    >
                                                        📍 ± {distanceLabel}
                                                    </span>
                                                ) : null}
                                                {facilityBadges.map((badge) => (
                                                    <span
                                                        key={`${placeId || shopName}-${badge.pill}`}
                                                        title="Sesuai fasilitas tambahan yang Anda pilih (profil, database, atau ulasan)"
                                                        className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-800 dark:border-emerald-800/70 dark:bg-emerald-950/40 dark:text-emerald-100"
                                                    >
                                                        {badge.icon ? <span aria-hidden>{badge.icon}</span> : null}
                                                        {badge.label}
                                                    </span>
                                                ))}
                                                </div>
                                                {summaryText ? (
                                                    <SummaryWithEvidenceLinks
                                                        className="mt-2 text-sm leading-relaxed text-gray-700 dark:text-gray-200"
                                                        text={summaryText}
                                                        rec={rec}
                                                    />
                                                ) : null}
                                            </li>
                                        );
                                    })}
                                </ul>
                            </div>
                        </div>
                    )}
                </div>

                <div className="flex flex-col gap-4 border-t border-cofind-rule bg-cofind-surface px-5 py-4 dark:border-gray-700 dark:bg-gray-900 sm:flex-row sm:items-end sm:justify-between sm:px-6">
                    {canSubmitFeedback && items.length > 0 ? (
                        <RecommendationSessionFeedback
                            sessionVote={sessionVote}
                            feedbackLoading={feedbackLoading}
                            feedbackSaving={feedbackSaving}
                            feedbackError={feedbackError}
                            onVote={handleSessionVote}
                        />
                    ) : null}
                    <div className="flex w-full shrink-0 justify-stretch sm:w-auto sm:justify-end">
                        <button
                            type="button"
                            onClick={onClose}
                            className="min-h-11 w-full rounded-control bg-cofind-primary px-5 py-2.5 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover sm:w-auto"
                        >
                            Tutup
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default RecommendationModal;
