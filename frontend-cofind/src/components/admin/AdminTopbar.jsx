import React from 'react';
import AdminFeatureSearch from './AdminFeatureSearch';

export default function AdminTopbar({ profile, onLogout, onNavigateSection, activeSectionLabel }) {
  return (
    <div className="flex flex-col gap-4 rounded-panel border border-cofind-rule bg-cofind-surface px-4 py-4 shadow-cofind-sm sm:px-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-cofind-primary text-sm font-bold text-cofind-on-primary shadow-cofind-sm">
            {(profile?.full_name || profile?.username || 'A')[0].toUpperCase()}
          </div>
          <div className="min-w-0">
            <p className="text-xs font-medium uppercase tracking-wider text-cofind-muted">Pusat kendali</p>
            <p className="font-display text-sm font-semibold leading-tight text-cofind-ink truncate">
              {profile?.full_name || profile?.username || 'Admin'}
            </p>
            {activeSectionLabel ? (
              <p className="text-xs text-cofind-muted truncate">Halaman: {activeSectionLabel}</p>
            ) : null}
          </div>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:flex-1 sm:justify-end lg:max-w-xl">
          <AdminFeatureSearch onNavigate={onNavigateSection} className="w-full sm:flex-1" />
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex cursor-pointer items-center justify-center gap-2 rounded-panel border border-red-200 bg-red-50 px-4 py-2.5 text-sm font-medium text-red-600 transition-colors duration-200 hover:bg-red-100 shrink-0"
          >
            <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
            </svg>
            Logout
          </button>
        </div>
      </div>
    </div>
  );
}