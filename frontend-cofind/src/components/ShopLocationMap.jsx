import React, { useEffect, useMemo, useRef } from 'react';
import { parseShopLatLng } from '../utils/geo';
import { trackEvent } from '../services/eventTracker';
import { googleMapsDirectionsUrl } from '../utils/mapDirections';
import { useGoogleMap } from './maps/useGoogleMap';
import { buildInfoContent } from './maps/infoContent';
import MapFrame from './maps/MapFrame';

/**
 * Peta lokasi satu toko (halaman detail) — Google Maps JavaScript API.
 * Tidak menampilkan apa pun bila toko belum punya koordinat.
 */
export default function ShopLocationMap({ shop, className = '' }) {
  const coords = useMemo(
    () => parseShopLatLng(shop),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [shop?.latitude, shop?.longitude, shop?.lat, shop?.lng],
  );
  const containerRef = useRef(null);
  const { map, maps, status } = useGoogleMap(containerRef, {
    center: coords || undefined,
    zoom: 16,
  });

  useEffect(() => {
    if (!map || !maps || !coords) return undefined;
    map.setCenter(coords);
    const marker = new maps.Marker({ map, position: coords, title: shop?.name || 'Coffee shop' });
    const infoWindow = new maps.InfoWindow({
      content: buildInfoContent({
        title: shop?.name,
        lines: shop?.address ? [{ text: shop.address }] : [],
        destination: coords,
        onRouteClick: () =>
          trackEvent('directions_click', { place_id: shop?.place_id, source: 'detail_popup' }),
      }),
    });
    marker.addListener('click', () => infoWindow.open({ map, anchor: marker }));
    return () => {
      infoWindow.close();
      maps.event.clearInstanceListeners(marker);
      marker.setMap(null);
    };
  }, [map, maps, coords, shop?.name, shop?.address, shop?.place_id]);

  if (!coords) return null;

  const directionsUrl = googleMapsDirectionsUrl(null, coords);

  return (
    <section aria-label="Lokasi di peta" className={className}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="font-display text-lg font-bold text-cofind-ink dark:text-gray-100 sm:text-xl">
          Lokasi
        </h2>
        {directionsUrl ? (
          <a
            href={directionsUrl}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => trackEvent('directions_click', { place_id: shop?.place_id, source: 'detail_link' })}
            className="text-sm font-medium text-cofind-secondary hover:underline"
          >
            Petunjuk arah ➡
          </a>
        ) : null}
      </div>
      <MapFrame
        containerRef={containerRef}
        status={status}
        className="h-64 w-full rounded-panel border border-cofind-rule shadow-cofind-sm dark:border-zinc-700 sm:h-80"
      />
    </section>
  );
}
