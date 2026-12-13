import React from 'react';
import AdminTable from '../../../components/admin/AdminTable';
import { adminSectionElementId } from '../../../config/adminNav';
import { formatDate } from '../styles';
import { SectionHeader, Toolbar } from '../ui';

const REPORT_STATUS_BADGE = {
  resolved:
    'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 border border-green-200 dark:border-green-800/60',
  dismissed:
    'bg-slate-100 dark:bg-slate-700/70 text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-600/70',
  reviewed:
    'bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800/60',
  pending:
    'bg-amber-100 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400 border border-amber-200 dark:border-amber-800/60',
};

function reportColumns({ openReportModal, handleDeleteReview }) {
  return [
    {
      key: 'report',
      label: 'Report',
      render: (row) => (
        <div className="space-y-1">
          <p className="font-semibold text-stone-800">{row.report_reason || 'Tanpa alasan'}</p>
          <p className="text-xs text-stone-500">
            {row.shop_name || row.place_id || 'Coffee Shop'} • pelapor {row.reported_by_username || 'User'}
          </p>
          <p className="text-xs line-clamp-3">{row.report_text || '(Tanpa detail laporan)'}</p>
        </div>
      ),
    },
    {
      key: 'review_text',
      label: 'Review Terkait',
      render: (row) => (
        <div className="space-y-1">
          {row.review_deleted ? (
            <span className="inline-flex rounded-full border border-stone-200 bg-stone-100 px-2 py-0.5 text-[11px] font-medium text-stone-600 dark:border-stone-700 dark:bg-stone-800 dark:text-stone-300">
              Review sudah dihapus
            </span>
          ) : null}
          <p className="text-xs line-clamp-3">{row.review_text || '(Review sudah tidak ada)'}</p>
          <p className="text-xs text-stone-500">{formatDate(row.created_at)}</p>
        </div>
      ),
    },
    {
      key: 'status',
      label: 'Status',
      render: (row) => (
        <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${
          Object.hasOwn(REPORT_STATUS_BADGE, row.status)
            ? REPORT_STATUS_BADGE[row.status]
            : REPORT_STATUS_BADGE.pending
        }`}>
          {row.status || 'pending'}
        </span>
      ),
    },
    {
      key: 'actions',
      label: 'Aksi',
      render: (row) => (
        <div className="flex flex-col items-stretch gap-2">
          <button
            type="button"
            onClick={() => openReportModal(row)}
            className="inline-flex h-8 min-w-[5.75rem] cursor-pointer items-center justify-center rounded-control bg-cofind-primary px-3 text-xs font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover"
          >
            Moderasi
          </button>
          <button
            type="button"
            disabled={!row.review_id}
            onClick={() => handleDeleteReview(row.review_id, `di "${row.shop_name || row.place_id || 'coffee shop'}"`)}
            className="inline-flex h-8 min-w-[5.75rem] cursor-pointer items-center justify-center rounded-control bg-red-600 px-3 text-xs font-medium text-white transition-colors duration-200 hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Hapus
          </button>
        </div>
      ),
    },
  ];
}

/** Tab Reports: moderasi laporan review. `moderation` = hasil useReviewsAdmin. */
export default function ReportsSection({ moderation }) {
  const { reports } = moderation;
  return (
    <div
      id={adminSectionElementId('reports-moderasi')}
      className="scroll-mt-28 space-y-6"
    >
      <SectionHeader title="Review Reports" description="Moderasi laporan review: cek alasan, review terkait, dan beri status tindak lanjut." />
      <Toolbar
        search={moderation.reportsSearch}
        onSearchChange={moderation.setReportsSearch}
        filters={
          <select
            value={moderation.statusFilter}
            onChange={(event) => moderation.setStatusFilter(event.target.value)}
            className="rounded-control border border-cofind-rule bg-cofind-paper px-3 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
          >
            <option value="">Semua status</option>
            <option value="pending">pending</option>
            <option value="reviewed">reviewed</option>
            <option value="resolved">resolved</option>
            <option value="dismissed">dismissed</option>
          </select>
        }
      />
      <AdminTable
        columns={reportColumns(moderation)}
        rows={reports.items}
        loading={reports.loading}
        error={reports.error}
        pagination={reports.pagination}
        onPageChange={(p) => reports.load(p, moderation.reportsSearch, moderation.statusFilter)}
        emptyMessage="Belum ada review report."
      />
    </div>
  );
}
