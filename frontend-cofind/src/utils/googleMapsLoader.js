/**
 * Pemuat Google Maps JavaScript API — satu script untuk seluruh aplikasi.
 * Semua komponen peta (modal rekomendasi, beranda, detail toko) memakai promise yang sama,
 * jadi script tidak dimuat berulang walau beberapa peta tampil bersamaan.
 */

const CALLBACK_NAME = '__cofindGoogleMapsReady';

let loadPromise = null;

export function loadGoogleMaps(apiKey) {
  if (typeof window === 'undefined') {
    return Promise.reject(new Error('Google Maps hanya tersedia di browser.'));
  }
  if (window.google?.maps?.Map) {
    return Promise.resolve(window.google.maps);
  }
  if (loadPromise) return loadPromise;

  loadPromise = new Promise((resolve, reject) => {
    const fail = (message) => {
      loadPromise = null;
      reject(new Error(message));
    };

    window[CALLBACK_NAME] = async () => {
      try {
        // loading=async: kelas peta dimuat lewat importLibrary.
        if (typeof window.google.maps.importLibrary === 'function') {
          await Promise.all([
            window.google.maps.importLibrary('maps'),
            window.google.maps.importLibrary('marker'),
          ]);
        }
        resolve(window.google.maps);
      } catch (err) {
        fail(err?.message || 'Gagal memuat pustaka Google Maps.');
      }
    };

    const params = new URLSearchParams({
      key: apiKey,
      callback: CALLBACK_NAME,
      loading: 'async',
      v: 'weekly',
    });
    const script = document.createElement('script');
    script.src = `https://maps.googleapis.com/maps/api/js?${params.toString()}`;
    script.async = true;
    script.defer = true;
    script.onerror = () => fail('Script Google Maps gagal dimuat (cek koneksi atau API key).');
    document.head.appendChild(script);
  });

  return loadPromise;
}
