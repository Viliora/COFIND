import React from 'react';
import { Link } from 'react-router-dom';
import { cn } from '../utils/cn';

export const COLLECTION_CTA_PRIMARY =
  'inline-flex items-center justify-center min-h-[2.75rem] rounded-control px-6 py-2.5 bg-cofind-primary text-cofind-on-primary font-medium shadow-cofind-sm transition-colors duration-200 hover:bg-cofind-primary-hover focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cofind-secondary';

export const COLLECTION_CTA_SECONDARY =
  'inline-flex items-center justify-center min-h-[2.75rem] rounded-control px-6 py-2.5 border border-cofind-rule bg-cofind-surface text-cofind-ink font-medium transition-colors duration-200 hover:bg-cofind-paper hover:text-cofind-secondary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cofind-secondary';

export function CollectionPageLayout({ children, className }) {
  return (
    <div
      className={cn(
        'min-h-screen bg-cofind-background py-6 sm:py-8 px-3 sm:px-4 md:px-6 lg:px-8',
        className,
      )}
    >
      <div className="mx-auto w-full max-w-cofind">{children}</div>
    </div>
  );
}

export function CollectionLoading({ message }) {
  return (
    <CollectionPageLayout>
      <div className="flex min-h-[min(50vh,400px)] flex-col items-center justify-center gap-4 py-12">
        <div
          className="h-11 w-11 animate-spin rounded-full border-2 border-cofind-rule border-t-cofind-primary"
          role="status"
          aria-label="Memuat"
        />
        <p className="text-center text-base text-cofind-muted">{message}</p>
      </div>
    </CollectionPageLayout>
  );
}

function CollectionGateIconHeart() {
  return (
    <svg className="h-9 w-9" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={1.75}
        d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z"
      />
    </svg>
  );
}

function CollectionGateIconBookmark() {
  return (
    <svg className="h-9 w-9" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={1.75}
        d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z"
      />
    </svg>
  );
}

const COLLECTION_GATE_ICONS = {
  favorite: CollectionGateIconHeart,
  'want-to-visit': CollectionGateIconBookmark,
  default: () => (
    <svg className="h-9 w-9" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={1.75}
        d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"
      />
    </svg>
  ),
};

/**
 * Gate untuk halaman koleksi pribadi (favorit, rencana kunjungan) saat belum login.
 * @param {object} props
 * @param {string} props.title
 * @param {string} props.description
 * @param {string} [props.pageLabel] Judul fitur untuk konteks (mis. Favorit)
 * @param {'favorite'|'want-to-visit'|string} [props.variant]
 * @param {string} props.returnPath Path untuk redirect setelah login
 */
export function CollectionLoginGate({
  title = 'Login diperlukan',
  description,
  pageLabel,
  variant = 'default',
  returnPath = '/',
}) {
  const Icon = COLLECTION_GATE_ICONS[variant] || COLLECTION_GATE_ICONS.default;
  const loginState = { from: { pathname: returnPath } };

  return (
    <CollectionPageLayout>
      <div className="mx-auto flex min-h-[min(70vh,520px)] max-w-lg flex-col justify-center py-10 sm:py-14">
        <div className="rounded-panel border border-cofind-rule bg-cofind-surface px-6 py-10 text-center shadow-cofind-md sm:px-10 sm:py-12">
          <div className="mx-auto mb-6 flex h-[4.5rem] w-[4.5rem] items-center justify-center rounded-full border border-cofind-rule bg-cofind-paper text-cofind-primary">
            <Icon />
          </div>
          {pageLabel ? (
            <p className="text-sm font-medium text-cofind-secondary">{pageLabel}</p>
          ) : null}
          <h1 className="mt-2 font-display text-2xl font-bold text-cofind-ink sm:text-[1.75rem]">
            {title}
          </h1>
          <p className="mx-auto mt-3 max-w-sm text-base leading-relaxed text-cofind-muted">
            {description}
          </p>
          <div className="mt-8 flex flex-col items-stretch gap-3 sm:flex-row sm:items-center sm:justify-center">
            <Link to="/login" state={loginState} className={cn(COLLECTION_CTA_PRIMARY, 'w-full sm:w-auto')}>
              Masuk atau daftar
            </Link>
            <Link to="/" className={cn(COLLECTION_CTA_SECONDARY, 'w-full sm:w-auto')}>
              Jelajahi coffee shop
            </Link>
          </div>
        </div>
      </div>
    </CollectionPageLayout>
  );
}

export function CollectionEmptyState({
  icon,
  title,
  description,
  primaryTo,
  primaryLabel,
  secondaryTo,
  secondaryLabel,
}) {
  return (
    <CollectionPageLayout>
      <div className="py-8 text-center sm:py-12 md:py-16">
        {icon}
        <h1 className="mt-4 px-4 font-display text-2xl font-bold text-cofind-ink sm:mt-6 sm:text-3xl md:text-4xl">
          {title}
        </h1>
        <p className="mt-3 px-4 text-base text-cofind-muted sm:mt-4 sm:text-lg">{description}</p>
        <div className="mt-6 flex flex-col items-center justify-center gap-3 sm:flex-row sm:gap-4">
          <Link to={primaryTo} className={COLLECTION_CTA_PRIMARY}>
            {primaryLabel}
          </Link>
          {secondaryTo && secondaryLabel ? (
            <Link to={secondaryTo} className={COLLECTION_CTA_SECONDARY}>
              {secondaryLabel}
            </Link>
          ) : null}
        </div>
      </div>
    </CollectionPageLayout>
  );
}

export function CollectionPageHeader({ title, subtitle, icon }) {
  return (
    <div className="mb-8">
      <h1 className="mb-2 flex items-center gap-3 font-display text-2xl font-bold text-cofind-ink sm:text-3xl md:text-4xl">
        {icon}
        {title}
      </h1>
      {subtitle ? <p className="text-cofind-muted">{subtitle}</p> : null}
    </div>
  );
}