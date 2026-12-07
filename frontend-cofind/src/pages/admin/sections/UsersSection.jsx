import React from 'react';
import AdminTable from '../../../components/admin/AdminTable';
import { adminSectionElementId } from '../../../config/adminNav';
import { BTN_DANGER, BTN_PRIMARY } from '../styles';
import { SectionHeader, StatusChip, Toolbar } from '../ui';

function userColumns({ openEditModal, handleDelete }) {
  return [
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
          <button type="button" onClick={() => openEditModal(row)} className={BTN_PRIMARY}>
            Edit
          </button>
          <button
            type="button"
            onClick={() => handleDelete(row.id, row.username)}
            className={BTN_DANGER}
          >
            Hapus
          </button>
        </div>
      ),
    },
  ];
}

/** Tab Users: kelola akun dan role admin. `users` = hasil useUsersAdmin. */
export default function UsersSection({ users }) {
  const { list } = users;
  return (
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
              onClick={users.openCreateModal}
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
          search={users.search}
          onSearchChange={users.setSearch}
          placeholder="Cari nama, username, atau email..."
          summary={list.pagination ? `${list.pagination.total} user` : undefined}
          filters={
            <select
              aria-label="Filter role"
              value={users.roleFilter}
              onChange={(event) => users.setRoleFilter(event.target.value)}
              className="min-h-[44px] cursor-pointer rounded-control border border-cofind-rule bg-cofind-paper px-3 text-sm text-cofind-ink transition-colors duration-200 hover:border-cofind-secondary focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary"
            >
              <option value="">Semua role</option>
              <option value="admin">Admin</option>
              <option value="user">User</option>
            </select>
          }
        />
        <AdminTable
          columns={userColumns(users)}
          rows={list.items}
          loading={list.loading}
          error={list.error}
          pagination={list.pagination}
          onPageChange={(p) => list.load(p, users.search, users.roleFilter)}
          emptyMessage="Belum ada user yang cocok dengan filter."
        />
      </div>
    </>
  );
}
