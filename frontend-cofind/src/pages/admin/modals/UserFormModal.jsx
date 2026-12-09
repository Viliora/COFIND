import React from 'react';
import AdminModal from '../../../components/admin/AdminModal';
import { FORM_CONTROL, FORM_LABEL } from '../styles';
import { ModalActions } from '../ui';

/** Modal tambah/edit user. `users` = hasil useUsersAdmin. */
export default function UserFormModal({ users }) {
  const { form, setForm, modalMode } = users;
  const isCreate = modalMode === 'create';
  const bindField = (key) => (event) => setForm((prev) => ({ ...prev, [key]: event.target.value }));

  return (
    <AdminModal
      isOpen={users.modalOpen}
      title={isCreate ? 'Tambah User Baru' : 'Edit User'}
      onClose={users.closeModal}
      maxWidth="max-w-2xl"
    >
      <form onSubmit={users.handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className={FORM_LABEL}>
              Username {isCreate ? <span className="text-red-500 dark:text-red-400">*</span> : null}
            </label>
            <input
              type="text"
              required={isCreate}
              value={form.username}
              onChange={bindField('username')}
              className={FORM_CONTROL}
            />
          </div>
          <div>
            <label className={FORM_LABEL}>Nama lengkap</label>
            <input
              type="text"
              value={form.full_name}
              onChange={bindField('full_name')}
              className={FORM_CONTROL}
            />
          </div>
        </div>

        {isCreate ? (
          <div>
            <label className={FORM_LABEL}>
              Password <span className="text-red-500 dark:text-red-400">*</span>
            </label>
            <input
              type="password"
              required
              minLength={6}
              value={form.password}
              onChange={bindField('password')}
              placeholder="Min. 6 karakter"
              className={FORM_CONTROL}
            />
          </div>
        ) : (
          <div className="space-y-1">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={FORM_LABEL}>Password baru</label>
                <input
                  type="password"
                  minLength={6}
                  autoComplete="new-password"
                  value={form.password}
                  onChange={bindField('password')}
                  placeholder="Kosongkan jika tidak diubah"
                  className={FORM_CONTROL}
                />
              </div>
              <div>
                <label className={FORM_LABEL}>Konfirmasi password</label>
                <input
                  type="password"
                  minLength={6}
                  autoComplete="new-password"
                  value={form.password_confirm}
                  onChange={bindField('password_confirm')}
                  placeholder="Ulangi password baru"
                  className={FORM_CONTROL}
                />
              </div>
            </div>
            <p className="text-xs text-stone-500">Minimal 6 karakter. Isi kedua kolom hanya jika ingin mengganti password.</p>
          </div>
        )}

        <div>
          <label className={FORM_LABEL}>Role</label>
          <select
            value={form.is_admin ? 'admin' : 'user'}
            onChange={(event) => setForm((prev) => ({ ...prev, is_admin: event.target.value === 'admin' }))}
            className={FORM_CONTROL}
          >
            <option value="user">User</option>
            <option value="admin">Admin</option>
          </select>
          <p className="mt-1 text-xs text-stone-500">
            Admin dapat mengakses dashboard admin.
          </p>
        </div>

        <ModalActions
          onCancel={users.closeModal}
          submitting={users.submitting}
          submitLabel={isCreate ? 'Buat Akun' : 'Simpan perubahan'}
        />
      </form>
    </AdminModal>
  );
}
