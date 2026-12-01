import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/authContext';
import { adminService } from '../services/adminService';
import AdminSidebar from '../components/admin/AdminSidebar';
import AdminTopbar from '../components/admin/AdminTopbar';
import AdminStatCard from '../components/admin/AdminStatCard';
import AdminTable from '../components/admin/AdminTable';
import FacilityEditor from '../components/admin/FacilityEditor';
import AdminModal from '../components/admin/AdminModal';
import CoordinatePickerMap from '../components/admin/CoordinatePickerMap';
import AdminDashboardCharts from '../components/admin/AdminDashboardCharts';
import {
  DEFAULT_SHOP_FORM,
  OPENING_TIME_OPTIONS,
  WEEKDAYS,
  formatOpeningHoursDisplay,
  shopFormFromRecord,
  shopPayloadFromForm,
} from '../utils/adminCoffeeShop';
import { ADMIN_NAV_ITEMS, adminSectionElementId } from '../config/adminNav';

const DEFAULT_USER_FORM = {
  id: null,
  email: '',
  username: '',
  password: '',
  password_confirm: '',
  full_name: '',
  phone: '',
  bio: '',
  is_admin: false,
  is_active: true,
};

function formatDate(value) {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString('id-ID', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

function SectionHeader({ title, description, actions }) {
  return (
    <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
      <div>
        <h3 className="font-display text-2xl font-bold text-cofind-ink">{title}</h3>
        <p className="mt-1 text-sm text-cofind-muted">{description}</p>
      </div>
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </div>
  );
}

function FieldLabel({ children, required = false, optional = false, hint, className = 'mb-1' }) {
  return (
    <label className={`block text-sm font-medium text-stone-700 ${className}`}>
      {children}
      {required ? (
        <span className="ml-1 text-red-600 dark:text-red-400" aria-hidden="true">*</span>
      ) : null}
      {required ? <span className="sr-only"> (wajib diisi)</span> : null}
      {optional ? <span className="ml-1.5 text-xs font-normal text-cofind-muted">(opsional)</span> : null}
      {hint ? <span className="ml-1.5 text-xs font-normal text-cofind-muted">{hint}</span> : null}
    </label>
  );
}

const BTN_BASE =
  'inline-flex min-h-[36px] cursor-pointer items-center justify-center whitespace-nowrap rounded-control px-3 text-xs font-medium transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-50';
const BTN_PRIMARY = `${BTN_BASE} bg-cofind-primary text-cofind-on-primary hover:bg-cofind-primary-hover`;
const BTN_OUTLINE = `${BTN_BASE} border border-cofind-rule bg-cofind-surface text-cofind-ink hover:border-cofind-primary hover:bg-cofind-paper`;
const BTN_DANGER = `${BTN_BASE} border border-red-200 bg-cofind-surface text-red-700 hover:border-red-600 hover:bg-red-50 dark:border-red-800/60 dark:text-red-400 dark:hover:bg-red-900/20`;

const CHIP_TONES = {
  neutral: 'border-cofind-rule bg-cofind-paper text-cofind-muted',
  accent: 'border-cofind-primary bg-cofind-paper text-cofind-primary',
  positive:
    'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/60 dark:bg-emerald-900/20 dark:text-emerald-300',
  warning:
    'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800/60 dark:bg-amber-900/20 dark:text-amber-300',
};

function StatusChip({ tone = 'neutral', children }) {
  return (
    <span
      className={`inline-flex items-center rounded-control border px-2 py-0.5 text-xs font-medium ${CHIP_TONES[tone]}`}
    >
      {children}
    </span>
  );
}

function Toolbar({ search, onSearchChange, filters, placeholder = 'Cari data...', summary }) {
  return (
    <div className="flex flex-col gap-3 rounded-panel border border-cofind-rule bg-cofind-surface p-3 shadow-cofind-sm lg:flex-row lg:items-center lg:justify-between">
      <div className="relative w-full lg:max-w-md">
        <svg
          viewBox="0 0 20 20"
          className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-cofind-muted"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          aria-hidden="true"
        >
          <circle cx="9" cy="9" r="5.5" />
          <path d="M13.5 13.5L17 17" />
        </svg>
        <input
          type="search"
          aria-label={placeholder}
          value={search}
          onChange={(event) => onSearchChange(event.target.value)}
          placeholder={placeholder}
          className="min-h-[44px] w-full cursor-text rounded-control border border-cofind-rule bg-cofind-paper py-2.5 pl-10 pr-10 text-sm text-cofind-ink transition-colors duration-200 hover:border-cofind-secondary focus:border-cofind-secondary focus:bg-cofind-surface focus:outline-none focus:ring-2 focus:ring-cofind-secondary [&::-webkit-search-cancel-button]:appearance-none"
        />
        {search ? (
          <button
            type="button"
            aria-label="Hapus pencarian"
            onClick={() => onSearchChange('')}
            className="absolute right-1.5 top-1/2 flex h-8 w-8 -translate-y-1/2 cursor-pointer items-center justify-center rounded-control text-cofind-muted transition-colors duration-200 hover:bg-cofind-rule hover:text-cofind-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary"
          >
            <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" />
            </svg>
          </button>
        ) : null}
      </div>
      {filters || summary ? (
        <div className="flex flex-wrap items-center gap-3 lg:justify-end">
          {summary ? (
            <p className="text-sm tabular-nums text-cofind-muted" aria-live="polite">
              {summary}
            </p>
          ) : null}
          {filters}
        </div>
      ) : null}
    </div>
  );
}

function FilterSelect({ value, onChange, children, label, ariaLabel }) {
  return (
    <label className="flex min-w-[220px] max-w-full flex-col gap-1 sm:min-w-[260px]">
      {label ? (
        <span className="text-[11px] font-medium uppercase tracking-wide text-cofind-muted">
          {label}
        </span>
      ) : null}
      <span className="relative block">
        <select
          value={value}
          onChange={onChange}
          aria-label={ariaLabel || label}
          className="w-full cursor-pointer appearance-none rounded-control border border-cofind-rule bg-cofind-surface px-3.5 py-2.5 pr-10 text-sm text-cofind-ink shadow-cofind-sm transition-colors duration-200 hover:border-cofind-secondary hover:bg-cofind-paper focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
        >
          {children}
        </select>
        <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-stone-400">
          <svg className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
            <path
              fillRule="evenodd"
              d="M5.23 7.21a.75.75 0 011.06.02L10 11.17l3.71-3.94a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z"
              clipRule="evenodd"
            />
          </svg>
        </span>
      </span>
    </label>
  );
}

export default function Admin() {
  const navigate = useNavigate();
  const { profile, isAdmin, signOut } = useAuth();

  const [activeSection, setActiveSection] = useState('dashboard');
  const [feedback, setFeedback] = useState(null);

  const [dashboard, setDashboard] = useState({ stats: null, recent_activity: [], charts: null });
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const [dashboardError, setDashboardError] = useState('');

  const [users, setUsers] = useState([]);
  const [usersPagination, setUsersPagination] = useState(null);
  const [usersSearch, setUsersSearch] = useState('');
  const [userRoleFilter, setUserRoleFilter] = useState('');
  const [usersLoading, setUsersLoading] = useState(false);
  const [usersError, setUsersError] = useState('');

  const [shops, setShops] = useState([]);
  const [shopsPagination, setShopsPagination] = useState(null);
  const [shopsSearch, setShopsSearch] = useState('');
  const [shopsProsConsMissingOnly, setShopsProsConsMissingOnly] = useState(false);
  const [prosConsRefreshingId, setProsConsRefreshingId] = useState(null);
  const [shopsLoading, setShopsLoading] = useState(false);
  const [shopsError, setShopsError] = useState('');

  const [reviews, setReviews] = useState([]);
  const [reviewsPagination, setReviewsPagination] = useState(null);
  const [reviewsSearch, setReviewsSearch] = useState('');
  const [reviewShopFilter, setReviewShopFilter] = useState('');
  const [reviewShopOptions, setReviewShopOptions] = useState([]);
  const [reviewsLoading, setReviewsLoading] = useState(false);
  const [reviewsError, setReviewsError] = useState('');

  const [reviewReports, setReviewReports] = useState([]);
  const [reviewReportsPagination, setReviewReportsPagination] = useState(null);
  const [reviewReportsSearch, setReviewReportsSearch] = useState('');
  const [reviewReportsStatusFilter, setReviewReportsStatusFilter] = useState('');
  const [reviewReportsLoading, setReviewReportsLoading] = useState(false);
  const [reviewReportsError, setReviewReportsError] = useState('');

  const [userModalOpen, setUserModalOpen] = useState(false);
  const [userModalMode, setUserModalMode] = useState('edit');
  const [userForm, setUserForm] = useState(DEFAULT_USER_FORM);
  const [userSubmitting, setUserSubmitting] = useState(false);

  const [shopModalOpen, setShopModalOpen] = useState(false);
  const [shopModalMode, setShopModalMode] = useState('create');
  const [shopForm, setShopForm] = useState(DEFAULT_SHOP_FORM);
  const [shopSubmitting, setShopSubmitting] = useState(false);

  const [facilityEditorOpen, setFacilityEditorOpen] = useState(false);
  const [facilityEditorShop, setFacilityEditorShop] = useState(null);
  const [facilityEntry, setFacilityEntry] = useState(null);
  const [facilityEditorLoading, setFacilityEditorLoading] = useState(false);
  const [facilityEditorSubmitting, setFacilityEditorSubmitting] = useState(false);

  const [reportModalOpen, setReportModalOpen] = useState(false);
  const [reportSubmitting, setReportSubmitting] = useState(false);
  const activeSectionMeta = useMemo(
    () => ADMIN_NAV_ITEMS.find((item) => item.id === activeSection),
    [activeSection],
  );

  const adminScrollSectionRef = useRef(null);

  const handleAdminSearchNavigate = useCallback(({ tabId, sectionId }) => {
    if (!tabId) return;
    setActiveSection(tabId);
    adminScrollSectionRef.current = sectionId || null;
  }, []);

  useEffect(() => {
    const sectionId = adminScrollSectionRef.current;
    if (!sectionId) return undefined;

    let cancelled = false;
    let attempts = 0;

    const tryScroll = () => {
      if (cancelled) return;
      const el = document.getElementById(adminSectionElementId(sectionId));
      if (el) {
        adminScrollSectionRef.current = null;
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        el.classList.add('outline', 'outline-2', 'outline-offset-2', 'outline-cofind-secondary/50');
        window.setTimeout(() => {
          el.classList.remove('outline', 'outline-2', 'outline-offset-2', 'outline-cofind-secondary/50');
        }, 2200);
        return;
      }
      attempts += 1;
      if (attempts < 12) {
        window.setTimeout(tryScroll, 100);
      } else {
        adminScrollSectionRef.current = null;
      }
    };

    window.setTimeout(tryScroll, 50);
    return () => {
      cancelled = true;
    };
  }, [activeSection, dashboardLoading]);

  const [reportForm, setReportForm] = useState({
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
  });

  useEffect(() => {
    document.title = 'Admin - Cofind';
    return () => {
      document.title = 'Cofind';
    };
  }, []);

  useEffect(() => {
    const { body, documentElement } = document;
    const hadDarkClass = documentElement.classList.contains('dark');
    const previousHtmlBackground = documentElement.style.backgroundColor;
    const previousBodyBackground = body.style.backgroundColor;
    const previousBodyColor = body.style.color;
    const previousColorScheme = documentElement.style.colorScheme;

    documentElement.classList.remove('dark');
    documentElement.style.backgroundColor = '#f8fafc';
    documentElement.style.colorScheme = 'light';
    body.style.backgroundColor = '#f8fafc';
    body.style.color = '#111827';

    return () => {
      if (hadDarkClass) {
        documentElement.classList.add('dark');
      }
      documentElement.style.backgroundColor = previousHtmlBackground;
      documentElement.style.colorScheme = previousColorScheme;
      body.style.backgroundColor = previousBodyBackground;
      body.style.color = previousBodyColor;
    };
  }, []);

  const showFeedback = useCallback((type, message) => {
    setFeedback({ type, message });
    window.clearTimeout(window.__cofindAdminToast);
    window.__cofindAdminToast = window.setTimeout(() => {
      setFeedback(null);
    }, type === 'error' ? 8000 : 4000);
  }, []);

  const handleLogout = useCallback(async () => {
    await signOut();
    navigate('/login', { replace: true });
  }, [navigate, signOut]);

  const loadDashboard = useCallback(async () => {
    setDashboardLoading(true);
    setDashboardError('');
    try {
      const result = await adminService.getDashboard();
      setDashboard({
        stats: result.stats || null,
        recent_activity: result.recent_activity || [],
        charts: result.charts || null,
      });
    } catch (error) {
      setDashboardError(error.message);
    } finally {
      setDashboardLoading(false);
    }
  }, []);

  const loadUsers = useCallback(async (page = 1, search = '', role = '') => {
    setUsersLoading(true);
    setUsersError('');
    try {
      const result = await adminService.getUsers({ page, per_page: 8, search, role });
      setUsers(result.items || []);
      setUsersPagination(result.pagination || null);
    } catch (error) {
      setUsersError(error.message);
    } finally {
      setUsersLoading(false);
    }
  }, []);

  const loadShops = useCallback(async (page = 1, search = '', missingProsConsOnly = false, { silent = false } = {}) => {
    if (!silent) {
      setShopsLoading(true);
      setShopsError('');
    }
    try {
      const params = { page, per_page: 8, search };
      if (missingProsConsOnly) {
        params.pros_cons = 'missing';
      }
      const result = await adminService.getShops(params);
      setShops(result.items || []);
      setShopsPagination(result.pagination || null);
    } catch (error) {
      if (!silent) setShopsError(error.message);
    } finally {
      if (!silent) setShopsLoading(false);
    }
  }, []);

  const loadReviews = useCallback(async (page = 1, search = '', placeId = '') => {
    setReviewsLoading(true);
    setReviewsError('');
    try {
      const result = await adminService.getReviews({ page, per_page: 8, search, place_id: placeId });
      setReviews(result.items || []);
      setReviewsPagination(result.pagination || null);
    } catch (error) {
      setReviewsError(error.message);
    } finally {
      setReviewsLoading(false);
    }
  }, []);

  const loadReviewShopOptions = useCallback(async () => {
    try {
      const result = await adminService.getShops({
        page: 1,
        per_page: 100,
      });
      setReviewShopOptions(result.items || []);
    } catch {
      setReviewShopOptions([]);
    }
  }, []);

  const loadReviewReports = useCallback(async (page = 1, search = '', status = '') => {
    setReviewReportsLoading(true);
    setReviewReportsError('');
    try {
      const result = await adminService.getReviewReports({ page, per_page: 8, search, status });
      setReviewReports(result.items || []);
      setReviewReportsPagination(result.pagination || null);
    } catch (error) {
      setReviewReportsError(error.message);
    } finally {
      setReviewReportsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isAdmin) return;
    loadDashboard();
  }, [isAdmin, loadDashboard]);

  useEffect(() => {
    if (!isAdmin || activeSection !== 'users') return;
    loadUsers(1, usersSearch, userRoleFilter);
  }, [isAdmin, activeSection, usersSearch, userRoleFilter, loadUsers]);

  useEffect(() => {
    if (!isAdmin || activeSection !== 'facilities') return;
    loadShops(1, shopsSearch, shopsProsConsMissingOnly);
  }, [isAdmin, activeSection, shopsSearch, shopsProsConsMissingOnly, loadShops]);

  useEffect(() => {
    if (!isAdmin || activeSection !== 'reviews') return;
    loadReviews(1, reviewsSearch, reviewShopFilter);
    loadReviewShopOptions();
  }, [isAdmin, activeSection, reviewsSearch, reviewShopFilter, loadReviews, loadReviewShopOptions]);

  useEffect(() => {
    if (!isAdmin || activeSection !== 'reports') return;
    loadReviewReports(1, reviewReportsSearch, reviewReportsStatusFilter);
  }, [isAdmin, activeSection, reviewReportsSearch, reviewReportsStatusFilter, loadReviewReports]);

  const openUserCreateModal = () => {
    setUserModalMode('create');
    setUserForm(DEFAULT_USER_FORM);
    setUserModalOpen(true);
  };

  const openUserModal = (user) => {
    setUserModalMode('edit');
    setUserForm({
      id: user.id,
      email: user.email || '',
      username: user.username || '',
      password: '',
      password_confirm: '',
      full_name: user.full_name || '',
      phone: user.phone || '',
      bio: user.bio || '',
      is_admin: !!user.is_admin,
      is_active: !!user.is_active,
    });
    setUserModalOpen(true);
  };

  const closeUserModal = () => {
    setUserForm(DEFAULT_USER_FORM);
    setUserModalOpen(false);
  };

  const handleUserSubmit = async (event) => {
    event.preventDefault();
    setUserSubmitting(true);
    try {
      if (userModalMode === 'create') {
        const username = (userForm.username || '').trim();
        const emailSlug = username.replace(/[^a-zA-Z0-9._-]/g, '').toLowerCase() || 'user';
        await adminService.createUser({
          username,
          email: `${emailSlug}.${Date.now()}@cofind.local`,
          password: userForm.password,
          full_name: userForm.full_name,
          is_admin: userForm.is_admin,
        });
        showFeedback('success', 'User baru berhasil dibuat.');
      } else {
        const password = (userForm.password || '').trim();
        const passwordConfirm = (userForm.password_confirm || '').trim();
        if (password || passwordConfirm) {
          if (password.length < 6) {
            throw new Error('Password baru minimal 6 karakter.');
          }
          if (password !== passwordConfirm) {
            throw new Error('Konfirmasi password tidak sama.');
          }
        }
        const payload = {
          username: userForm.username,
          full_name: userForm.full_name,
          is_admin: userForm.is_admin,
          is_active: userForm.is_active,
        };
        if (password) {
          payload.password = password;
        }
        await adminService.updateUser(userForm.id, payload);
        showFeedback(
          'success',
          password ? 'User dan password berhasil diperbarui.' : 'User berhasil diperbarui.',
        );
      }
      closeUserModal();
      await Promise.all([loadUsers(usersPagination?.page || 1), loadDashboard()]);
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    } finally {
      setUserSubmitting(false);
    }
  };

  const handleDeleteUser = async (userId, username) => {
    if (!window.confirm(`Hapus user "${username}"?

Semua data terkait (review, favorit, sesi) akan ikut dihapus. Tindakan ini tidak dapat dibatalkan.`)) return;
    try {
      await adminService.deleteUser(userId);
      showFeedback('success', `User "${username}" berhasil dihapus.`);
      await Promise.all([loadUsers(usersPagination?.page || 1), loadDashboard()]);
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    }
  };

  const openShopCreateModal = () => {
    setShopModalMode('create');
    setShopForm(DEFAULT_SHOP_FORM);
    setShopModalOpen(true);
  };

  const openShopEditModal = (shop) => {
    setShopModalMode('edit');
    setShopForm(shopFormFromRecord(shop));
    setShopModalOpen(true);
  };

  const closeShopModal = () => {
    setShopForm(DEFAULT_SHOP_FORM);
    setShopModalOpen(false);
  };

  const openFacilityEditor = async (shop) => {
    setFacilityEditorOpen(true);
    setFacilityEditorShop(shop);
    setFacilityEntry(null);
    setFacilityEditorLoading(true);
    try {
      const result = await adminService.getFacilityEntry(shop.place_id);
      setFacilityEntry(result.item || {});
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
      setFacilityEditorOpen(false);
    } finally {
      setFacilityEditorLoading(false);
    }
  };

  const closeFacilityEditor = () => {
    setFacilityEditorOpen(false);
    setFacilityEditorShop(null);
    setFacilityEntry(null);
  };

  const handleShopSubmit = async (event) => {
    event.preventDefault();
    setShopSubmitting(true);
    try {
      const payload = shopPayloadFromForm(shopForm, shopModalMode);

      if (shopModalMode === 'create') {
        await adminService.createShop(payload);
        showFeedback('success', 'Coffee shop berhasil ditambahkan.');
      } else {
        await adminService.updateShop(shopForm.place_id, payload);
        showFeedback('success', 'Coffee shop berhasil diperbarui.');
      }
      closeShopModal();
      await Promise.all([loadShops(shopsPagination?.page || 1), loadDashboard()]);
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    } finally {
      setShopSubmitting(false);
    }
  };

  const handleDeleteShop = async (placeId, name) => {
    if (!window.confirm(`Hapus coffee shop "${name}"?

Data review dan fasilitas terkait juga akan dihapus. Tindakan ini tidak dapat dibatalkan.`)) return;
    try {
      await adminService.deleteShop(placeId);
      showFeedback('success', 'Coffee shop berhasil dihapus.');
      await Promise.all([loadShops(shopsPagination?.page || 1), loadDashboard()]);
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    }
  };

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
        loadReviews(reviewsPagination?.page || 1),
        loadReviewReports(reviewReportsPagination?.page || 1, reviewReportsSearch, reviewReportsStatusFilter),
        loadDashboard(),
      ]);
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    }
  };

  const handleRefreshShopProsCons = async (row) => {
    if (!row?.place_id) return;
    setProsConsRefreshingId(row.place_id);
    try {
      const data = await adminService.refreshShopProsCons(row.place_id);
      if (data?.status === 'skipped') {
        showFeedback('error', data.message || 'Generate pros/cons dilewati.');
      } else {
        showFeedback('success', data.message || 'Pros & cons diperbarui.');
      }
      await loadShops(
        shopsPagination?.page || 1,
        shopsSearch,
        shopsProsConsMissingOnly,
        { silent: true },
      );
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    } finally {
      setProsConsRefreshingId(null);
    }
  };

  const handleSaveFacilityEditor = async (entry) => {
    if (!facilityEditorShop?.place_id) return;
    setFacilityEditorSubmitting(true);
    try {
      await adminService.updateFacilityEntry(facilityEditorShop.place_id, { item: entry });
      showFeedback('success', 'Fasilitas berhasil diperbarui.');
      closeFacilityEditor();
      await loadShops(
        shopsPagination?.page || 1,
        shopsSearch,
        shopsProsConsMissingOnly,
        { silent: true },
      );
    } catch (error) {
      showFeedback('error', error.message || 'Gagal menyimpan fasilitas.');
    } finally {
      setFacilityEditorSubmitting(false);
    }
  };

  const openReportModal = (report) => {
    setReportForm({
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
    });
    setReportModalOpen(true);
  };

  const closeReportModal = () => {
    setReportModalOpen(false);
    setReportForm({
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
    });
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
      await Promise.all([loadReviewReports(reviewReportsPagination?.page || 1), loadDashboard()]);
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    } finally {
      setReportSubmitting(false);
    }
  };

  const userColumns = [
    {
      key: 'identity',
      label: 'User',
      render: (row) => {
        const displayName = row.full_name || row.username || '?';
        return (
          <div className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-cofind-primary text-sm font-semibold text-cofind-on-primary"
            >
              {displayName.trim().charAt(0).toUpperCase()}
            </span>
            <div className="min-w-0">
              <p className="truncate font-semibold text-cofind-ink">{displayName}</p>
              <p className="truncate text-xs text-cofind-muted">
                @{row.username} · {row.email}
              </p>
            </div>
          </div>
        );
      },
    },
    {
      key: 'role',
      label: 'Role',
      render: (row) => (
        <StatusChip tone={row.is_admin ? 'accent' : 'neutral'}>
          {row.is_admin ? 'Admin' : 'User'}
        </StatusChip>
      ),
    },
    {
      key: 'actions',
      label: 'Aksi',
      render: (row) => (
        <div className="flex gap-1.5">
          <button type="button" onClick={() => openUserModal(row)} className={BTN_PRIMARY}>
            Edit
          </button>
          <button
            type="button"
            onClick={() => handleDeleteUser(row.id, row.username)}
            className={BTN_DANGER}
          >
            Hapus
          </button>
        </div>
      ),
    },
  ];

  const shopColumns = [
    {
      key: 'name',
      label: 'Nama & Alamat',
      render: (row) => {
        const hasCoords = row.latitude != null && row.longitude != null;
        return (
          <div className="max-w-sm space-y-1">
            <p className="font-semibold text-cofind-ink">{row.name}</p>
            <p className="line-clamp-2 text-sm text-cofind-muted">{row.address}</p>
            <p className="text-xs tabular-nums text-cofind-muted">
              {hasCoords ? (
                `${row.latitude}, ${row.longitude}`
              ) : (
                <span className="text-amber-700 dark:text-amber-400">Koordinat belum diisi</span>
              )}
            </p>
          </div>
        );
      },
    },
    {
      key: 'facilities',
      label: 'Data Fasilitas',
      render: (row) => (
        <div className="max-w-[16rem] space-y-1.5">
          {row.has_facilities ? (
            <StatusChip tone="positive">{row.facility_count} fasilitas</StatusChip>
          ) : (
            <StatusChip tone="warning">Belum ada data</StatusChip>
          )}
          {row.facilities_text ? (
            <p className="line-clamp-2 text-xs text-cofind-muted">{row.facilities_text}</p>
          ) : null}
        </div>
      ),
    },
    {
      key: 'google_meta',
      label: 'Telepon & Sinkron Google',
      render: (row) => (
        <div className="space-y-1.5 text-xs">
          <p className="tabular-nums text-cofind-ink">{row.phone || '—'}</p>
          {row.has_google_snapshot && row.google_places_fetched_at ? (
            <p className="text-cofind-muted">{formatDate(row.google_places_fetched_at)}</p>
          ) : null}
        </div>
      ),
    },
    {
      key: 'rating',
      label: 'Rating Google',
      render: (row) => (
        <div className="whitespace-nowrap">
          <p className="tabular-nums text-cofind-ink">
            <span className="font-semibold">{row.rating || 0}</span>
            <span className="text-cofind-muted"> / 5</span>
          </p>
          <p className="text-xs tabular-nums text-cofind-muted">{row.total_reviews || 0} ulasan Google</p>
        </div>
      ),
    },
    {
      key: 'pros_cons',
      label: 'Kelebihan & Kekurangan',
      render: (row) => (
        <div className="space-y-2">
          {row.pros_cons_has_data ? (
            <div className="space-y-1">
              <StatusChip tone="positive">
                {row.pros_cons_pro_count || 0} pro · {row.pros_cons_con_count || 0} con
              </StatusChip>
              <p className="text-xs text-cofind-muted">
                {row.pros_cons_last_generated_at ? formatDate(row.pros_cons_last_generated_at) : '—'}
              </p>
            </div>
          ) : (
            <StatusChip tone="warning">Belum ada</StatusChip>
          )}
          <button
            type="button"
            disabled={prosConsRefreshingId === row.place_id}
            onClick={() => handleRefreshShopProsCons(row)}
            className={BTN_OUTLINE}
          >
            {prosConsRefreshingId === row.place_id
              ? 'Memproses…'
              : row.pros_cons_has_data
                ? 'Refresh'
                : 'Generate'}
          </button>
        </div>
      ),
    },
    {
      key: 'actions',
      label: 'Kelola',
      render: (row) => (
        <div className="flex flex-col items-stretch gap-1.5 sm:w-28">
          <button type="button" onClick={() => openShopEditModal(row)} className={BTN_PRIMARY}>
            Edit
          </button>
          <button type="button" onClick={() => openFacilityEditor(row)} className={BTN_OUTLINE}>
            Edit fasilitas
          </button>
          <button
            type="button"
            onClick={() => handleDeleteShop(row.place_id, row.name)}
            className={BTN_DANGER}
          >
            Hapus
          </button>
        </div>
      ),
    },
  ];

  const reviewColumns = [
    {
      key: 'review',
      label: 'Review',
      render: (row) => (
        <div className="space-y-1">
          <p className="font-semibold text-stone-800">{row.shop_name || row.place_id}</p>
          <p className="text-xs text-stone-500">oleh {row.username || 'Anonim'}</p>
          <p className="text-xs line-clamp-3">{row.text || '(Tanpa teks)'}</p>
        </div>
      ),
    },
    {
      key: 'scores',
      label: 'Rating',
      align: 'center',
      render: (row) => (
        <p className="text-xs">{row.rating}</p>
      ),
    },
    {
      key: 'actions',
      label: 'Aksi',
      render: (row) => (
        <button
          type="button"
          onClick={() => handleDeleteReview(row.id, `dari ${row.username || 'Anonim'} di "${row.shop_name || row.place_id}"`)}
          className="cursor-pointer rounded-control bg-red-600 px-3 py-2 text-xs font-medium text-white transition-colors duration-200 hover:bg-red-700"
        >
          Hapus
        </button>
      ),
    },
  ];

  const reviewReportColumns = [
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
          row.status === 'resolved'
            ? 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 border border-green-200 dark:border-green-800/60'
            : row.status === 'dismissed'
            ? 'bg-slate-100 dark:bg-slate-700/70 text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-600/70'
            : row.status === 'reviewed'
            ? 'bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800/60'
            : 'bg-amber-100 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400 border border-amber-200 dark:border-amber-800/60'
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

  if (!isAdmin) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-cofind-background px-4">
        <div className="w-full max-w-md rounded-panel border border-cofind-rule bg-cofind-surface p-8 text-center shadow-cofind-md">
          <div className="w-16 h-16 bg-red-100 dark:bg-red-900/30 rounded-full flex items-center justify-center mx-auto mb-4">
            <svg className="w-8 h-8 text-red-600 dark:text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
            </svg>
          </div>
          <h2 className="text-xl font-bold text-stone-800 mb-2">Akses Ditolak</h2>
          <p className="text-stone-600 mb-6">
            Halaman ini hanya dapat diakses oleh administrator.
          </p>
          <Link
            to="/"
            className="inline-flex cursor-pointer items-center gap-2 rounded-control bg-cofind-primary px-4 py-2 text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover"
          >
            Kembali ke Beranda
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-cofind-background px-3 py-6 sm:px-4 md:px-6 lg:px-8">
      <div className="max-w-7xl mx-auto space-y-6">
        <AdminTopbar
          profile={profile}
          onLogout={handleLogout}
          onNavigateSection={handleAdminSearchNavigate}
          activeSectionLabel={activeSectionMeta?.label}
        />

        {feedback ? (
          <div
            role={feedback.type === 'error' ? 'alert' : 'status'}
            className={`sticky top-2 z-40 flex items-start justify-between gap-3 rounded-2xl border px-4 py-3 text-sm font-medium shadow-cofind-sm ${
              feedback.type === 'success'
                ? 'border-green-200 bg-green-100 text-green-700 dark:border-green-800/60 dark:bg-green-900/30 dark:text-green-400'
                : 'border-red-200 bg-red-100 text-red-700 dark:border-red-800/60 dark:bg-red-900/30 dark:text-red-400'
            }`}
          >
            <span>{feedback.type === 'success' ? '✓ ' : '✕ '}{feedback.message}</span>
            <button
              type="button"
              onClick={() => setFeedback(null)}
              aria-label="Tutup pesan"
              className="shrink-0 cursor-pointer text-base leading-none opacity-70 hover:opacity-100"
            >
              ×
            </button>
          </div>
        ) : null}

        <div className="flex flex-col lg:flex-row gap-6">
          <AdminSidebar items={ADMIN_NAV_ITEMS} activeSection={activeSection} onChangeSection={setActiveSection} />

          <main className="flex-1 space-y-6">
            {activeSection === 'dashboard' ? (
              <>
                <SectionHeader
                  title="Dashboard"
                  description="Ringkasan operasional: pengguna, konten, moderasi, dan kualitas rekomendasi."
                  actions={
                    <button
                      type="button"
                      onClick={loadDashboard}
                      className="cursor-pointer rounded-panel bg-cofind-primary px-4 py-2 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover"
                    >
                      Refresh data
                    </button>
                  }
                />

                {dashboardError ? (
                  <div className="rounded-2xl bg-red-100 dark:bg-red-900/30 px-4 py-3 text-sm text-red-700 dark:text-red-400">
                    {dashboardError}
                  </div>
                ) : null}

                <div
                  id={adminSectionElementId('dashboard-ringkasan-metrik')}
                  className="scroll-mt-28 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5"
                >
                  <AdminStatCard
                    label="Pengguna"
                    tone="primary"
                    value={dashboardLoading ? '…' : dashboard.stats?.total_users ?? 0}
                    helper="Total akun terdaftar di sistem."
                  />
                  <AdminStatCard
                    label="Coffee shop"
                    value={dashboardLoading ? '…' : dashboard.stats?.total_coffee_shops ?? 0}
                    helper="Entri katalog yang dapat dikelola admin."
                  />
                  <AdminStatCard
                    label="Reviews"
                    tone="success"
                    value={dashboardLoading ? '…' : dashboard.stats?.total_reviews ?? 0}
                    helper="Kontribusi komunitas untuk pengayaan data."
                  />
                  <AdminStatCard
                    label="Laporan pending"
                    tone="warning"
                    value={dashboardLoading ? '…' : dashboard.stats?.pending_reports ?? 0}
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
                      dashboardLoading
                        ? '…'
                        : dashboard.charts?.recommendation_feedback?.helpful_rate != null
                          ? `${dashboard.charts.recommendation_feedback.helpful_rate}%`
                          : '—'
                    }
                    helper={`${dashboard.charts?.recommendation_feedback?.total ?? 0} feedback rekomendasi · detail di grafik`}
                  />
                </div>

                {dashboardLoading ? (
                  <div className="rounded-panel border border-cofind-rule bg-cofind-surface p-8 text-center text-sm text-cofind-muted">
                    Memuat grafik dashboard...
                  </div>
                ) : (
                  <AdminDashboardCharts charts={dashboard.charts} />
                )}
              </>
            ) : null}

            {activeSection === 'users' ? (
              <>
                <div
                  id={adminSectionElementId('users-kelola-akun')}
                  className="scroll-mt-28"
                >
                  <SectionHeader
                    title="Users"
                    description="Kelola akun dan role admin."
                    actions={
                      <button
                        type="button"
                        onClick={openUserCreateModal}
                        className={`${BTN_PRIMARY} !min-h-[44px] !px-4 !text-sm`}
                      >
                        Tambah user
                      </button>
                    }
                  />
                </div>
                <div
                  id={adminSectionElementId('users-daftar-filter')}
                  className="scroll-mt-28 space-y-6"
                >
                <Toolbar
                  search={usersSearch}
                  onSearchChange={setUsersSearch}
                  placeholder="Cari nama, username, atau email..."
                  summary={usersPagination ? `${usersPagination.total} user` : undefined}
                  filters={
                    <select
                      aria-label="Filter role"
                      value={userRoleFilter}
                      onChange={(event) => setUserRoleFilter(event.target.value)}
                      className="min-h-[44px] cursor-pointer rounded-control border border-cofind-rule bg-cofind-paper px-3 text-sm text-cofind-ink transition-colors duration-200 hover:border-cofind-secondary focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary"
                    >
                      <option value="">Semua role</option>
                      <option value="admin">Admin</option>
                      <option value="user">User</option>
                    </select>
                  }
                />
                <AdminTable
                  columns={userColumns}
                  rows={users}
                  loading={usersLoading}
                  error={usersError}
                  pagination={usersPagination}
                  onPageChange={(p) => loadUsers(p, usersSearch, userRoleFilter)}
                  emptyMessage="Belum ada user yang cocok dengan filter."
                />
                </div>
              </>
            ) : null}

            {activeSection === 'facilities' ? (
              <>
                <div
                  id={adminSectionElementId('facilities-kelola-toko')}
                  className="scroll-mt-28"
                >
                  <SectionHeader
                    title="Coffee Shop"
                    description="Kelola data coffee shop: lokasi, kontak, fasilitas, dan pros/cons."
                    actions={
                      <button
                        type="button"
                        onClick={openShopCreateModal}
                        className={`${BTN_PRIMARY} !min-h-[44px] !px-4 !text-sm`}
                      >
                        Tambah coffee shop
                      </button>
                    }
                  />
                </div>
                <div
                  id={adminSectionElementId('facilities-daftar-filter')}
                  className="scroll-mt-28 space-y-6"
                >
                <Toolbar
                  search={shopsSearch}
                  onSearchChange={setShopsSearch}
                  placeholder="Cari nama atau alamat coffee shop..."
                  summary={shopsPagination ? `${shopsPagination.total} coffee shop` : undefined}
                  filters={(
                    <button
                      type="button"
                      aria-pressed={shopsProsConsMissingOnly}
                      onClick={() => setShopsProsConsMissingOnly((prev) => !prev)}
                      className={`inline-flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-control border px-4 py-2 text-sm font-medium shadow-cofind-sm transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-2 ${
                        shopsProsConsMissingOnly
                          ? 'border-cofind-primary bg-cofind-primary text-cofind-on-primary hover:bg-cofind-primary-hover'
                          : 'border-cofind-rule bg-cofind-surface text-cofind-ink hover:border-cofind-primary hover:bg-cofind-paper'
                      }`}
                    >
                      <span
                        aria-hidden="true"
                        className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border ${
                          shopsProsConsMissingOnly
                            ? 'border-cofind-on-primary bg-cofind-primary'
                            : 'border-cofind-muted bg-cofind-surface'
                        }`}
                      >
                        {shopsProsConsMissingOnly ? (
                          <svg viewBox="0 0 16 16" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M3.5 8.5l3 3 6-7" />
                          </svg>
                        ) : null}
                      </span>
                      Hanya belum punya pros/cons
                    </button>
                  )}
                />
                <AdminTable
                  columns={shopColumns}
                  rows={shops}
                  loading={shopsLoading}
                  error={shopsError}
                  pagination={shopsPagination}
                  onPageChange={(p) => loadShops(p, shopsSearch, shopsProsConsMissingOnly)}
                  emptyMessage="Belum ada coffee shop yang cocok."
                />
                </div>
              </>
            ) : null}

            {activeSection === 'reviews' ? (
              <div
                id={adminSectionElementId('reviews-moderasi')}
                className="scroll-mt-28 space-y-6"
              >
                <SectionHeader title="Reviews" description="Moderasi review user, cek skor, foto, dan engagement." />
                <Toolbar
                  search={reviewsSearch}
                  onSearchChange={setReviewsSearch}
                  filters={
                    <FilterSelect
                      label="Coffee shop"
                      value={reviewShopFilter}
                      onChange={(event) => setReviewShopFilter(event.target.value)}
                    >
                      <option value="">Semua coffee shop</option>
                      {reviewShopOptions.map((shop) => (
                        <option key={shop.place_id} value={shop.place_id}>
                          {shop.name}
                        </option>
                      ))}
                    </FilterSelect>
                  }
                />
                <AdminTable
                  columns={reviewColumns}
                  rows={reviews}
                  loading={reviewsLoading}
                  error={reviewsError}
                  pagination={reviewsPagination}
                  onPageChange={(p) => loadReviews(p, reviewsSearch, reviewShopFilter)}
                  emptyMessage="Belum ada review yang cocok."
                />
              </div>
            ) : null}

            {activeSection === 'reports' ? (
              <div
                id={adminSectionElementId('reports-moderasi')}
                className="scroll-mt-28 space-y-6"
              >
                <SectionHeader title="Review Reports" description="Moderasi laporan review: cek alasan, review terkait, dan beri status tindak lanjut." />
                <Toolbar
                  search={reviewReportsSearch}
                  onSearchChange={setReviewReportsSearch}
                  filters={
                    <select
                      value={reviewReportsStatusFilter}
                      onChange={(event) => setReviewReportsStatusFilter(event.target.value)}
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
                  columns={reviewReportColumns}
                  rows={reviewReports}
                  loading={reviewReportsLoading}
                  error={reviewReportsError}
                  pagination={reviewReportsPagination}
                  onPageChange={(p) => loadReviewReports(p, reviewReportsSearch, reviewReportsStatusFilter)}
                  emptyMessage="Belum ada review report."
                />
              </div>
            ) : null}

          </main>
        </div>
      </div>

      <AdminModal
        isOpen={userModalOpen}
        title={userModalMode === 'create' ? 'Tambah User Baru' : 'Edit User'}
        onClose={closeUserModal}
        maxWidth="max-w-2xl"
      >
        <form onSubmit={handleUserSubmit} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-stone-700 mb-1">
                Username {userModalMode === 'create' ? <span className="text-red-500 dark:text-red-400">*</span> : null}
              </label>
              <input
                type="text"
                required={userModalMode === 'create'}
                value={userForm.username}
                onChange={(event) => setUserForm((prev) => ({ ...prev, username: event.target.value }))}
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-stone-700 mb-1">Nama lengkap</label>
              <input
                type="text"
                value={userForm.full_name}
                onChange={(event) => setUserForm((prev) => ({ ...prev, full_name: event.target.value }))}
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
          </div>

          {userModalMode === 'create' ? (
            <div>
              <label className="block text-sm font-medium text-stone-700 mb-1">
                Password <span className="text-red-500 dark:text-red-400">*</span>
              </label>
              <input
                type="password"
                required
                minLength={6}
                value={userForm.password}
                onChange={(event) => setUserForm((prev) => ({ ...prev, password: event.target.value }))}
                placeholder="Min. 6 karakter"
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
          ) : (
            <div className="space-y-1">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-stone-700 mb-1">Password baru</label>
                  <input
                    type="password"
                    minLength={6}
                    autoComplete="new-password"
                    value={userForm.password}
                    onChange={(event) => setUserForm((prev) => ({ ...prev, password: event.target.value }))}
                    placeholder="Kosongkan jika tidak diubah"
                    className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-stone-700 mb-1">Konfirmasi password</label>
                  <input
                    type="password"
                    minLength={6}
                    autoComplete="new-password"
                    value={userForm.password_confirm}
                    onChange={(event) => setUserForm((prev) => ({ ...prev, password_confirm: event.target.value }))}
                    placeholder="Ulangi password baru"
                    className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
                  />
                </div>
              </div>
              <p className="text-xs text-stone-500">Minimal 6 karakter. Isi kedua kolom hanya jika ingin mengganti password.</p>
            </div>
          )}

          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Role</label>
            <select
              value={userForm.is_admin ? 'admin' : 'user'}
              onChange={(event) => setUserForm((prev) => ({ ...prev, is_admin: event.target.value === 'admin' }))}
              className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
            >
              <option value="user">User</option>
              <option value="admin">Admin</option>
            </select>
            <p className="mt-1 text-xs text-stone-500">
              Admin dapat mengakses dashboard admin.
            </p>
          </div>

          <div className="flex justify-end gap-3">
            <button type="button" onClick={closeUserModal} className="cursor-pointer rounded-panel border border-cofind-rule px-4 py-2 text-sm text-cofind-ink transition-colors duration-200 hover:bg-cofind-paper">
              Batal
            </button>
            <button type="submit" disabled={userSubmitting} className="cursor-pointer rounded-panel bg-cofind-primary px-4 py-2 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover disabled:opacity-60">
              {userSubmitting ? 'Menyimpan...' : userModalMode === 'create' ? 'Buat Akun' : 'Simpan perubahan'}
            </button>
          </div>
        </form>
      </AdminModal>

      <AdminModal
        isOpen={shopModalOpen}
        title={shopModalMode === 'create' ? 'Tambah Coffee Shop' : 'Edit Coffee Shop'}
        onClose={closeShopModal}
        maxWidth="max-w-5xl"
      >
        <form onSubmit={handleShopSubmit} className="space-y-5">
          <p className="text-xs text-cofind-muted">
            Kolom bertanda <span className="font-semibold text-red-600 dark:text-red-400">*</span> wajib diisi. Kolom lain bersifat opsional.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <FieldLabel hint={shopModalMode === 'create' ? '(otomatis)' : undefined}>Place ID</FieldLabel>
              {shopModalMode === 'create' ? (
                <div className="w-full rounded-xl border border-dashed border-stone-300/70 bg-stone-100/80 px-4 py-2.5 text-sm text-stone-500">
                  Dibuat otomatis saat disimpan
                </div>
              ) : (
                <input
                  type="text"
                  value={shopForm.place_id}
                  disabled
                  className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25 disabled:opacity-60"
                />
              )}
            </div>
            <div>
              <FieldLabel required>Nama coffee shop</FieldLabel>
              <input
                type="text"
                value={shopForm.name}
                onChange={(event) => setShopForm((prev) => ({ ...prev, name: event.target.value }))}
                required
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
          </div>

          <div>
            <FieldLabel required>Alamat</FieldLabel>
            <textarea
              rows={3}
              value={shopForm.address}
              onChange={(event) => setShopForm((prev) => ({ ...prev, address: event.target.value }))}
              required
              className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <FieldLabel optional>Latitude</FieldLabel>
              <input
                type="number"
                step="0.000001"
                value={shopForm.latitude}
                onChange={(event) => setShopForm((prev) => ({ ...prev, latitude: event.target.value }))}
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
            <div>
              <FieldLabel optional>Longitude</FieldLabel>
              <input
                type="number"
                step="0.000001"
                value={shopForm.longitude}
                onChange={(event) => setShopForm((prev) => ({ ...prev, longitude: event.target.value }))}
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
          </div>

          <div>
            <FieldLabel optional className="mb-2">Pilih koordinat di peta</FieldLabel>
            <CoordinatePickerMap
              latitude={shopForm.latitude === '' ? null : Number(shopForm.latitude)}
              longitude={shopForm.longitude === '' ? null : Number(shopForm.longitude)}
              onChange={(lat, lng) => setShopForm((prev) => ({ ...prev, latitude: lat, longitude: lng }))}
            />
            <p className="mt-2 text-xs text-stone-500">
              Klik pada peta untuk mengisi latitude dan longitude otomatis.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <FieldLabel optional>Telepon</FieldLabel>
              <input
                type="text"
                value={shopForm.phone}
                onChange={(event) => setShopForm((prev) => ({ ...prev, phone: event.target.value }))}
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
            <div>
              <FieldLabel optional>Website</FieldLabel>
              <input
                type="url"
                value={shopForm.website}
                onChange={(event) => setShopForm((prev) => ({ ...prev, website: event.target.value }))}
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
            <div>
              <FieldLabel optional>Map embed URL</FieldLabel>
              <input
                type="text"
                value={shopForm.map_embed_url}
                onChange={(event) => setShopForm((prev) => ({ ...prev, map_embed_url: event.target.value }))}
                className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
              />
            </div>
            <div>
              <FieldLabel optional>Jam operasional</FieldLabel>
              <div className="rounded-xl border border-stone-300/70 bg-stone-50 px-3 py-3 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShopForm((prev) => ({
                      ...prev,
                      opening_hours_24h: !prev.opening_hours_24h,
                    }))}
                    aria-pressed={shopForm.opening_hours_24h}
                    className={`cursor-pointer rounded-control border px-3 py-1.5 text-xs font-semibold transition-colors duration-200 ${
                      shopForm.opening_hours_24h
                        ? 'border-cofind-primary bg-cofind-primary text-cofind-on-primary shadow-cofind-sm'
                        : 'border-stone-300/80 bg-white text-stone-700 hover:border-amber-400 hover:bg-amber-50/60'
                    }`}
                  >
                    24 jam
                  </button>
                  <span className="text-xs text-stone-500">
                    {shopForm.opening_hours_24h
                      ? 'Buka sepanjang hari pada rentang hari yang dipilih'
                      : 'Atau pilih rentang hari dan jam manual di bawah'}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={shopForm.opening_day_from}
                    onChange={(event) => setShopForm((prev) => ({ ...prev, opening_day_from: event.target.value }))}
                    aria-label="Hari buka"
                    className="min-w-[7rem] flex-1 rounded-lg border border-stone-300/80 bg-white px-3 py-2 text-sm text-stone-800 focus:outline-none focus:ring-2 focus:ring-amber-500"
                  >
                    {WEEKDAYS.map((day) => (
                      <option key={`from-${day}`} value={day}>{day}</option>
                    ))}
                  </select>
                  <span className="text-xs text-stone-500 shrink-0">sampai</span>
                  <select
                    value={shopForm.opening_day_to}
                    onChange={(event) => setShopForm((prev) => ({ ...prev, opening_day_to: event.target.value }))}
                    aria-label="Hari tutup"
                    className="min-w-[7rem] flex-1 rounded-lg border border-stone-300/80 bg-white px-3 py-2 text-sm text-stone-800 focus:outline-none focus:ring-2 focus:ring-amber-500"
                  >
                    {WEEKDAYS.map((day) => (
                      <option key={`to-${day}`} value={day}>{day}</option>
                    ))}
                  </select>
                </div>
                <div className={`flex flex-wrap items-center gap-2 ${shopForm.opening_hours_24h ? 'opacity-50 pointer-events-none' : ''}`}>
                  <select
                    value={shopForm.opening_time_from}
                    onChange={(event) => setShopForm((prev) => ({
                      ...prev,
                      opening_time_from: event.target.value,
                      opening_hours_24h: false,
                    }))}
                    aria-label="Jam buka"
                    disabled={shopForm.opening_hours_24h}
                    className="min-w-[6.5rem] flex-1 rounded-lg border border-stone-300/80 bg-white px-3 py-2 text-sm text-stone-800 focus:outline-none focus:ring-2 focus:ring-amber-500 disabled:cursor-not-allowed"
                  >
                    {OPENING_TIME_OPTIONS.map((time) => (
                      <option key={`open-${time}`} value={time}>{time}</option>
                    ))}
                  </select>
                  <span className="text-xs text-stone-500 shrink-0">sampai</span>
                  <select
                    value={shopForm.opening_time_to}
                    onChange={(event) => setShopForm((prev) => ({
                      ...prev,
                      opening_time_to: event.target.value,
                      opening_hours_24h: false,
                    }))}
                    aria-label="Jam tutup"
                    disabled={shopForm.opening_hours_24h}
                    className="min-w-[6.5rem] flex-1 rounded-lg border border-stone-300/80 bg-white px-3 py-2 text-sm text-stone-800 focus:outline-none focus:ring-2 focus:ring-amber-500 disabled:cursor-not-allowed"
                  >
                    {OPENING_TIME_OPTIONS.map((time) => (
                      <option key={`close-${time}`} value={time}>{time}</option>
                    ))}
                  </select>
                </div>
                <p className="text-xs text-stone-500">
                  Preview: {formatOpeningHoursDisplay(shopForm)}
                </p>
              </div>
            </div>
          </div>

          <div className="flex justify-end gap-3">
            <button type="button" onClick={closeShopModal} className="cursor-pointer rounded-panel border border-cofind-rule px-4 py-2 text-sm text-cofind-ink transition-colors duration-200 hover:bg-cofind-paper">
              Batal
            </button>
            <button type="submit" disabled={shopSubmitting} className="cursor-pointer rounded-panel bg-cofind-primary px-4 py-2 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover disabled:opacity-60">
              {shopSubmitting ? 'Menyimpan...' : shopModalMode === 'create' ? 'Tambah coffee shop' : 'Simpan perubahan'}
            </button>
          </div>
        </form>
      </AdminModal>

      <AdminModal
        isOpen={facilityEditorOpen}
        title={`Edit Fasilitas${facilityEditorShop?.name ? ` - ${facilityEditorShop.name}` : ''}`}
        onClose={closeFacilityEditor}
        maxWidth="max-w-4xl"
      >
        {facilityEditorLoading || !facilityEntry ? (
          <div className="py-12 text-center text-sm text-cofind-muted">Memuat data fasilitas...</div>
        ) : (
          <FacilityEditor
            initialEntry={facilityEntry}
            submitting={facilityEditorSubmitting}
            onSubmit={handleSaveFacilityEditor}
            onCancel={closeFacilityEditor}
          />
        )}
      </AdminModal>

      <AdminModal
        isOpen={reportModalOpen}
        title="Moderasi Review Report"
        onClose={closeReportModal}
        maxWidth="max-w-3xl"
      >
        <form onSubmit={handleSaveReport} className="space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl border border-stone-200/60 p-4">
              <p className="text-xs text-stone-500">Coffee shop</p>
              <p className="mt-1 font-medium text-stone-800">{reportForm.shop_name || '-'}</p>
            </div>
            <div className="rounded-xl border border-stone-200/60 p-4">
              <p className="text-xs text-stone-500">Pelapor</p>
              <p className="mt-1 font-medium text-stone-800">{reportForm.reported_by_username || '-'}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl border border-stone-200/60 p-4">
              <p className="text-xs text-stone-500">Alasan laporan</p>
              <p className="mt-1 font-medium text-stone-800">{reportForm.report_reason || '-'}</p>
            </div>
            <div className="rounded-xl border border-stone-200/60 p-4">
              <p className="text-xs text-stone-500">Tanggal laporan</p>
              <p className="mt-1 font-medium text-stone-800">{formatDate(reportForm.created_at)}</p>
            </div>
          </div>

          <div className="rounded-xl border border-stone-200/60 p-4">
            <p className="text-xs text-stone-500">Review yang dilaporkan</p>
            <p className="mt-1 text-sm text-stone-800 whitespace-pre-wrap">{reportForm.review_text || '(Review sudah tidak tersedia)'}</p>
          </div>

          <div>
            <label className="block text-sm font-medium text-stone-700 mb-1">Status moderasi</label>
            <select
              value={reportForm.status}
              onChange={(event) => setReportForm((prev) => ({ ...prev, status: event.target.value }))}
              className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25"
            >
              <option value="pending">pending</option>
              <option value="reviewed">reviewed</option>
              <option value="resolved">resolved</option>
              <option value="dismissed">dismissed</option>
            </select>
          </div>

          <div className="flex justify-end gap-3">
            <button type="button" onClick={closeReportModal} className="cursor-pointer rounded-panel border border-cofind-rule px-4 py-2 text-sm text-cofind-ink transition-colors duration-200 hover:bg-cofind-paper">
              Batal
            </button>
            <button type="submit" disabled={reportSubmitting} className="cursor-pointer rounded-panel bg-cofind-primary px-4 py-2 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover disabled:opacity-60">
              {reportSubmitting ? 'Menyimpan...' : 'Simpan moderasi'}
            </button>
          </div>
        </form>
      </AdminModal>

    </div>
  );
}
