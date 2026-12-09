import { useEffect, useState } from 'react';
import {
  LOCATION_CONSENT_DECLINED,
  LOCATION_CONSENT_GRANTED,
  readLocationConsent,
  writeLocationConsent,
} from '../../utils/locationConsent';

const GEOLOCATION_OPTIONS = { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 };

/**
 * Lokasi pengguna (Geolocation API), radius peta, dan persetujuan lokasi dari notifikasi sticky.
 * Dipakai peta beranda dan alur rekomendasi (jarak ke coffee shop).
 */
export function useUserLocation() {
  const [userLocation, setUserLocation] = useState(null);
  const [radiusMeters, setRadiusMeters] = useState(2000);
  const [locationLoading, setLocationLoading] = useState(false);
  const [locationError, setLocationError] = useState(null);
  /** 'granted' | 'declined' | null (belum dijawab). */
  const [locationConsent, setLocationConsent] = useState(readLocationConsent);
  const [consentError, setConsentError] = useState('');

  /** Minta lokasi sekarang; resolve {lat, lng} atau reject dengan pesan yang ramah pengguna. */
  const requestLocation = () => {
    setLocationError(null);
    setLocationLoading(true);
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        const message = 'Browser tidak mendukung geolokasi.';
        setLocationError(message);
        setLocationLoading(false);
        reject(new Error(message));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const loc = { lat: pos.coords.latitude, lng: pos.coords.longitude };
          setUserLocation(loc);
          setLocationError(null);
          setLocationLoading(false);
          resolve(loc);
        },
        (err) => {
          const message = err.code === 1
            ? 'Akses lokasi ditolak. Izinkan lokasi di pengaturan browser.'
            : 'Tidak dapat mengambil lokasi. Coba lagi.';
          setLocationError(message);
          setLocationLoading(false);
          reject(new Error(message));
        },
        GEOLOCATION_OPTIONS,
      );
    });
  };

  const updateLocationConsent = (value) => {
    writeLocationConsent(value);
    setLocationConsent(value);
  };

  // Pengguna yang sudah menyetujui: ambil lokasi diam-diam saat beranda dibuka
  // (tanpa notifikasi). Jika izin browser dicabut, kembali ke mode "tanya per permintaan".
  useEffect(() => {
    if (locationConsent !== LOCATION_CONSENT_GRANTED) return;
    requestLocation().catch(() => {
      updateLocationConsent(LOCATION_CONSENT_DECLINED);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return {
    userLocation,
    radiusMeters,
    setRadiusMeters,
    locationLoading,
    locationError,
    setLocationError,
    locationConsent,
    consentError,
    requestLocation,
    updateLocationConsent,
    /** Untuk tombol lokasi di peta: kegagalan cukup tampil sebagai locationError. */
    getCurrentLocation: () => {
      requestLocation().catch(() => {});
    },
    acceptConsent: async () => {
      setConsentError('');
      try {
        await requestLocation();
        updateLocationConsent(LOCATION_CONSENT_GRANTED);
      } catch (err) {
        setConsentError(err?.message || 'Tidak dapat mengambil lokasi.');
      }
    },
    declineConsent: () => {
      setConsentError('');
      updateLocationConsent(LOCATION_CONSENT_DECLINED);
    },
  };
}
