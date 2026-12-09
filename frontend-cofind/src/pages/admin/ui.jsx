// Komponen tampilan kecil yang dipakai bersama oleh section dan modal Admin.
import React from 'react';
import { Link } from 'react-router-dom';
import { CHIP_TONES } from './styles';

export function SectionHeader({ title, description, actions }) {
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

export function FieldLabel({ children, required = false, optional = false, hint, className = 'mb-1' }) {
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

export function StatusChip({ tone = 'neutral', children }) {
  return (
    <span
      className={`inline-flex items-center rounded-control border px-2 py-0.5 text-xs font-medium ${CHIP_TONES[tone]}`}
    >
      {children}
    </span>
  );
}

export function Toolbar({ search, onSearchChange, filters, placeholder = 'Cari data...', summary }) {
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

export function FilterSelect({ value, onChange, children, label, ariaLabel }) {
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

/** Tombol Batal + Simpan di bawah form modal. */
export function ModalActions({ onCancel, submitting, submitLabel }) {
  return (
    <div className="flex justify-end gap-3">
      <button type="button" onClick={onCancel} className="cursor-pointer rounded-panel border border-cofind-rule px-4 py-2 text-sm text-cofind-ink transition-colors duration-200 hover:bg-cofind-paper">
        Batal
      </button>
      <button type="submit" disabled={submitting} className="cursor-pointer rounded-panel bg-cofind-primary px-4 py-2 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover disabled:opacity-60">
        {submitting ? 'Menyimpan...' : submitLabel}
      </button>
    </div>
  );
}

/** Pesan sukses/gagal di atas konten (sticky). */
export function FeedbackToast({ feedback, onClose }) {
  if (!feedback) return null;
  return (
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
        onClick={onClose}
        aria-label="Tutup pesan"
        className="shrink-0 cursor-pointer text-base leading-none opacity-70 hover:opacity-100"
      >
        ×
      </button>
    </div>
  );
}

/** Tampilan untuk pengguna yang bukan admin. */
export function AccessDenied() {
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
