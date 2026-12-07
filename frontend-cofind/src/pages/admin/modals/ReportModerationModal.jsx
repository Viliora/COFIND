import React from 'react';
import AdminModal from '../../../components/admin/AdminModal';
import { FORM_CONTROL, FORM_LABEL, formatDate } from '../styles';
import { ModalActions } from '../ui';

function InfoBox({ label, children, valueClassName = 'mt-1 font-medium text-stone-800' }) {
  return (
    <div className="rounded-xl border border-stone-200/60 p-4">
      <p className="text-xs text-stone-500">{label}</p>
      <p className={valueClassName}>{children}</p>
    </div>
  );
}

/** Modal moderasi laporan review. `moderation` = hasil useReviewsAdmin. */
export default function ReportModerationModal({ moderation }) {
  const { reportForm: form, setReportForm } = moderation;
  return (
    <AdminModal
      isOpen={moderation.reportModalOpen}
      title="Moderasi Review Report"
      onClose={moderation.closeReportModal}
      maxWidth="max-w-3xl"
    >
      <form onSubmit={moderation.handleSaveReport} className="space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <InfoBox label="Coffee shop">{form.shop_name || '-'}</InfoBox>
          <InfoBox label="Pelapor">{form.reported_by_username || '-'}</InfoBox>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <InfoBox label="Alasan laporan">{form.report_reason || '-'}</InfoBox>
          <InfoBox label="Tanggal laporan">{formatDate(form.created_at)}</InfoBox>
        </div>

        <InfoBox label="Review yang dilaporkan" valueClassName="mt-1 text-sm text-stone-800 whitespace-pre-wrap">
          {form.review_text || '(Review sudah tidak tersedia)'}
        </InfoBox>

        <div>
          <label className={FORM_LABEL}>Status moderasi</label>
          <select
            value={form.status}
            onChange={(event) => setReportForm((prev) => ({ ...prev, status: event.target.value }))}
            className={FORM_CONTROL}
          >
            <option value="pending">pending</option>
            <option value="reviewed">reviewed</option>
            <option value="resolved">resolved</option>
            <option value="dismissed">dismissed</option>
          </select>
        </div>

        <ModalActions
          onCancel={moderation.closeReportModal}
          submitting={moderation.reportSubmitting}
          submitLabel="Simpan moderasi"
        />
      </form>
    </AdminModal>
  );
}
