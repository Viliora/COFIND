import { useEffect, useState } from 'react';
import { API_BASE } from '../../config/apiBase.js';
import { authService } from '../../services/authService';

/**
 * Dua daftar simpanan pengguna dengan alur yang sama: favorit dan rencana kunjungan.
 * Endpoint, kunci localStorage tamu, dan semua teks per daftar ada di sini.
 */
const SAVED_LISTS = {
  favorite: {
    statusPath: 'favorite-status',
    statusField: 'is_favorite',
    guestStorageKey: 'favoriteShops',
    collectionPath: 'favorites',
    added: 'Ditambahkan ke favorit!',
    removed: 'Dihapus dari favorit',
    addFailed: 'Gagal menambahkan ke favorit',
    removeFailed: 'Gagal menghapus dari favorit',
    unexpectedError: 'Terjadi kesalahan saat mengubah favorit',
    statusLog: '[ShopDetail] Error checking favorite status:',
    toggleLog: '[ShopDetail] Error toggling favorite:',
  },
  wantToVisit: {
    statusPath: 'want-to-visit-status',
    statusField: 'is_want_to_visit',
    guestStorageKey: 'wantToVisitShops',
    collectionPath: 'want-to-visit',
    added: 'Ditambahkan ke rencana kunjungan!',
    removed: 'Dihapus dari rencana kunjungan',
    addFailed: 'Gagal menambahkan ke rencana kunjungan',
    removeFailed: 'Gagal menghapus dari rencana kunjungan',
    unexpectedError: 'Terjadi kesalahan saat mengubah rencana kunjungan',
    statusLog: '[ShopDetail] Error checking want-to-visit status:',
    toggleLog: '[ShopDetail] Error toggling want to visit:',
  },
};
const KINDS = ['favorite', 'wantToVisit'];

const JSON_HEADERS = { 'Content-Type': 'application/json' };

/**
 * Status dan tombol favorit / rencana kunjungan untuk satu coffee shop.
 * Pengguna login: status dari backend, toggle optimistis lalu dikembalikan bila gagal.
 * Tamu: status dibaca dari localStorage; toggle memanggil `requireLogin(kind)`.
 */
export function useSavedToggles({ placeId, isAuthenticated, user, notify, requireLogin }) {
  const [saved, setSaved] = useState({ favorite: false, wantToVisit: false });
  const setSavedFlag = (kind, value) => setSaved((prev) => ({ ...prev, [kind]: value }));

  useEffect(() => {
    const checkSavedStatus = async () => {
      const pid = placeId;
      if (!pid) return;

      if (isAuthenticated && user?.id) {
        const uid = Number(user.id);
        for (const kind of KINDS) {
          const list = SAVED_LISTS[kind];
          try {
            const response = await fetch(
              `${API_BASE}/api/coffeeshops/${encodeURIComponent(pid)}/${list.statusPath}?user_id=${uid}`,
              { headers: authService.getAuthHeaders() },
            );
            if (response.ok) {
              const payload = await response.json();
              setSavedFlag(kind, !!payload?.[list.statusField]);
            } else {
              setSavedFlag(kind, false);
            }
          } catch (err) {
            console.error(list.statusLog, err);
            setSavedFlag(kind, false);
          }
        }
        return;
      }

      for (const kind of KINDS) {
        const guestList = JSON.parse(localStorage.getItem(SAVED_LISTS[kind].guestStorageKey) || '[]');
        setSavedFlag(kind, guestList.includes(pid));
      }
    };

    checkSavedStatus();
  }, [placeId, isAuthenticated, user?.id]);

  const toggle = async (kind) => {
    if (!isAuthenticated || !user?.id) {
      requireLogin(kind);
      return;
    }

    const pid = placeId;
    if (!pid) {
      notify('error', 'Data toko belum siap. Tunggu sebentar lalu coba lagi.');
      return;
    }
    const uid = Number(user.id);
    const list = SAVED_LISTS[kind];
    const wasSaved = saved[kind];

    setSavedFlag(kind, !wasSaved);
    notify(wasSaved ? 'removed' : 'added', wasSaved ? list.removed : list.added);

    try {
      const response = wasSaved
        ? await fetch(`${API_BASE}/api/${list.collectionPath}/${encodeURIComponent(pid)}`, {
          method: 'DELETE',
          headers: authService.getAuthHeaders(JSON_HEADERS),
          body: JSON.stringify({ user_id: uid }),
        })
        : await fetch(`${API_BASE}/api/${list.collectionPath}`, {
          method: 'POST',
          headers: authService.getAuthHeaders(JSON_HEADERS),
          body: JSON.stringify({ user_id: uid, place_id: pid }),
        });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        setSavedFlag(kind, wasSaved);
        notify('error', payload.message || (wasSaved ? list.removeFailed : list.addFailed));
      }
    } catch (err) {
      console.error(list.toggleLog, err);
      setSavedFlag(kind, wasSaved);
      notify('error', list.unexpectedError);
    }
  };

  return {
    isFavorite: saved.favorite,
    isWantToVisit: saved.wantToVisit,
    toggleFavorite: () => toggle('favorite'),
    toggleWantToVisit: () => toggle('wantToVisit'),
  };
}
