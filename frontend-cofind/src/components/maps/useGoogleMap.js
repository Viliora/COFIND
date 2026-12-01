import { useEffect, useRef, useState } from 'react';
import { GOOGLE_MAPS_API_KEY, googleMapsConfigured } from '../../config/mapsEnv';
import { loadGoogleMaps } from '../../utils/googleMapsLoader';

/**
 * Buat satu instance Google Map di dalam `containerRef`.
 * status: 'nokey' | 'loading' | 'ready' | 'error'
 * `options` hanya dibaca saat peta dibuat; pembaruan marker dilakukan komponen pemanggil.
 */
export function useGoogleMap(containerRef, options) {
  const optionsRef = useRef(options);
  const [state, setState] = useState({
    map: null,
    maps: null,
    status: googleMapsConfigured ? 'loading' : 'nokey',
  });

  useEffect(() => {
    if (!googleMapsConfigured) return undefined;
    let cancelled = false;
    let instance = null;
    let mapsApi = null;

    loadGoogleMaps(GOOGLE_MAPS_API_KEY)
      .then((maps) => {
        if (cancelled || !containerRef.current) return;
        mapsApi = maps;
        instance = new maps.Map(containerRef.current, {
          zoom: 14,
          zoomControl: true,
          streetViewControl: false,
          mapTypeControl: false,
          fullscreenControl: false,
          clickableIcons: false,
          gestureHandling: 'cooperative',
          ...optionsRef.current,
        });
        setState({ map: instance, maps, status: 'ready' });
      })
      .catch(() => {
        if (!cancelled) setState({ map: null, maps: null, status: 'error' });
      });

    return () => {
      cancelled = true;
      if (instance && mapsApi) mapsApi.event.clearInstanceListeners(instance);
    };
  }, [containerRef]);

  return state;
}

/** Sesuaikan viewport ke titik-titik; satu titik → center + zoom tetap, zoom dibatasi `maxZoom`. */
export function fitMapToPoints(map, maps, points, { padding = 48, maxZoom = 15, singleZoom = 14 } = {}) {
  if (!map || !maps || !points.length) return;
  if (points.length === 1) {
    map.setCenter(points[0]);
    map.setZoom(singleZoom);
    return;
  }
  const bounds = new maps.LatLngBounds();
  points.forEach((p) => bounds.extend(p));
  map.fitBounds(bounds, padding);
  maps.event.addListenerOnce(map, 'idle', () => {
    if ((map.getZoom() || 0) > maxZoom) map.setZoom(maxZoom);
  });
}
