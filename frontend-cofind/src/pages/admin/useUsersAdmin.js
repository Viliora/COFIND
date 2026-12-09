import { useEffect, useState } from 'react';
import { adminService } from '../../services/adminService';
import { useAdminList } from './useAdminList';

const DEFAULT_USER_FORM = {
  id: null,
  email: '',
  username: '',
  password: '',
  password_confirm: '',
  full_name: '',
  phone: '',
  bio: '',
  is_admin: false,
  is_active: true,
};

const fetchUsers = (page = 1, search = '', role = '') =>
  adminService.getUsers({ page, per_page: 8, search, role });

function userFormFromRecord(user) {
  return {
    id: user.id,
    email: user.email || '',
    username: user.username || '',
    password: '',
    password_confirm: '',
    full_name: user.full_name || '',
    phone: user.phone || '',
    bio: user.bio || '',
    is_admin: !!user.is_admin,
    is_active: !!user.is_active,
  };
}

/** Tab Users: daftar + filter, modal tambah/edit, dan hapus user. */
export function useUsersAdmin({ isAdmin, activeSection, showFeedback, loadDashboard }) {
  const list = useAdminList(fetchUsers);
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');

  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState('edit');
  const [form, setForm] = useState(DEFAULT_USER_FORM);
  const [submitting, setSubmitting] = useState(false);

  const { load } = list;
  useEffect(() => {
    if (!isAdmin || activeSection !== 'users') return;
    load(1, search, roleFilter);
  }, [isAdmin, activeSection, search, roleFilter, load]);

  // Muat ulang dengan pencarian/filter yang sedang aktif agar tabel sesuai kotak filter.
  const reloadAfterChange = () =>
    Promise.all([list.load(list.pagination?.page || 1, search, roleFilter), loadDashboard()]);

  const openCreateModal = () => {
    setModalMode('create');
    setForm(DEFAULT_USER_FORM);
    setModalOpen(true);
  };

  const openEditModal = (user) => {
    setModalMode('edit');
    setForm(userFormFromRecord(user));
    setModalOpen(true);
  };

  const closeModal = () => {
    setForm(DEFAULT_USER_FORM);
    setModalOpen(false);
  };

  const createUser = async () => {
    const username = (form.username || '').trim();
    const emailSlug = username.replace(/[^a-zA-Z0-9._-]/g, '').toLowerCase() || 'user';
    await adminService.createUser({
      username,
      email: `${emailSlug}.${Date.now()}@cofind.local`,
      password: form.password,
      full_name: form.full_name,
      is_admin: form.is_admin,
    });
    showFeedback('success', 'User baru berhasil dibuat.');
  };

  const updateUser = async () => {
    const password = (form.password || '').trim();
    const passwordConfirm = (form.password_confirm || '').trim();
    if (password || passwordConfirm) {
      if (password.length < 6) {
        throw new Error('Password baru minimal 6 karakter.');
      }
      if (password !== passwordConfirm) {
        throw new Error('Konfirmasi password tidak sama.');
      }
    }
    const payload = {
      username: form.username,
      full_name: form.full_name,
      is_admin: form.is_admin,
      is_active: form.is_active,
    };
    if (password) {
      payload.password = password;
    }
    await adminService.updateUser(form.id, payload);
    showFeedback(
      'success',
      password ? 'User dan password berhasil diperbarui.' : 'User berhasil diperbarui.',
    );
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    try {
      if (modalMode === 'create') {
        await createUser();
      } else {
        await updateUser();
      }
      closeModal();
      await reloadAfterChange();
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (userId, username) => {
    if (!window.confirm(`Hapus user "${username}"?

Semua data terkait (review, favorit, sesi) akan ikut dihapus. Tindakan ini tidak dapat dibatalkan.`)) return;
    try {
      await adminService.deleteUser(userId);
      showFeedback('success', `User "${username}" berhasil dihapus.`);
      await reloadAfterChange();
    } catch (error) {
      showFeedback('error', error?.message || 'Terjadi kesalahan. Silakan coba lagi.');
    }
  };

  return {
    list,
    search,
    setSearch,
    roleFilter,
    setRoleFilter,
    modalOpen,
    modalMode,
    form,
    setForm,
    submitting,
    openCreateModal,
    openEditModal,
    closeModal,
    handleSubmit,
    handleDelete,
  };
}
