// src/components/RecommendationModal.jsx
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { CONTEXT_PILL_OPTIONS, FACILITY_ATTRIBUTE_LABELS } from '../constants/reviewPills';
import RecommendationMap from './RecommendationMap';
import { distanceKmFromUser, formatDistanceKm, parseShopLatLng } from '../utils/geo';
import SummaryWithEvidenceLinks from './SummaryWithEvidenceLinks';
import { resolveSummaryEvidenceSpans } from '../utils/summaryEvidenceSpans';
import { googleMapsDirectionsUrl } from '../utils/mapDirections';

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
    return { text: displayIndex === 0 ? 'Rekomendasi Utama' : 'Alternatif' };
}

function formatTotalDurationLabel(totalSec) {
    const n = Math.max(0, Math.floor(Number(totalSec) || 0));
    if (!Number.isFinite(n)) return null;
    return n === 1 ? '1 detik' : `${n} detik`;
}

const iconProps = {
    viewBox: '0 0 20 20',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.75,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    'aria-hidden': true,
};

function CloseIcon({ className = '' }) {
    return (
        <svg className={className} {...iconProps}>
            <path d="M5 5l10 10M15 5L5 15" />
        </svg>
    );
}

function PinIcon({ className = '' }) {
    return (
        <svg className={className} {...iconProps}>
            <path d="M10 17.5s5.5-4.6 5.5-9a5.5 5.5 0 10-11 0c0 4.4 5.5 9 5.5 9z" />
            <circle cx="10" cy="8.5" r="2" />
        </svg>
    );
}

function CheckIcon({ className = '' }) {
    return (
        <svg className={className} {...iconProps}>
            <path d="M4.5 10.5l3.5 3.5 7.5-8" />
        </svg>
    );
}

function RouteIcon({ className = '' }) {
    return (
        <svg className={className} {...iconProps}>
            <path d="M5 15L15 5M8 5h7v7" />
        </svg>
    );
}

const FOCUS_RING =
    'focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-2 focus-visible:ring-offset-cofind-surface';

function secondaryActionClass() {
    return `inline-flex min-h-11 items-center justify-center gap-1.5 rounded-control border border-cofind-rule bg-cofind-surface px-4 text-sm font-medium text-cofind-ink transition-colors duration-200 hover:bg-cofind-paper ${FOCUS_RING}`;
}

function primaryActionClass() {
    return `inline-flex min-h-11 items-center justify-center gap-1.5 rounded-control border border-transparent bg-cofind-primary px-4 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover ${FOCUS_RING}`;
}

function itemKey(rec, shop, displayIndex) {
    return shop?.place_id || rec?.place_id || `${rec?.name}-${displayIndex}`;
}

const FOCUSABLE_SELECTOR =
    'a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])';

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
    intentOpening = '',
}) => {
    const dialogRef = useRef(null);
    const itemRefs = useRef({});
    const [activeKey, setActiveKey] = useState(null);

    // Kunci scroll latar, Escape menutup, fokus masuk ke dialog dan kembali ke pemicu saat ditutup.
    useEffect(() => {
        if (!isOpen) return undefined;
        const originalOverflow = document.body.style.overflow;
        document.body.style.overflow = 'hidden';
        const previouslyFocused = document.activeElement;
        const focusFrame = window.requestAnimationFrame(() => dialogRef.current?.focus());

        const handleKeyDown = (e) => {
            if (e.key === 'Escape') {
                onClose?.();
                return;
            }
            if (e.key !== 'Tab' || !dialogRef.current) return;
            const focusable = Array.from(dialogRef.current.querySelectorAll(FOCUSABLE_SELECTOR));
            if (!focusable.length) {
                e.preventDefault();
                return;
            }
            const first = focusable[0];
            const last = focusable[focusable.length - 1];
            if (e.shiftKey && (document.activeElement === first || document.activeElement === dialogRef.current)) {
                e.preventDefault();
                last.focus();
            } else if (!e.shiftKey && document.activeElement === last) {
                e.preventDefault();
                first.focus();
            }
        };
        window.addEventListener('keydown', handleKeyDown);

        return () => {
            window.cancelAnimationFrame(focusFrame);
            document.body.style.overflow = originalOverflow;
            window.removeEventListener('keydown', handleKeyDown);
            if (previouslyFocused && typeof previouslyFocused.focus === 'function') {
                previouslyFocused.focus();
            }
        };
    }, [isOpen, onClose]);

    useEffect(() => {
        if (!isOpen) setActiveKey(null);
    }, [isOpen]);

    // Klik marker di peta → sorot item daftar dan gulir ke sana.
    const handleMapSelect = useCallback((key) => {
        setActiveKey(key);
        const node = itemRefs.current[key];
        if (node?.scrollIntoView) {
            const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
            node.scrollIntoView({ block: 'nearest', behavior: reduceMotion ? 'auto' : 'smooth' });
        }
    }, []);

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
    const mapAreaKey = items.length ? itemKey(items[0].rec, items[0].shop, 0) : null;
    const resolvedActiveKey = activeKey ?? mapAreaKey;

    const confirmedContextLine = formatPreferenceContextLine(
        confirmedPills,
        confirmedAttributes,
        confirmedSearchKeyword,
    );
    const hasEvidenceLinks = items.some(
        ({ rec }) => resolveSummaryEvidenceSpans(rec, getModalSummaryText(rec)).length > 0,
    );

    return (
        <div
            className="fixed inset-0 z-[100] flex items-stretch justify-center sm:items-center sm:p-6"
            role="presentation"
        >
            <div
                className="absolute inset-0 bg-cofind-ink/50"
                onClick={onClose}
                aria-hidden="true"
            />

            <div
                ref={dialogRef}
                role="dialog"
                aria-modal="true"
                aria-labelledby="recommendation-modal-title"
                tabIndex={-1}
                className="cofind-dialog-in relative z-10 flex h-full w-full flex-col overflow-hidden bg-cofind-surface text-cofind-ink shadow-cofind-lg focus:outline-none sm:h-auto sm:max-h-[min(92vh,52rem)] sm:max-w-3xl sm:rounded-panel sm:border sm:border-cofind-rule lg:h-[min(88vh,50rem)] lg:max-w-6xl"
            >
                <header className="flex items-start justify-between gap-4 border-b border-cofind-rule px-4 py-3 sm:px-6 sm:py-4">
                    <div className="min-w-0">
                        <h2
                            id="recommendation-modal-title"
                            className="font-display text-xl font-bold leading-snug text-cofind-ink sm:text-2xl"
                        >
                            Rekomendasi Coffee Shop Untuk Anda
                        </h2>
                        {confirmedContextLine ? (
                            <p className="mt-1 line-clamp-2 text-sm text-cofind-muted">
                                Konteks:{' '}
                                <span className="font-medium text-cofind-ink">
                                    {confirmedContextLine}
                                </span>
                            </p>
                        ) : null}
                        {totalDurationSeconds != null ? (
                            <p className="mt-0.5 text-xs tabular-nums text-cofind-muted">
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
                        className={`-mr-1 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-control text-cofind-muted transition-colors duration-200 hover:bg-cofind-paper hover:text-cofind-ink ${FOCUS_RING}`}
                        aria-label="Tutup rekomendasi"
                    >
                        <CloseIcon className="h-5 w-5" />
                    </button>
                </header>

                {String(intentOpening || '').trim() ? (
                    <p className="border-b border-cofind-rule px-4 py-3 text-sm leading-relaxed text-cofind-ink sm:px-6">
                        {String(intentOpening).trim()}
                    </p>
                ) : null}

                {responseNotice ? (
                    <p
                        role="status"
                        className="border-b border-amber-200 bg-amber-50 px-4 py-2.5 text-sm leading-relaxed text-amber-950 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-100 sm:px-6"
                    >
                        {responseNotice}
                    </p>
                ) : null}

                {!items.length ? (
                    <div className="flex flex-1 items-center justify-center px-6 py-12 text-center text-sm text-cofind-muted">
                        Belum ada rekomendasi untuk ditampilkan. Tutup modal dan coba konteks lain di beranda.
                    </div>
                ) : (
                    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
                        {mapShops.length > 0 && (
                            <section
                                aria-label="Peta lokasi rekomendasi"
                                className="flex shrink-0 flex-col border-b border-cofind-rule lg:order-2 lg:w-[56%] lg:border-b-0 lg:border-l"
                            >
                                <div className="h-36 sm:h-52 lg:h-auto lg:min-h-0 lg:flex-1">
                                    <RecommendationMap
                                        userLocation={userLocation}
                                        shops={mapShops}
                                        activeKey={resolvedActiveKey}
                                        onSelect={handleMapSelect}
                                    />
                                </div>
                                <p className="flex items-center gap-2 border-t border-cofind-rule px-4 py-2 text-xs text-cofind-muted sm:px-6">
                                    {userLocation ? (
                                        <>
                                            <span
                                                aria-hidden="true"
                                                className="inline-block h-2.5 w-2.5 shrink-0 rounded-full border-2 border-white bg-blue-600 shadow-cofind-sm"
                                            />
                                            Titik biru: lokasi Anda
                                        </>
                                    ) : (
                                        'Aktifkan lokasi di beranda untuk melihat jarak'
                                    )}
                                    {mapMarkerCount === 0 ? (
                                        <span className="text-amber-800 dark:text-amber-300">
                                            · Koordinat toko belum tersedia di katalog; marker tidak dapat
                                            ditampilkan.
                                        </span>
                                    ) : null}
                                </p>
                            </section>
                        )}

                        <div className="cofind-scroll min-h-0 flex-1 overflow-y-auto lg:w-[44%] lg:flex-none">
                            {hasEvidenceLinks ? (
                                <p className="border-b border-cofind-rule px-4 py-2.5 text-xs text-cofind-muted sm:px-6">
                                    Teks bergaris putus-putus adalah klausa yang mendukung kebutuhan Anda dan terbukti dari ulasan pengunjung lain; ketuk untuk membaca ulasan aslinya.
                                </p>
                            ) : null}
                            <ol className="divide-y divide-cofind-rule">
                                {items.map(({ rec, shop, displayIndex }) => {
                                    const key = itemKey(rec, shop, displayIndex);
                                    const shopName = getShopDisplayName(rec, shop);
                                    const placeId = shop?.place_id || rec?.place_id;
                                    const summaryText = getModalSummaryText(rec);
                                    const summarySpans = resolveSummaryEvidenceSpans(rec, summaryText);
                                    const facilityBadges = getMatchedFacilityBadges(rec, confirmedPills);
                                    const distanceKm = distanceKmFromUser(userLocation, shop || rec);
                                    const distanceLabel = formatDistanceKm(distanceKm);
                                    const rankLabel = getRecommendationRankLabel(displayIndex);
                                    const isActive = key === resolvedActiveKey;
                                    const isLead = displayIndex === 0;
                                    const routeUrl = googleMapsDirectionsUrl(
                                        userLocation,
                                        parseShopLatLng(shop || rec),
                                    );
                                    return (
                                        <li
                                            key={key}
                                            ref={(node) => {
                                                if (node) itemRefs.current[key] = node;
                                                else delete itemRefs.current[key];
                                            }}
                                            onMouseEnter={() => setActiveKey(key)}
                                            onFocus={() => setActiveKey(key)}
                                            className={`px-4 py-5 transition-colors duration-200 sm:px-6 ${
                                                isActive ? 'bg-cofind-paper' : ''
                                            }`}
                                        >
                                            <div className="flex items-start gap-3">
                                                <button
                                                    type="button"
                                                    onClick={() => setActiveKey(key)}
                                                    aria-pressed={isActive}
                                                    aria-label={`Tampilkan ${shopName} di peta`}
                                                    className={`mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-bold tabular-nums transition-colors duration-200 ${FOCUS_RING} ${
                                                        isActive
                                                            ? 'bg-cofind-secondary text-cofind-on-secondary'
                                                            : 'bg-cofind-primary text-cofind-on-primary'
                                                    }`}
                                                >
                                                    {displayIndex + 1}
                                                </button>

                                                <div className="min-w-0 flex-1">
                                                    <h3
                                                        className={`font-display font-bold leading-snug text-cofind-ink ${
                                                            isLead ? 'text-xl' : 'text-lg'
                                                        }`}
                                                    >
                                                        {placeId ? (
                                                            <Link
                                                                to={`/shop/${placeId}`}
                                                                target="_blank"
                                                                rel="noopener noreferrer"
                                                                title="Buka detail toko di tab baru"
                                                                className={`rounded-sm underline decoration-cofind-rule decoration-2 underline-offset-4 transition-colors duration-200 hover:decoration-cofind-secondary ${FOCUS_RING}`}
                                                            >
                                                                {shopName}
                                                            </Link>
                                                        ) : (
                                                            shopName
                                                        )}
                                                    </h3>

                                                    <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-cofind-muted">
                                                        <span
                                                            className={
                                                                isLead
                                                                    ? 'font-semibold text-cofind-secondary'
                                                                    : 'font-medium'
                                                            }
                                                        >
                                                            {rankLabel.text}
                                                        </span>
                                                        {distanceLabel ? (
                                                            <span
                                                                title="Jarak garis lurus dari lokasi Anda"
                                                                className="inline-flex items-center gap-1 tabular-nums"
                                                            >
                                                                <PinIcon className="h-4 w-4" />± {distanceLabel}
                                                            </span>
                                                        ) : null}
                                                    </p>

                                                    {facilityBadges.length ? (
                                                        <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Fasilitas yang sesuai">
                                                            {facilityBadges.map((badge) => (
                                                                <li
                                                                    key={`${placeId || shopName}-${badge.pill}`}
                                                                    title="Sesuai fasilitas tambahan yang Anda pilih (profil, database, atau ulasan)"
                                                                    className="inline-flex items-center gap-1 rounded-control border border-cofind-secondary/30 bg-cofind-secondary/10 px-2 py-1 text-xs font-medium text-cofind-secondary"
                                                                >
                                                                    <CheckIcon className="h-3.5 w-3.5" />
                                                                    {badge.label}
                                                                </li>
                                                            ))}
                                                        </ul>
                                                    ) : null}

                                                    <SummaryWithEvidenceLinks
                                                        className="mt-3 max-w-[65ch] text-[15px] leading-relaxed text-cofind-ink"
                                                        text={summaryText}
                                                        spans={summarySpans}
                                                        rec={rec}
                                                    />

                                                    <div className="mt-4 flex flex-wrap gap-2">
                                                        {placeId ? (
                                                            <Link
                                                                to={`/shop/${placeId}`}
                                                                onClick={() => onClose?.()}
                                                                className={isLead ? primaryActionClass() : secondaryActionClass()}
                                                            >
                                                                Lihat detail toko
                                                            </Link>
                                                        ) : null}
                                                        {routeUrl ? (
                                                            <a
                                                                href={routeUrl}
                                                                target="_blank"
                                                                rel="noopener noreferrer"
                                                                className={secondaryActionClass()}
                                                            >
                                                                Rute
                                                                <RouteIcon className="h-4 w-4" />
                                                            </a>
                                                        ) : null}
                                                    </div>
                                                </div>
                                            </div>
                                        </li>
                                    );
                                })}
                            </ol>
                        </div>
                    </div>
                )}

                <footer className="flex flex-col gap-3 border-t border-cofind-rule bg-cofind-paper px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4 sm:px-6">
                    <button
                        type="button"
                        onClick={onClose}
                        className={`${primaryActionClass()} w-full sm:ml-auto sm:w-auto`}
                    >
                        Tutup
                    </button>
                </footer>
            </div>
        </div>
    );
};

export default RecommendationModal;
