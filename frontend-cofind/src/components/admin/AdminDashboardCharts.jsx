import React, { useMemo } from 'react';
import { adminSectionElementId } from '../../config/adminNav';
import { formatDate } from '../../pages/admin/styles';
import { MIN_FEEDBACK_SAMPLE } from './dashboardThresholds';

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

const STATUS_SEGMENTS = [
  { key: 'success', label: 'Ada rekomendasi', color: '#15803d' },
  { key: 'empty', label: 'Tanpa hasil', color: '#d97706' },
  { key: 'blocked', label: 'Ditolak (guardrail / di luar topik)', color: '#78716c' },
  { key: 'error', label: 'Error sistem', color: '#b91c1c' },
];

function formatDuration(ms) {
  if (ms == null) return '—';
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} dtk` : `${Math.round(ms)} ms`;
}

function formatNumber(value) {
  return value == null ? '—' : Number(value).toLocaleString('id-ID');
}

function formatPercent(value) {
  return value == null ? '—' : `${value}%`;
}

function toTrendPoints(rows) {
  return (rows || []).map((row) => {
    const date = String(row.date || '');
    const parts = date.split('-');
    const label = row.label || (parts.length === 3 ? `${parts[2]}/${parts[1]}` : date);
    return { date, label, count: row.count || 0 };
  });
}

function MetricList({ rows }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
      {rows.map((row) => (
        <div key={row.label} className="flex items-baseline justify-between gap-3 border-b border-cofind-rule/50 pb-1.5">
          <dt className="text-xs text-cofind-muted">{row.label}</dt>
          <dd className={`text-sm font-medium tabular-nums ${row.tone || 'text-cofind-ink'}`}>{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function SmallSampleNote({ count }) {
  return (
    <p className="mt-3 rounded-lg border border-amber-200/80 bg-amber-50/60 px-3 py-2 text-xs text-amber-800 dark:border-amber-900/50 dark:bg-amber-900/20 dark:text-amber-300">
      Data belum cukup ({count} dari minimal {MIN_FEEDBACK_SAMPLE} feedback). Persentase ini belum bisa dijadikan kesimpulan.
    </p>
  );
}

function PillDemandList({ title, items }) {
  const top = items.slice(0, 8);
  return (
    <div>
      <h5 className="mb-3 text-xs font-semibold uppercase tracking-wider text-cofind-muted">{title}</h5>
      {top.length === 0 ? (
        <p className="text-sm text-cofind-muted">Belum ada permintaan.</p>
      ) : (
        <HorizontalBars
          items={top}
          valueKey="served"
          secondaryKey="not_served"
          labelKey="label"
          color="#15803d"
          secondaryColor="#a8a29e"
        />
      )}
    </div>
  );
}

function SystemStatus({ charts, system, stats }) {
  const embedding = charts?.embedding_stats || {};
  const settings = system?.settings;
  const cache = system?.cacheHealth;
  const good = 'text-green-700 dark:text-green-400';
  const bad = 'text-red-700 dark:text-red-400';

  const llm = settings
    ? {
        value: settings.llm_available ? `Aktif · ${settings.llm_model || 'model tidak diketahui'}` : 'Tidak tersedia',
        tone: settings.llm_available ? good : bad,
      }
    : { value: 'Tidak diketahui' };
  const redis = cache
    ? { value: cache.redis_ok ? 'Terhubung' : 'Tidak terhubung', tone: cache.redis_ok ? good : bad }
    : { value: 'Tidak diketahui' };
  const warn = 'text-amber-700 dark:text-amber-400';
  const coverageRow = (label, percent, embedded) => ({
    label,
    value:
      percent != null
        ? `${formatPercent(percent)} (${formatNumber(embedded)} / ${formatNumber(embedding.embeddable_count)})`
        : '—',
    tone: percent != null && percent < 100 ? warn : undefined,
  });
  const stale = (embedding.stale_count || 0) + (embedding.sentence_stale_count || 0);

  const rows = [
    { label: 'LLM (Gemini)', ...llm },
    { label: 'Cache Redis', ...redis },
    coverageRow('Embedding per ulasan', embedding.coverage_percent, embedding.embedded_count),
    ...(embedding.sentence_chunks_enabled
      ? [
          coverageRow(
            'Embedding per kalimat (lajur dense)',
            embedding.sentence_coverage_percent,
            embedding.sentence_embedded_count,
          ),
        ]
      : []),
    {
      label: 'Embedding basi',
      value: formatNumber(stale),
      tone: stale > 0 ? warn : undefined,
    },
    { label: 'Model embedding', value: embedding.model_id || '—' },
    {
      label: 'Event aplikasi 24 jam',
      value: stats?.events_24h != null ? formatNumber(stats.events_24h) : '—',
    },
  ];

  return (
    <ChartCard
      title="Kesehatan layanan"
      description="Embedding yang hilang atau basi dibuat ulang otomatis setiap 10 menit."
    >
      <MetricList rows={rows} />
    </ChartCard>
  );
}

function PipelineOperations({ pipeline }) {
  const counts = pipeline.status_counts || {};
  const total = pipeline.runs_total || 0;
  const segments = STATUS_SEGMENTS.map((segment) => ({ ...segment, value: counts[segment.key] || 0 }));
  const metrics = [
    { label: 'Latensi rata-rata', value: formatDuration(pipeline.avg_total_ms) },
    { label: 'Latensi terlama', value: formatDuration(pipeline.max_total_ms) },
    { label: 'Token LLM rata-rata', value: formatNumber(pipeline.avg_llm_tokens) },
    { label: 'Token LLM terbanyak', value: formatNumber(pipeline.max_llm_tokens) },
    { label: 'Hybrid retrieval rata-rata', value: formatDuration(pipeline.avg_hybrid_retrieval_ms) },
    { label: 'Memakai ANN', value: formatPercent(pipeline.ann_usage_rate) },
  ];

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
      <ChartCard
        title="Hasil tiap request"
        description="Semua run dalam 14 hari terakhir, termasuk yang berhenti tanpa rekomendasi."
        empty={total === 0}
        emptyMessage="Belum ada run pipeline tercatat."
      >
        <DonutChart segments={segments} centerValue={total} centerLabel="run" />
      </ChartCard>
      <ChartCard
        title="Kecepatan dan biaya"
        description="Hanya dihitung dari run yang menghasilkan rekomendasi."
        empty={(pipeline.runs_success || 0) === 0}
        emptyMessage="Belum ada run sukses untuk dirata-ratakan."
      >
        <MetricList rows={metrics} />
      </ChartCard>
    </div>
  );
}

export default function AdminDashboardCharts({ charts, system, stats, recentActivity }) {
  const feedback = charts?.recommendation_feedback || {};
  const feedbackSegments = useMemo(
    () => [
      { key: 'helpful', label: 'Membantu', value: feedback.helpful || 0, color: '#15803d' },
      { key: 'not_helpful', label: 'Tidak membantu', value: feedback.not_helpful || 0, color: '#b91c1c' },
    ],
    [feedback.helpful, feedback.not_helpful],
  );

  const shops = (charts?.most_reviewed_shops || []).map((row) => ({
    label: row.shop_name,
    value: row.review_count || 0,
  }));

  const contributors = (charts?.top_contributors || []).map((row) => ({
    label: row.username,
    value: row.review_count || 0,
  }));

  const reviewTrend = toTrendPoints(charts?.reviews_trend);
  const reviewTrendTotal = reviewTrend.reduce((sum, point) => sum + point.count, 0);

  const preferenceBars = (charts?.feedback_by_preference || [])
    .filter((row) => !preferenceKeyHasRetiredPill(row.preferences_key))
    .map((row) => ({
      label: formatPreferenceKey(row.preferences_key),
      helpful: row.helpful || 0,
      not_helpful: row.not_helpful || 0,
    }));

  const pipeline = charts?.pipeline_telemetry || {};
  const pipelineTrend = toTrendPoints(pipeline.daily_runs);
  const pipelineActive = (pipeline.runs_total || 0) > 0;

  const pillDemand = charts?.pill_demand || {};
  const pillRuns = pillDemand.pill_runs || 0;
  const activities = recentActivity || [];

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
            {(feedback.total || 0) < MIN_FEEDBACK_SAMPLE ? <SmallSampleNote count={feedback.total || 0} /> : null}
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
        title="Permintaan pill"
        description="Pill yang paling sering dipilih pengguna dalam 14 hari terakhir. Satu run dengan beberapa pill dihitung untuk tiap pill-nya."
        sectionId="dashboard-permintaan-pill"
      >
        <ChartCard
          title="Pill paling banyak diminta"
          description="Hijau = run menghasilkan rekomendasi, abu = berakhir tanpa hasil. Angka: ada hasil / tanpa hasil."
          empty={pillRuns === 0}
          emptyMessage="Belum ada run pill tercatat. Data terkumpul sejak pencatatan hasil run aktif."
        >
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
            <PillDemandList title="Aktivitas" items={pillDemand.activities || []} />
            <PillDemandList title="Fasilitas" items={pillDemand.attributes || []} />
          </div>
          <p className="mt-4 text-xs text-cofind-muted">{pillRuns} run pill dalam {pillDemand.days || 14} hari</p>
        </ChartCard>
      </SectionBlock>

      <SectionBlock
        title="Operasional pipeline"
        description="Telemetri 14 hari terakhir dari dashboard admin."
        sectionId="dashboard-pipeline-operasional"
      >
        <div className="space-y-4">
          <ChartCard
            title="Request rekomendasi"
            description="Semua run pipeline per hari, apa pun hasilnya."
            empty={!pipelineActive}
            emptyMessage="Belum ada run pipeline tercatat."
          >
            <TrendBars points={pipelineTrend.length ? pipelineTrend : [{ date: '-', label: '—', count: 0 }]} />
            <p className="mt-3 text-xs text-cofind-muted">{pipeline.runs_total || 0} run</p>
          </ChartCard>
          <PipelineOperations pipeline={pipeline} />
        </div>
      </SectionBlock>

      <SectionBlock
        title="Kontribusi komunitas"
        description="Review, kontributor, dan aktivitas terbaru."
        sectionId="dashboard-kontribusi-komunitas"
      >
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <ChartCard
            title="Review per hari"
            description="Cofind + Google, menurut tanggal terbit review."
            empty={reviewTrendTotal === 0}
            emptyMessage="Belum ada review dalam 14 hari terakhir."
          >
            <TrendBars points={reviewTrend} />
            <p className="mt-3 text-xs text-cofind-muted">{reviewTrendTotal} review</p>
          </ChartCard>
          <ChartCard title="Kontributor teratas" description="Jumlah review per user (admin tidak dihitung)." empty={contributors.length === 0}>
            <HorizontalBars items={contributors} color="#7c3aed" />
          </ChartCard>
          <ChartCard title="Coffee shop paling di-review" empty={shops.length === 0}>
            <HorizontalBars items={shops.slice(0, 8)} color="#0f766e" />
          </ChartCard>
          <ChartCard
            title="Aktivitas terbaru"
            description="Review dan laporan paling baru."
            empty={activities.length === 0}
            emptyMessage="Belum ada aktivitas."
          >
            <ul className="space-y-3">
              {activities.map((item, index) => (
                <li key={`${item.type}-${item.created_at}-${index}`} className="border-b border-cofind-rule/50 pb-2 last:border-0">
                  <p className="text-sm text-cofind-ink">{item.title}</p>
                  <p className="text-xs text-cofind-muted">
                    {item.description}
                    {item.created_at ? ` · ${formatDate(item.created_at)}` : ''}
                  </p>
                </li>
              ))}
            </ul>
          </ChartCard>
        </div>
      </SectionBlock>

      <SectionBlock
        title="Status sistem"
        description="Apakah layanan pendukung rekomendasi berjalan."
        sectionId="dashboard-status-sistem"
      >
        <SystemStatus charts={charts} system={system} stats={stats} />
      </SectionBlock>
    </div>
  );
}
