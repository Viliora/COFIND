/**
 * Halaman Admin: dashboard, kelola user, coffee shop, review, dan laporan review.
 *
 * Halaman ini hanya merakit potongan di `pages/admin/`:
 * - hook per area (`useUsersAdmin`, `useShopsAdmin`, `useReviewsAdmin`, `useDashboard`)
 *   memegang state, pemanggilan adminService, dan handler;
 * - `sections/` merender tiap tab, `modals/` merender form modal.
 * State tetap di level halaman supaya pencarian/filter tiap tab tidak hilang saat
 * berpindah tab.
 */
import React, { useCallback, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/authContext';
import AdminSidebar from '../components/admin/AdminSidebar';
import AdminTopbar from '../components/admin/AdminTopbar';
import { ADMIN_NAV_ITEMS } from '../config/adminNav';
import { AccessDenied, FeedbackToast } from './admin/ui';
import { useDashboard } from './admin/useDashboard';
import { useFeedback } from './admin/useFeedback';
import { usePageChrome } from './admin/usePageChrome';
import { useReviewsAdmin } from './admin/useReviewsAdmin';
import { useSectionScroll } from './admin/useSectionScroll';
import { useShopsAdmin } from './admin/useShopsAdmin';
import { useUsersAdmin } from './admin/useUsersAdmin';
import DashboardSection from './admin/sections/DashboardSection';
import UsersSection from './admin/sections/UsersSection';
import ShopsSection from './admin/sections/ShopsSection';
import ReviewsSection from './admin/sections/ReviewsSection';
import ReportsSection from './admin/sections/ReportsSection';
import UserFormModal from './admin/modals/UserFormModal';
import ShopFormModal from './admin/modals/ShopFormModal';
import FacilityEditorModal from './admin/modals/FacilityEditorModal';
import ReportModerationModal from './admin/modals/ReportModerationModal';

export default function Admin() {
  const navigate = useNavigate();
  const { profile, isAdmin, signOut } = useAuth();

  const [activeSection, setActiveSection] = useState('dashboard');
  const activeSectionMeta = useMemo(
    () => ADMIN_NAV_ITEMS.find((item) => item.id === activeSection),
    [activeSection],
  );

  const { feedback, showFeedback, clearFeedback } = useFeedback();
  const dashboard = useDashboard(isAdmin);
  const handleAdminSearchNavigate = useSectionScroll(activeSection, setActiveSection, dashboard.loading);
  usePageChrome();

  const areaArgs = { isAdmin, activeSection, showFeedback, loadDashboard: dashboard.loadDashboard };
  const users = useUsersAdmin(areaArgs);
  const shops = useShopsAdmin(areaArgs);
  const moderation = useReviewsAdmin(areaArgs);

  const handleLogout = useCallback(async () => {
    await signOut();
    navigate('/login', { replace: true });
  }, [navigate, signOut]);

  if (!isAdmin) {
    return <AccessDenied />;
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

        <FeedbackToast feedback={feedback} onClose={clearFeedback} />

        <div className="flex flex-col lg:flex-row gap-6">
          <AdminSidebar items={ADMIN_NAV_ITEMS} activeSection={activeSection} onChangeSection={setActiveSection} />

          <main className="flex-1 space-y-6">
            {activeSection === 'dashboard' ? (
              <DashboardSection
                dashboard={dashboard.dashboard}
                loading={dashboard.loading}
                error={dashboard.error}
                onRefresh={dashboard.loadDashboard}
              />
            ) : null}
            {activeSection === 'users' ? <UsersSection users={users} /> : null}
            {activeSection === 'facilities' ? <ShopsSection shops={shops} /> : null}
            {activeSection === 'reviews' ? <ReviewsSection moderation={moderation} /> : null}
            {activeSection === 'reports' ? <ReportsSection moderation={moderation} /> : null}
          </main>
        </div>
      </div>

      <UserFormModal users={users} />
      <ShopFormModal shops={shops} />
      <FacilityEditorModal shops={shops} />
      <ReportModerationModal moderation={moderation} />
    </div>
  );
}
