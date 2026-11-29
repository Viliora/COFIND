import React from 'react';
import { cn } from '../../utils/cn';

function Block({ className }) {
  return (
    <div
      className={cn(
        'rounded-panel border border-cofind-rule skeleton-shimmer',
        className,
      )}
      aria-hidden
    />
  );
}

function HomeSkeleton() {
  return (
    <div className="w-full pb-8 px-4 sm:px-6 animate-lazy-content-in">
      <Block className="mb-6 h-44 sm:h-56 md:h-64 w-full" />
      <div className="mx-auto max-w-cofind space-y-8">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[0, 1, 2, 3].map((k) => (
            <Block key={k} className="h-20" />
          ))}
        </div>
        <Block className="h-36 w-full" />
        <div className="space-y-3">
          <Block className="h-6 w-56 max-w-full" />
          <div className="flex gap-4 overflow-hidden">
            {[0, 1, 2].map((k) => (
              <Block key={k} className="h-72 min-w-[42%] sm:min-w-[30%]" />
            ))}
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {[0, 1, 2, 3, 4, 5].map((k) => (
            <Block key={k} className="h-64" />
          ))}
        </div>
      </div>
      <p className="mt-8 text-center text-sm text-cofind-muted">Memuat katalog coffee shop…</p>
    </div>
  );
}

function DetailSkeleton() {
  return (
    <div className="w-full px-4 sm:px-6 py-6 sm:py-8 animate-lazy-content-in">
      <Block className="mb-4 h-10 w-40" />
      <div className="rounded-panel border border-cofind-rule bg-cofind-surface p-4 sm:p-6 md:p-8 shadow-cofind-sm space-y-6">
        <Block className="h-56 sm:h-64 md:h-80 w-full" />
        <Block className="h-10 w-3/4 max-w-md" />
        <div className="flex flex-wrap gap-2">
          {[0, 1, 2].map((k) => (
            <Block key={k} className="h-8 w-24" />
          ))}
        </div>
        <Block className="h-16 w-full" />
        <Block className="h-24 w-full" />
        <Block className="h-48 w-full" />
      </div>
      <p className="mt-6 text-center text-sm text-cofind-muted">Memuat detail toko…</p>
    </div>
  );
}

function RouteSkeleton() {
  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center px-6 animate-lazy-content-in">
      <Block className="mb-4 h-12 w-12 rounded-full" />
      <Block className="h-4 w-36" />
    </div>
  );
}

/** Selaras dengan kontainer penuh layar di `Login.jsx` (tanpa memuat chunk halaman). */
function LoginSkeleton() {
  return (
    <div className="relative h-full min-h-0 w-full overflow-y-auto bg-cofind-ink animate-lazy-content-in">
      <div className="pointer-events-none fixed inset-0 bg-cofind-ink" aria-hidden />
      <div
        className="pointer-events-none fixed inset-0 bg-gradient-to-br from-cofind-ink/88 via-cofind-ink/62 to-cofind-ink/78"
        aria-hidden
      />

      <div className="relative z-10 mx-auto flex min-h-full w-full max-w-[76rem] flex-col lg:min-h-0 lg:h-full lg:flex-row lg:items-stretch">
        <section
          className="hidden min-h-0 flex-1 flex-col justify-between px-8 py-10 lg:flex xl:px-14 xl:py-12"
          aria-hidden
        >
          <Block className="h-12 w-44 max-w-xs border-cofind-paper/25 bg-cofind-paper/10" />
          <div className="max-w-md space-y-4 pt-6">
            <Block className="h-10 w-full border-cofind-paper/25 bg-cofind-paper/10" />
            <Block className="h-20 w-full border-cofind-paper/25 bg-cofind-paper/10" />
          </div>
          <Block className="h-10 w-52 border-cofind-paper/25 bg-cofind-paper/10" />
        </section>

        <section className="flex min-h-0 w-full flex-1 flex-col lg:max-w-xl lg:flex-none lg:justify-center xl:max-w-[28rem]">
          <div className="flex flex-1 flex-col items-center justify-center px-4 pb-8 pt-4 sm:px-6 sm:pt-6 lg:px-8 lg:pb-10 lg:pt-10">
            <div className="mb-6 w-full max-w-md space-y-4">
              <div className="flex justify-center">
                <span className="font-display text-lg font-bold text-cofind-paper sm:text-xl">Cofind</span>
              </div>
              <Block className="h-12 w-full border-stone-300/80 bg-white/90 lg:hidden" />
            </div>

            <div className="w-full max-w-md rounded-panel border border-stone-300 bg-white p-5 shadow-cofind-md sm:p-7">
              <Block className="mb-6 h-[2.875rem] w-full" />
              <div className="space-y-4">
                <Block className="h-11 w-full" />
                <Block className="h-11 w-full" />
                <Block className="h-12 w-full" />
              </div>
              <Block className="mt-4 h-12 w-full" />
            </div>

            <p className="mt-6 text-center text-sm text-cofind-paper/80">Memuat halaman masuk…</p>
          </div>
        </section>
      </div>
    </div>
  );
}

export default function PageLoadingShell({ variant = 'route', className }) {
  const body =
    variant === 'home' ? <HomeSkeleton />
      : variant === 'detail' ? <DetailSkeleton />
        : variant === 'login' ? <LoginSkeleton />
          : <RouteSkeleton />;

  const rootClass =
    variant === 'login' ? cn('h-full min-h-0 w-full', className) : cn('w-full', className);

  return (
    <div
      className={rootClass}
      role="status"
      aria-live="polite"
      aria-busy="true"
    >
      {body}
    </div>
  );
}