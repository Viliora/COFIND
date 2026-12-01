import React from 'react';

export default function AdminTable({
  columns,
  rows,
  loading,
  error,
  emptyMessage = 'Tidak ada data.',
  pagination,
  onPageChange,
}) {
  return (
    <div className="overflow-hidden rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-sm">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-cofind-rule" aria-busy={loading ? 'true' : undefined}>
          <thead className="bg-cofind-paper">
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  className={`px-4 py-3 text-xs font-semibold text-cofind-muted ${
                    column.align === 'center' ? 'text-center' : 'text-left'
                  }`}
                >
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-cofind-rule">
            {loading ? (
              <tr>
                <td colSpan={columns.length} className="px-4 py-10 text-center text-sm text-cofind-muted">
                  <div className="flex flex-col items-center gap-2">
                    <div className="h-6 w-6 animate-spin rounded-full border-2 border-cofind-rule border-t-cofind-primary" />
                    Memuat data...
                  </div>
                </td>
              </tr>
            ) : error ? (
              <tr>
                <td colSpan={columns.length} role="alert" className="px-4 py-8 text-center text-sm text-red-600 dark:text-red-400">
                  {error}
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="px-4 py-12 text-center text-sm text-cofind-muted">
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              rows.map((row, index) => (
                <tr key={row.id || row.place_id || index} className="align-top transition-colors duration-200 hover:bg-cofind-paper">
                  {columns.map((column) => (
                    <td
                      key={column.key}
                      className={`px-4 py-4 text-sm text-cofind-ink ${
                        column.align === 'center' ? 'text-center' : ''
                      }`}
                    >
                      {column.render ? column.render(row) : row[column.key]}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {pagination ? (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-cofind-rule bg-cofind-paper px-4 py-3">
          <p className="text-sm text-cofind-muted">
            Halaman <span className="font-semibold text-cofind-ink">{pagination.page}</span> dari{' '}
            {pagination.total_pages} &bull;{' '}
            <span className="font-semibold text-cofind-ink">{pagination.total}</span> data
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={pagination.page <= 1}
              onClick={() => onPageChange?.(pagination.page - 1)}
              className="inline-flex min-h-[40px] cursor-pointer items-center gap-1.5 rounded-control border border-cofind-rule bg-cofind-surface px-3 text-sm font-medium text-cofind-ink transition-colors duration-200 hover:border-cofind-primary hover:bg-cofind-paper focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:border-cofind-rule disabled:hover:bg-cofind-surface"
            >
              <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M10 3.5L5.5 8l4.5 4.5" />
              </svg>
              Sebelumnya
            </button>
            <button
              type="button"
              disabled={pagination.page >= pagination.total_pages}
              onClick={() => onPageChange?.(pagination.page + 1)}
              className="inline-flex min-h-[40px] cursor-pointer items-center gap-1.5 rounded-control border border-cofind-rule bg-cofind-surface px-3 text-sm font-medium text-cofind-ink transition-colors duration-200 hover:border-cofind-primary hover:bg-cofind-paper focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:border-cofind-rule disabled:hover:bg-cofind-surface"
            >
              Berikutnya
              <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M6 3.5L10.5 8 6 12.5" />
              </svg>
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}