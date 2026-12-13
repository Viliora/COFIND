import React from 'react';
import AdminStatCard from '../../../components/admin/AdminStatCard';
import AdminDashboardCharts from '../../../components/admin/AdminDashboardCharts';
import { MIN_FEEDBACK_SAMPLE } from '../../../components/admin/dashboardThresholds';
import { adminSectionElementId } from '../../../config/adminNav';
import { SectionHeader } from '../ui';

/** Tab Dashboard: kartu KPI dan grafik. */
export default function DashboardSection({ dashboard, loading, error, onRefresh }) {
  const value = (number) => (loading ? '…' : number ?? 0);
  const feedback = dashboard.charts?.recommendation_feedback;

  return (
    <>
      <SectionHeader
        title="Dashboard"
        description="Ringkasan operasional: pengguna, konten, moderasi, dan kualitas rekomendasi."
        actions={
          <button
            type="button"
            onClick={onRefresh}
            className="cursor-pointer rounded-panel bg-cofind-primary px-4 py-2 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover"
          >
            Refresh data
          </button>
        }
      />

      {error ? (
        <div className="rounded-2xl bg-red-100 dark:bg-red-900/30 px-4 py-3 text-sm text-red-700 dark:text-red-400">
          {error}
        </div>
      ) : null}

      <div
        id={adminSectionElementId('dashboard-ringkasan-metrik')}
        className="scroll-mt-28 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5"
      >
        <AdminStatCard
          label="Pengguna"
          tone="primary"
          value={value(dashboard.stats?.total_users)}
          helper="Total akun terdaftar di sistem."
        />
        <AdminStatCard
          label="Coffee shop"
          value={value(dashboard.stats?.total_coffee_shops)}
          helper="Entri katalog yang dapat dikelola admin."
        />
        <AdminStatCard
          label="Reviews"
          tone="success"
          value={value(dashboard.stats?.total_reviews)}
          helper="Kontribusi komunitas untuk pengayaan data."
        />
        <AdminStatCard
          label="Laporan pending"
          tone="warning"
          value={value(dashboard.stats?.pending_reports)}
          helper={
            (dashboard.stats?.pending_reports ?? 0) > 0
              ? 'Buka tab Reports untuk moderasi.'
              : 'Tidak ada laporan yang menunggu.'
          }
        />
        <AdminStatCard
          label="Kualitas LLM"
          tone="primary"
          value={
            loading
              ? '…'
              : feedback?.helpful_rate != null
                ? `${feedback.helpful_rate}%`
                : '—'
          }
          helper={
            (feedback?.total ?? 0) < MIN_FEEDBACK_SAMPLE
              ? `${feedback?.total ?? 0} feedback · data belum cukup (min. ${MIN_FEEDBACK_SAMPLE})`
              : `${feedback.total} feedback rekomendasi · detail di grafik`
          }
        />
      </div>

      {loading ? (
        <div className="rounded-panel border border-cofind-rule bg-cofind-surface p-8 text-center text-sm text-cofind-muted">
          Memuat grafik dashboard...
        </div>
      ) : (
        <AdminDashboardCharts
          charts={dashboard.charts}
          system={dashboard.system}
          stats={dashboard.stats}
          recentActivity={dashboard.recent_activity}
        />
      )}
    </>
  );
}
