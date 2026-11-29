import React, { useMemo } from 'react';
import { adminSectionElementId } from '../../config/adminNav';

function SectionBlock({ title, description, sectionId, children }) {
  return (
    <section
      id={sectionId ? adminSectionElementId(sectionId) : undefined}
      className="scroll-mt-28 space-y-3"
    >
      <div className="border-b border-cofind-rule pb-2">
        <h3 className="font-display text-sm font-semibold uppercase tracking-wider text-cofind-ink">{title}</h3>
        {description ? <p className="mt-0.5 text-xs text-cofind-muted">{description}</p> : null}
      </div>
      {children}
    </section>
  );
}

function ChartCard({ title, description, children, empty = false, emptyMessage = 'Belum ada data.' }) {
  return (
    <article className="flex h-full flex-col rounded-panel border border-cofind-rule bg-cofind-surface p-5 shadow-cofind-sm">
      <header className="mb-4 border-b border-cofind-rule/60 pb-3">
        <h4 className="text-sm font-semibold text-cofind-ink">{title}</h4>
        {description ? <p className="mt-1 text-xs leading-relaxed text-cofind-muted">{description}</p> : null}
      </header>
      {empty ? (
        <p className="flex flex-1 items-center justify-center py-10 text-center text-sm text-cofind-muted">
          {emptyMessage}
        </p>
      ) : (
        <div className="flex-1">{children}</div>
      )}
    </article>
  );
}

function MetricTile({ label, value, sub }) {
  return (
    <div className="rounded-panel border border-cofind-rule/70 bg-cofind-paper/60 px-3 py-2.5">
      <p className="text-[10px] font-medium uppercase tracking-wide text-cofind-muted">{label}</p>
      <p className="mt-1 text-lg font-semibold tabular-nums text-cofind-ink">{value}</p>
      {sub ? <p className="mt-0.5 text-[10px] text-cofind-muted">{sub}</p> : null}
    </div>
  );
}

function DonutChart({ segments, centerLabel, centerValue }) {
  const size = 168;
  const stroke = 20;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const total = segments.reduce((sum, s) => sum + (Number(s.value) || 0), 0) || 1;

  let offset = 0;
  const arcs = segments.map((segment) => {
    const value = Number(segment.value) || 0;
    const length = (value / total) * circumference;
    const arc = {
      ...segment,
      dasharray: `${length} ${circumference - length}`,
      dashoffset: -offset,
    };
    offset += length;
    return arc;
  });

  return (
    <div className="flex flex-col items-center gap-6 sm:flex-row sm:items-start">
      <div className="relative shrink-0" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90" role="img" aria-label={centerLabel}>
          <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="var(--cofind-rule, #e7e5e4)" strokeWidth={stroke} />
          {arcs.map((arc) => (
            <circle
              key={arc.key}
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={arc.color}
              strokeWidth={stroke}
              strokeDasharray={arc.dasharray}
              strokeDashoffset={arc.dashoffset}
            />
          ))}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <p className="font-display text-2xl font-bold tabular-nums text-cofind-ink">{centerValue}</p>
          <p className="max-w-[7rem] text-[10px] uppercase tracking-wide text-cofind-muted">{centerLabel}</p>
        </div>
      </div>
      <ul className="w-full space-y-2.5">
        {segments.map((segment) => (
          <li key={segment.key} className="flex items-center justify-between gap-3 text-sm">
            <span className="flex min-w-0 items-center gap-2 text-cofind-ink">
              <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: segment.color }} />
              <span className="truncate">{segment.label}</span>
            </span>
            <span className="shrink-0 font-medium tabular-nums text-cofind-ink">{segment.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function HorizontalBars({ items, valueKey = 'value', labelKey = 'label', color = '#b45309', secondaryKey, secondaryColor = '#a8a29e' }) {
  const max = Math.max(
    1,
    ...items.map((item) => {
      const primary = Number(item[valueKey]) || 0;
      const secondary = secondaryKey ? Number(item[secondaryKey]) || 0 : 0;
      return primary + secondary;
    }),
  );

  return (
    <div className="space-y-3.5">
      {items.map((item, index) => {
        const primary = Number(item[valueKey]) || 0;
        const secondary = secondaryKey ? Number(item[secondaryKey]) || 0 : 0;
        const primaryPct = (primary / max) * 100;
        const secondaryPct = (secondary / max) * 100;
        return (
          <div key={`${item[labelKey]}-${index}`}>
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <p className="truncate text-sm text-cofind-ink">{item[labelKey]}</p>
              <p className="shrink-0 text-xs tabular-nums text-cofind-muted">
                {secondaryKey ? `${primary} / ${secondary}` : primary}
              </p>
            </div>
            <div className="flex h-2.5 overflow-hidden rounded-full bg-cofind-rule/80">
              <div className="h-full rounded-l-full transition-[width] duration-300" style={{ width: `${primaryPct}%`, backgroundColor: color }} />
              {secondaryKey ? (
                <div className="h-full transition-[width] duration-300" style={{ width: `${secondaryPct}%`, backgroundColor: secondaryColor }} />
              ) : null}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function TrendBars({ points }) {
  const max = Math.max(1, ...points.map((p) => Number(p.count) || 0));
  return (
    <div className="flex h-40 items-end gap-1.5 border-b border-cofind-rule/50 pb-1">
      {points.map((point) => {
        const value = Number(point.count) || 0;
        const heightPct = Math.max(value > 0 ? 10 : 4, (value / max) * 100);
        return (
          <div key={point.date} className="group flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1">
            <span className="text-[10px] font-medium tabular-nums text-cofind-muted opacity-0 transition-opacity group-hover:opacity-100">
              {value || '—'}
            </span>
            <div
              className="w-full min-h-[4px] rounded-t-md bg-cofind-primary transition-[height] duration-300"
              style={{ height: `${heightPct}%` }}
              title={`${point.label}: ${value}`}
            />
            <span className="w-full truncate text-center text-[9px] text-cofind-muted">{point.label}</span>
          </div>
        );
      })}
    </div>
  );
}

function formatPreferenceKey(key) {
  if (!key || key === '(kosong)') return 'Tanpa preferensi';
  return String(key)
    .split('+')
    .map((part) => part.replace(/_/g, ' '))
    .join(' + ');
}

const RETIRED_PREFERENCE_PILLS = new Set(['bersantai']);

function preferenceKeyHasRetiredPill(key) {
  return String(key || '')
    .split('+')
    .some((part) => RETIRED_PREFERENCE_PILLS.has(part.trim().toLowerCase()));
}

export default function AdminDashboardCharts({ charts }) {
  const feedback = charts?.recommendation_feedback || {};
  const feedbackSegments = useMemo(
    () => [
      { key: 'helpful', label: 'Membantu', value: feedback.helpful || 0, color: '#15803d' },
      { key: 'not_helpful', label: 'Tidak membantu', value: feedback.not_helpful || 0, color: '#b91c1c' },
    ],
    [feedback.helpful, feedback.not_helpful],
  );

  const contributors = (charts?.top_contributors || []).map((row) => ({
    label: `@${row.username}`,
    value: row.review_count || 0,
  }));

  const shops = (charts?.most_reviewed_shops || []).map((row) => ({
    label: row.shop_name,
    value: row.review_count || 0,
  }));

  const preferenceBars = (charts?.feedback_by_preference || [])
    .filter((row) => !preferenceKeyHasRetiredPill(row.preferences_key))
    .map((row) => ({
      label: formatPreferenceKey(row.preferences_key),
      helpful: row.helpful || 0,
      not_helpful: row.not_helpful || 0,
    }));

  const pipeline = charts?.pipeline_telemetry || {};
  const embedding = charts?.embedding_stats || {};
  const pipelineTrend = (pipeline.daily_runs || []).map((row) => {
    const date = String(row.date || '');
    const parts = date.split('-');
    const label = parts.length === 3 ? `${parts[2]}/${parts[1]}` : date;
    return { date, label, count: row.count || 0 };
  });

  const pipelineActive = (pipeline.runs_total || 0) > 0;

  return (
    <div className="space-y-8">
      <SectionBlock
        title="Kualitas rekomendasi"
        description="Feedback user terhadap hasil LLM."
        sectionId="dashboard-kualitas-rekomendasi"
      >
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <ChartCard
            title="Feedback rekomendasi"
            description="Rasio user yang merasa rekomendasi membantu."
            empty={(feedback.total || 0) === 0}
            emptyMessage="Belum ada feedback dari rekomendasi."
          >
            <DonutChart
              segments={feedbackSegments}
              centerValue={feedback.helpful_rate != null ? `${feedback.helpful_rate}%` : '—'}
              centerLabel="tingkat membantu"
            />
            <p className="mt-4 text-xs text-cofind-muted">
              {feedback.total || 0} feedback · {feedback.unique_users || 0} user unik
            </p>
          </ChartCard>

          <ChartCard
            title="Feedback per preferensi"
            description="Hijau = membantu, abu = tidak membantu."
            empty={preferenceBars.length === 0}
            emptyMessage="Belum ada feedback per preferensi."
          >
            <HorizontalBars
              items={preferenceBars}
              valueKey="helpful"
              secondaryKey="not_helpful"
              labelKey="label"
              color="#15803d"
              secondaryColor="#a8a29e"
            />
            <div className="mt-4 flex flex-wrap gap-4 text-[11px] text-cofind-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-green-700" /> Membantu
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-stone-400" /> Tidak membantu
              </span>
            </div>
          </ChartCard>
        </div>
      </SectionBlock>

      <SectionBlock
        title="Operasional pipeline"
        description="Telemetri 14 hari terakhir dari dashboard admin."
        sectionId="dashboard-pipeline-operasional"
      >
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
          <div className="xl:col-span-2">
          <ChartCard
            title="Request rekomendasi"
            description="Run pipeline sukses per hari."
            empty={!pipelineActive}
            emptyMessage="Belum ada run pipeline tercatat."
          >
            <TrendBars
              points={pipelineTrend.length ? pipelineTrend : [{ date: '-', label: '—', count: 0 }]}
            />
            <p className="mt-3 text-xs text-cofind-muted">
              {pipeline.runs_total || 0} run · rerank LLM{' '}
              {pipeline.rerank_llm_rate != null ? `${pipeline.rerank_llm_rate}%` : '—'}
            </p>
          </ChartCard>
          </div>

          <ChartCard
            title="Ringkasan performa"
            description="Rekor latensi & token per pipeline/request (14 hari) serta indeks embedding."
            empty={!pipelineActive && !embedding.embedded_count}
            emptyMessage="Belum ada metrik operasional."
          >
            <PipelineMetricGrid pipeline={pipeline} embedding={embedding} />
          </ChartCard>
        </div>
      </SectionBlock>

      <SectionBlock
        title="Kontribusi komunitas"
        description="User dan coffee shop yang paling aktif."
        sectionId="dashboard-kontribusi-komunitas"
      >
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <ChartCard
            title="Kontributor teratas"
            description="Berdasarkan jumlah review."
            empty={contributors.length === 0}
          >
            <HorizontalBars items={contributors.slice(0, 8)} color="#b45309" />
          </ChartCard>

          <ChartCard
            title="Coffee shop paling di-review"
            empty={shops.length === 0}
          >
            <HorizontalBars items={shops.slice(0, 8)} color="#0f766e" />
          </ChartCard>
        </div>
      </SectionBlock>
    </div>
  );
}

function PipelineMetricGrid({ pipeline, embedding }) {
  return (
    <div className="grid grid-cols-2 gap-2">
      <MetricTile
        label="Latensi tertinggi"
        value={pipeline.max_total_ms != null ? `${pipeline.max_total_ms} ms` : '—'}
        sub="1 pipeline / request"
      />
      <MetricTile
        label="Token LLM tertinggi"
        value={pipeline.max_llm_tokens != null ? pipeline.max_llm_tokens : '—'}
        sub="1 pipeline / request"
      />
      <MetricTile
        label="Coverage embed"
        value={embedding.coverage_percent != null ? `${embedding.coverage_percent}%` : '—'}
        sub={
          embedding.embedded_count != null
            ? `${embedding.embedded_count} / ${embedding.embeddable_count ?? '—'}`
            : undefined
        }
      />
      <MetricTile
        label="ANN usage"
        value={pipeline.ann_usage_rate != null ? `${pipeline.ann_usage_rate}%` : '—'}
      />
    </div>
  );
}