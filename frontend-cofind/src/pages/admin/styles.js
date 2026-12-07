// Kelas Tailwind dan format yang dipakai bersama oleh halaman Admin.

const BTN_BASE =
  'inline-flex min-h-[36px] cursor-pointer items-center justify-center whitespace-nowrap rounded-control px-3 text-xs font-medium transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-50';
export const BTN_PRIMARY = `${BTN_BASE} bg-cofind-primary text-cofind-on-primary hover:bg-cofind-primary-hover`;
export const BTN_OUTLINE = `${BTN_BASE} border border-cofind-rule bg-cofind-surface text-cofind-ink hover:border-cofind-primary hover:bg-cofind-paper`;
export const BTN_DANGER = `${BTN_BASE} border border-red-200 bg-cofind-surface text-red-700 hover:border-red-600 hover:bg-red-50 dark:border-red-800/60 dark:text-red-400 dark:hover:bg-red-900/20`;

export const CHIP_TONES = {
  neutral: 'border-cofind-rule bg-cofind-paper text-cofind-muted',
  accent: 'border-cofind-primary bg-cofind-paper text-cofind-primary',
  positive:
    'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/60 dark:bg-emerald-900/20 dark:text-emerald-300',
  warning:
    'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800/60 dark:bg-amber-900/20 dark:text-amber-300',
};

/** Input/select/textarea di dalam form modal. */
export const FORM_CONTROL =
  'w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-2.5 text-sm text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary/25';

/** Label kolom form modal yang tidak memakai FieldLabel. */
export const FORM_LABEL = 'block text-sm font-medium text-stone-700 mb-1';

export function formatDate(value) {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString('id-ID', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}
