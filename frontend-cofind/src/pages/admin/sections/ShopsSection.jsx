import React from 'react';
import AdminTable from '../../../components/admin/AdminTable';
import { adminSectionElementId } from '../../../config/adminNav';
import { BTN_DANGER, BTN_OUTLINE, BTN_PRIMARY, formatDate } from '../styles';
import { SectionHeader, StatusChip, Toolbar } from '../ui';

function shopColumns(shops) {
  const { prosConsRefreshingId } = shops;
  return [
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
            onClick={() => shops.handleRefreshProsCons(row)}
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
          <button type="button" onClick={() => shops.openEditModal(row)} className={BTN_PRIMARY}>
            Edit
          </button>
          <button type="button" onClick={() => shops.openFacilityEditor(row)} className={BTN_OUTLINE}>
            Edit fasilitas
          </button>
          <button
            type="button"
            onClick={() => shops.handleDelete(row.place_id, row.name)}
            className={BTN_DANGER}
          >
            Hapus
          </button>
        </div>
      ),
    },
  ];
}

function ProsConsMissingToggle({ pressed, onToggle }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onToggle}
      className={`inline-flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-control border px-4 py-2 text-sm font-medium shadow-cofind-sm transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-2 ${
        pressed
          ? 'border-cofind-primary bg-cofind-primary text-cofind-on-primary hover:bg-cofind-primary-hover'
          : 'border-cofind-rule bg-cofind-surface text-cofind-ink hover:border-cofind-primary hover:bg-cofind-paper'
      }`}
    >
      <span
        aria-hidden="true"
        className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border ${
          pressed
            ? 'border-cofind-on-primary bg-cofind-primary'
            : 'border-cofind-muted bg-cofind-surface'
        }`}
      >
        {pressed ? (
          <svg viewBox="0 0 16 16" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M3.5 8.5l3 3 6-7" />
          </svg>
        ) : null}
      </span>
      Hanya belum punya pros/cons
    </button>
  );
}

/** Tab Coffee Shop: data toko, fasilitas, dan pros/cons. `shops` = hasil useShopsAdmin. */
export default function ShopsSection({ shops }) {
  const { list } = shops;
  return (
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
              onClick={shops.openCreateModal}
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
          search={shops.search}
          onSearchChange={shops.setSearch}
          placeholder="Cari nama atau alamat coffee shop..."
          summary={list.pagination ? `${list.pagination.total} coffee shop` : undefined}
          filters={(
            <ProsConsMissingToggle
              pressed={shops.prosConsMissingOnly}
              onToggle={() => shops.setProsConsMissingOnly((prev) => !prev)}
            />
          )}
        />
        <AdminTable
          columns={shopColumns(shops)}
          rows={list.items}
          loading={list.loading}
          error={list.error}
          pagination={list.pagination}
          onPageChange={(p) => list.load(p, shops.search, shops.prosConsMissingOnly)}
          emptyMessage="Belum ada coffee shop yang cocok."
        />
      </div>
    </>
  );
}
