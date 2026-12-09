import { useEffect, useState } from 'react';
import { adminService } from '../../services/adminService';
import { DEFAULT_SHOP_FORM, shopFormFromRecord, shopPayloadFromForm } from '../../utils/adminCoffeeShop';
import { useAdminList } from './useAdminList';

const fetchShops = (page = 1, search = '', missingProsConsOnly = false) => {
  const params = { page, per_page: 8, search };
  if (missingProsConsOnly) {
    params.pros_cons = 'missing';
  }
  return adminService.getShops(params);
};

const GENERIC_ERROR = 'Terjadi kesalahan. Silakan coba lagi.';

/**
 * Tab Coffee Shop: daftar + filter pros/cons, modal tambah/edit toko, editor fasilitas,
 * generate ulang pros/cons, dan hapus toko.
 */
export function useShopsAdmin({ isAdmin, activeSection, showFeedback, loadDashboard }) {
  const list = useAdminList(fetchShops);
  const [search, setSearch] = useState('');
  const [prosConsMissingOnly, setProsConsMissingOnly] = useState(false);
  const [prosConsRefreshingId, setProsConsRefreshingId] = useState(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState('create');
  const [form, setForm] = useState(DEFAULT_SHOP_FORM);
  const [submitting, setSubmitting] = useState(false);

  const [facilityEditorOpen, setFacilityEditorOpen] = useState(false);
  const [facilityEditorShop, setFacilityEditorShop] = useState(null);
  const [facilityEntry, setFacilityEntry] = useState(null);
  const [facilityEditorLoading, setFacilityEditorLoading] = useState(false);
  const [facilityEditorSubmitting, setFacilityEditorSubmitting] = useState(false);

  const { load } = list;
  useEffect(() => {
    if (!isAdmin || activeSection !== 'facilities') return;
    load(1, search, prosConsMissingOnly);
  }, [isAdmin, activeSection, search, prosConsMissingOnly, load]);

  const currentPage = () => list.pagination?.page || 1;
  const reloadAfterChange = () =>
    Promise.all([list.load(currentPage(), search, prosConsMissingOnly), loadDashboard()]);
  const reloadSilently = () => list.loadSilently(currentPage(), search, prosConsMissingOnly);

  const openCreateModal = () => {
    setModalMode('create');
    setForm(DEFAULT_SHOP_FORM);
    setModalOpen(true);
  };

  const openEditModal = (shop) => {
    setModalMode('edit');
    setForm(shopFormFromRecord(shop));
    setModalOpen(true);
  };

  const closeModal = () => {
    setForm(DEFAULT_SHOP_FORM);
    setModalOpen(false);
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    try {
      const payload = shopPayloadFromForm(form, modalMode);

      if (modalMode === 'create') {
        await adminService.createShop(payload);
        showFeedback('success', 'Coffee shop berhasil ditambahkan.');
      } else {
        await adminService.updateShop(form.place_id, payload);
        showFeedback('success', 'Coffee shop berhasil diperbarui.');
      }
      closeModal();
      await reloadAfterChange();
    } catch (error) {
      showFeedback('error', error?.message || GENERIC_ERROR);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (placeId, name) => {
    if (!window.confirm(`Hapus coffee shop "${name}"?

Data review dan fasilitas terkait juga akan dihapus. Tindakan ini tidak dapat dibatalkan.`)) return;
    try {
      await adminService.deleteShop(placeId);
      showFeedback('success', 'Coffee shop berhasil dihapus.');
      await reloadAfterChange();
    } catch (error) {
      showFeedback('error', error?.message || GENERIC_ERROR);
    }
  };

  const handleRefreshProsCons = async (row) => {
    if (!row?.place_id) return;
    setProsConsRefreshingId(row.place_id);
    try {
      const data = await adminService.refreshShopProsCons(row.place_id);
      if (data?.status === 'skipped') {
        showFeedback('error', data.message || 'Generate pros/cons dilewati.');
      } else {
        showFeedback('success', data.message || 'Pros & cons diperbarui.');
      }
      await reloadSilently();
    } catch (error) {
      showFeedback('error', error?.message || GENERIC_ERROR);
    } finally {
      setProsConsRefreshingId(null);
    }
  };

  const openFacilityEditor = async (shop) => {
    setFacilityEditorOpen(true);
    setFacilityEditorShop(shop);
    setFacilityEntry(null);
    setFacilityEditorLoading(true);
    try {
      const result = await adminService.getFacilityEntry(shop.place_id);
      setFacilityEntry(result.item || {});
    } catch (error) {
      showFeedback('error', error?.message || GENERIC_ERROR);
      setFacilityEditorOpen(false);
    } finally {
      setFacilityEditorLoading(false);
    }
  };

  const closeFacilityEditor = () => {
    setFacilityEditorOpen(false);
    setFacilityEditorShop(null);
    setFacilityEntry(null);
  };

  const handleSaveFacilityEditor = async (entry) => {
    if (!facilityEditorShop?.place_id) return;
    setFacilityEditorSubmitting(true);
    try {
      await adminService.updateFacilityEntry(facilityEditorShop.place_id, { item: entry });
      showFeedback('success', 'Fasilitas berhasil diperbarui.');
      closeFacilityEditor();
      await reloadSilently();
    } catch (error) {
      showFeedback('error', error.message || 'Gagal menyimpan fasilitas.');
    } finally {
      setFacilityEditorSubmitting(false);
    }
  };

  return {
    list,
    search,
    setSearch,
    prosConsMissingOnly,
    setProsConsMissingOnly,
    prosConsRefreshingId,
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
    handleRefreshProsCons,
    facilityEditor: {
      open: facilityEditorOpen,
      shop: facilityEditorShop,
      entry: facilityEntry,
      loading: facilityEditorLoading,
      submitting: facilityEditorSubmitting,
    },
    openFacilityEditor,
    closeFacilityEditor,
    handleSaveFacilityEditor,
  };
}
