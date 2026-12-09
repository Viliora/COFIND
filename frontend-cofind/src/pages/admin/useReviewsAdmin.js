import { useCallback, useEffect, useState } from 'react';
import { adminService } from '../../services/adminService';
import { useAdminList } from './useAdminList';

const EMPTY_REPORT_FORM = {
  id: null,
  review_id: null,
  report_reason: '',
  report_text: '',
  status: 'pending',
  admin_notes: '',
  reported_by_username: '',
  review_text: '',
  shop_name: '',
  created_at: '',
};

const fetchReviews = (page = 1, search = '', placeId = '') =>
  adminService.getReviews({ page, per_page: 8, search, place_id: placeId });

const fetchReviewReports = (page = 1, search = '', status = '') =>
  adminService.getReviewReports({ page, per_page: 8, search, status });

const GENERIC_ERROR = 'Terjadi kesalahan. Silakan coba lagi.';

function reportFormFromRecord(report) {
  return {
    id: report.id,
    review_id: report.review_id,
    report_reason: report.report_reason || '',
    report_text: report.report_text || '',
    status: report.status || 'pending',
    admin_notes: report.admin_notes || '',
    reported_by_username: report.reported_by_username || '',
    review_text: report.review_text || '',
    shop_name: report.shop_name || '',
    created_at: report.created_at || '',
  };
}

/**
 * Tab Reviews dan Reports: daftar review (filter toko), daftar laporan (filter status),
 * modal moderasi laporan, dan hapus review (dipakai kedua tab).
 */
export function useReviewsAdmin({ isAdmin, activeSection, showFeedback, loadDashboard }) {
  const reviews = useAdminList(fetchReviews);
  const [reviewsSearch, setReviewsSearch] = useState('');
  const [shopFilter, setShopFilter] = useState('');
  const [shopOptions, setShopOptions] = useState([]);

  const reports = useAdminList(fetchReviewReports);
  const [reportsSearch, setReportsSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const [reportModalOpen, setReportModalOpen] = useState(false);
  const [reportSubmitting, setReportSubmitting] = useState(false);
  const [reportForm, setReportForm] = useState(EMPTY_REPORT_FORM);

  const loadShopOptions = useCallback(async () => {
    try {
      const result = await adminService.getShops({
        page: 1,
        per_page: 100,
      });
      setShopOptions(result.items || []);
    } catch {
      setShopOptions([]);
    }
  }, []);

  const loadReviews = reviews.load;
  useEffect(() => {
    if (!isAdmin || activeSection !== 'reviews') return;
    loadReviews(1, reviewsSearch, shopFilter);
    loadShopOptions();
  }, [isAdmin, activeSection, reviewsSearch, shopFilter, loadReviews, loadShopOptions]);

  const loadReports = reports.load;
  useEffect(() => {
    if (!isAdmin || activeSection !== 'reports') return;
    loadReports(1, reportsSearch, statusFilter);
  }, [isAdmin, activeSection, reportsSearch, statusFilter, loadReports]);

  const handleDeleteReview = async (reviewId, context = '') => {
    if (!reviewId) {
      showFeedback('error', 'Review terkait sudah tidak ada.');
      return;
    }
    if (!window.confirm(`Hapus review${context ? ` ${context}` : ''}?

Laporan terkait review ini juga akan dihapus. Tindakan ini tidak dapat dibatalkan.`)) return;
    try {
      await adminService.deleteReview(reviewId);
      showFeedback('success', 'Review berhasil dihapus.');
      await Promise.all([
        reviews.load(reviews.pagination?.page || 1, reviewsSearch, shopFilter),
        reports.load(reports.pagination?.page || 1, reportsSearch, statusFilter),
        loadDashboard(),
      ]);
    } catch (error) {
      showFeedback('error', error?.message || GENERIC_ERROR);
    }
  };

  const openReportModal = (report) => {
    setReportForm(reportFormFromRecord(report));
    setReportModalOpen(true);
  };

  const closeReportModal = () => {
    setReportModalOpen(false);
    setReportForm(EMPTY_REPORT_FORM);
  };

  const handleSaveReport = async (event) => {
    event.preventDefault();
    setReportSubmitting(true);
    try {
      await adminService.updateReviewReport(reportForm.id, {
        status: reportForm.status,
        admin_notes: reportForm.admin_notes,
      });
      showFeedback('success', 'Review report berhasil diperbarui.');
      closeReportModal();
      await Promise.all([
        reports.load(reports.pagination?.page || 1, reportsSearch, statusFilter),
        loadDashboard(),
      ]);
    } catch (error) {
      showFeedback('error', error?.message || GENERIC_ERROR);
    } finally {
      setReportSubmitting(false);
    }
  };

  return {
    reviews,
    reviewsSearch,
    setReviewsSearch,
    shopFilter,
    setShopFilter,
    shopOptions,
    reports,
    reportsSearch,
    setReportsSearch,
    statusFilter,
    setStatusFilter,
    reportModalOpen,
    reportForm,
    setReportForm,
    reportSubmitting,
    handleDeleteReview,
    openReportModal,
    closeReportModal,
    handleSaveReport,
  };
}
