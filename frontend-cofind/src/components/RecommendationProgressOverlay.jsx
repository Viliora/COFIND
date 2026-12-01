// src/components/RecommendationProgressOverlay.jsx
import React, { useEffect, useState } from 'react';

function formatElapsedSeconds(totalSec) {
    const n = Math.max(0, Math.floor(Number(totalSec) || 0));
    return n === 1 ? '1 detik' : `${n} detik`;
}

/** Tahap pipeline rekomendasi — teks ditulis untuk user, bukan istilah teknis. */
const STAGE_SEQUENCE = [
    {
        stage: 'start',
        label: 'Memahami konteks Anda',
        hint: 'Kami menyiapkan preferensi aktivitas yang Anda pilih.',
    },
    {
        stage: 'profiles',
        label: 'Mengumpulkan ulasan pengunjung',
        hint: 'Membaca pengalaman nyata dari coffee shop di Cofind.',
    },
    {
        stage: 'scoring',
        label: 'Mencari tempat yang relevan',
        hint: 'Mencocokkan ulasan dengan kebutuhan Anda, termasuk makna yang ditulis dengan kata berbeda.',
    },
    {
        stage: 'rerank',
        label: 'Memilih yang paling cocok',
        hint: 'AI membaca ulasan, memilah kelebihan dan catatan, lalu memilih hingga tiga tempat terbaik.',
    },
    {
        stage: 'summary',
        label: 'Menyusun rekomendasi untuk Anda',
        hint: 'Merangkum alasan rekomendasi dari ulasan pengunjung — tahap ini biasanya paling lama.',
    },
];

function resolveActiveIndex(stage) {
    if (stage === 'done') return STAGE_SEQUENCE.length;
    const idx = STAGE_SEQUENCE.findIndex((s) => s.stage === stage);
    return idx === -1 ? 0 : idx;
}

function StageMarker({ done, current, number }) {
    if (done) {
        return (
            <span
                className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-cofind-secondary text-cofind-on-secondary"
                aria-hidden="true"
            >
                <svg
                    className="h-3.5 w-3.5"
                    viewBox="0 0 20 20"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.25"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                >
                    <path d="M4.5 10.5l3.5 3.5 7.5-8" />
                </svg>
            </span>
        );
    }
    if (current) {
        return (
            <span
                className="relative flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-cofind-primary text-xs font-bold tabular-nums text-cofind-on-primary"
                aria-hidden="true"
            >
                <span className="absolute inset-0 rounded-full bg-cofind-primary/30 motion-safe:animate-ping" />
                <span className="relative">{number}</span>
            </span>
        );
    }
    return (
        <span
            className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-cofind-rule bg-cofind-surface text-xs font-medium tabular-nums text-cofind-muted"
            aria-hidden="true"
        >
            {number}
        </span>
    );
}

export default function RecommendationProgressOverlay({ open, progress, startedAtMs = null }) {
    const [elapsedSec, setElapsedSec] = useState(0);

    useEffect(() => {
        if (!open || startedAtMs == null) {
            setElapsedSec(0);
            return undefined;
        }
        const tick = () => {
            setElapsedSec(Math.max(0, Math.floor((Date.now() - startedAtMs) / 1000)));
        };
        tick();
        const id = window.setInterval(tick, 1000);
        return () => window.clearInterval(id);
    }, [open, startedAtMs]);

    if (!open) return null;

    const activeStage = progress?.stage || 'start';
    const activeIndex = resolveActiveIndex(activeStage);
    const isFinishing = activeStage === 'done';
    const rawPercent = Number(progress?.percent);
    const percent = Number.isFinite(rawPercent)
        ? Math.min(100, Math.max(0, rawPercent))
        : Math.round((activeIndex / STAGE_SEQUENCE.length) * 100);

    return (
        <div className="fixed inset-0 z-[110] flex items-center justify-center p-4 sm:p-6">
            <div className="absolute inset-0 bg-cofind-ink/50" aria-hidden="true" />
            <div
                className="cofind-dialog-in relative z-10 w-full max-w-md rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-lg"
                role="status"
                aria-live="polite"
                aria-busy={!isFinishing}
            >
                <div className="px-5 pb-4 pt-5 sm:px-6">
                    <div className="flex items-baseline justify-between gap-4">
                        <h3 className="font-display text-xl font-bold leading-snug text-cofind-ink">
                            {isFinishing ? 'Hampir selesai' : 'Sedang mencari rekomendasi'}
                        </h3>
                        {startedAtMs != null ? (
                            <p
                                className="shrink-0 text-sm tabular-nums text-cofind-muted"
                                aria-live="off"
                            >
                                {formatElapsedSeconds(elapsedSec)}
                            </p>
                        ) : null}
                    </div>
                    <p className="mt-1 text-sm leading-relaxed text-cofind-muted">
                        {isFinishing
                            ? 'Rekomendasi akan segera ditampilkan.'
                            : 'Mohon tunggu — hasil akan muncul otomatis setelah proses selesai.'}
                    </p>

                    <div
                        className="mt-4 h-1.5 overflow-hidden rounded-full bg-cofind-rule"
                        role="progressbar"
                        aria-label="Kemajuan pencarian rekomendasi"
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={Math.round(percent)}
                    >
                        <div
                            className="h-full origin-left rounded-full bg-cofind-secondary motion-safe:transition-transform motion-safe:duration-700 motion-safe:ease-out"
                            style={{ width: '100%', transform: `scaleX(${percent / 100})` }}
                        />
                    </div>
                </div>

                <ol className="border-t border-cofind-rule px-5 py-4 sm:px-6">
                    {STAGE_SEQUENCE.map((item, index) => {
                        const done = isFinishing || index < activeIndex;
                        const current = !isFinishing && index === activeIndex;
                        const isLast = index === STAGE_SEQUENCE.length - 1;
                        return (
                            <li
                                key={item.stage}
                                aria-current={current ? 'step' : undefined}
                                className="relative flex gap-3 pb-4 last:pb-0"
                            >
                                {!isLast ? (
                                    <span
                                        aria-hidden="true"
                                        className={`absolute left-3 top-6 -ml-px h-[calc(100%-1.5rem)] w-px ${
                                            done ? 'bg-cofind-secondary' : 'bg-cofind-rule'
                                        }`}
                                    />
                                ) : null}
                                <StageMarker done={done} current={current} number={index + 1} />
                                <div className="min-w-0 flex-1 pt-0.5">
                                    <p
                                        className={`text-sm leading-snug ${
                                            current
                                                ? 'font-semibold text-cofind-ink'
                                                : done
                                                  ? 'text-cofind-secondary'
                                                  : 'text-cofind-muted'
                                        }`}
                                    >
                                        {item.label}
                                    </p>
                                    {current ? (
                                        <p className="mt-0.5 text-xs leading-relaxed text-cofind-muted">
                                            {item.hint}
                                        </p>
                                    ) : null}
                                </div>
                            </li>
                        );
                    })}
                </ol>
            </div>
        </div>
    );
}
