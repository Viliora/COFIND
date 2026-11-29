import React from 'react';

const TONE_STYLES = {
  default: 'border-cofind-rule',
  primary: 'border-cofind-secondary/35 bg-gradient-to-br from-cofind-surface to-cofind-paper',
  warning: 'border-amber-200/80 bg-amber-50/50',
  success: 'border-emerald-200/80 bg-emerald-50/40',
};

export default function AdminStatCard({ label, value, helper, tone = 'default' }) {
  const toneClass = TONE_STYLES[tone] || TONE_STYLES.default;

  return (
    <div
      className={`rounded-panel border bg-cofind-surface p-5 shadow-cofind-sm transition-colors duration-200 hover:border-cofind-secondary/30 ${toneClass}`}
    >
      <p className="text-[11px] font-semibold uppercase tracking-wider text-cofind-muted">{label}</p>
      <p className="mt-2 font-display text-3xl font-bold tabular-nums tracking-tight text-cofind-ink">{value}</p>
      {helper ? <p className="mt-2 text-xs leading-relaxed text-cofind-muted">{helper}</p> : null}
    </div>
  );
}