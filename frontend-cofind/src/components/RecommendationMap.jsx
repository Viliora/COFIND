import React, { useEffect, useMemo, useRef } from 'react';
import { formatDistanceKm, parseShopLatLng, distanceKmFromUser } from '../utils/geo';
import { DEFAULT_MAP_CENTER } from '../config/mapsEnv';
import { fitMapToPoints, useGoogleMap } from './maps/useGoogleMap';
import { trackEvent } from '../services/eventTracker';
import { buildInfoContent } from './maps/infoContent';
import MapFrame from './maps/MapFrame';

/** Warna marker dibaca dari token CSS supaya ikut mode gelap. */
function readBrandColors() {
  const css = getComputedStyle(document.documentElement);
  const read = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
  return {
    primary: read('--cofind-primary', '#5c3d2e'),
    onPrimary: read('--cofind-on-primary', '#faf6f0'),
    secondary: read('--cofind-secondary', '#1f6b5c'),
    onSecondary: read('--cofind-on-secondary', '#f5faf8'),
  };
}

function markerKey(shop, rank) {
  return shop.place_id || `${shop.name}-${rank}`;
}

function markerAppearance(maps, colors, active) {
  return {
    icon: {
      path: maps.SymbolPath.CIRCLE,
      scale: active ? 17 : 14,
      fillColor: active ? colors.secondary : colors.primary,
      fillOpacity: 1,
      strokeWeight: 2,
      strokeColor: '#ffffff',
    },
    zIndex: active ? 20 : 10,
    labelColor: active ? colors.onSecondary : colors.onPrimary,
  };
}

/**
 * Peta modal rekomendasi (Google Maps JavaScript API).
 * Marker bernomor = peringkat rekomendasi; titik biru = lokasi pengguna.
 * `activeKey` menyorot satu marker; `onSelect(key)` dipanggil saat marker diklik.
 * Key dibaca dari VITE_GOOGLE_MAPS_API_KEY (frontend-cofind/.env atau env Vercel).
 */
export default function RecommendationMap({
  userLocation,
  shops = [],
  activeKey = null,
  onSelect = null,
  className = 'h-full w-full',
}) {
  const containerRef = useRef(null);
  const markersRef = useRef(new Map());
  const colorsRef = useRef(null);
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  const { map, maps, status } = useGoogleMap(containerRef, {
    center: userLocation || DEFAULT_MAP_CENTER,
  });

  const shopsWithCoords = useMemo(
    () =>
      shops
        .map((shop, index) => {
          const coords = parseShopLatLng(shop);
          if (!coords) return null;
          const rank = typeof shop._mapRank === 'number' ? shop._mapRank : index;
          return {
            shop,
            coords,
            rank,
            key: markerKey(shop, rank),
            distanceKm: distanceKmFromUser(userLocation, shop),
          };
        })
        .filter(Boolean),
    [shops, userLocation],
  );

  // Bangun marker saat data berubah; sorotan aktif diperbarui di efek terpisah (tanpa fitBounds ulang).
  useEffect(() => {
    if (!map || !maps) return undefined;
    const colors = readBrandColors();
    colorsRef.current = colors;
    const overlays = [];
    const infoWindow = new maps.InfoWindow();
    const points = [];
    markersRef.current = new Map();

    if (userLocation) {
      overlays.push(
        new maps.Marker({
          map,
          position: userLocation,
          title: 'Lokasi Anda',
          zIndex: 1,
          icon: {
            path: maps.SymbolPath.CIRCLE,
            scale: 8,
            fillColor: '#2563eb',
            fillOpacity: 1,
            strokeWeight: 3,
            strokeColor: '#ffffff',
          },
        }),
      );
      points.push(userLocation);
    }

    shopsWithCoords.forEach(({ shop, coords, rank, key, distanceKm }) => {
      const look = markerAppearance(maps, colors, false);
      const marker = new maps.Marker({
        map,
        position: coords,
        title: shop.name,
        icon: look.icon,
        zIndex: look.zIndex,
        label: { text: String(rank + 1), color: look.labelColor, fontSize: '12px', fontWeight: '700' },
      });
      marker.addListener('click', () => {
        onSelectRef.current?.(key);
        infoWindow.setContent(
          buildInfoContent({
            title: shop.name,
            lines: [
              distanceKm != null
                ? {
                    text: `± ${formatDistanceKm(distanceKm)} dari Anda`,
                    style: 'font-size:11px;margin-top:4px;color:#1f6b5c;font-weight:600;',
                  }
                : null,
              { text: shop.address || 'Pontianak' },
            ],
            userLocation,
            destination: coords,
            onRouteClick: () =>
              trackEvent('directions_click', { place_id: shop.place_id, source: 'rec_popup' }),
          }),
        );
        infoWindow.open({ map, anchor: marker });
      });
      markersRef.current.set(key, { marker, rank, coords });
      overlays.push(marker);
      points.push(coords);
    });

    if (points.length) fitMapToPoints(map, maps, points);

    return () => {
      infoWindow.close();
      overlays.forEach((o) => {
        maps.event.clearInstanceListeners(o);
        o.setMap(null);
      });
      markersRef.current = new Map();
    };
  }, [map, maps, shopsWithCoords, userLocation]);

  useEffect(() => {
    if (!map || !maps || !colorsRef.current) return;
    markersRef.current.forEach(({ marker, rank }, key) => {
      const look = markerAppearance(maps, colorsRef.current, key === activeKey);
      marker.setIcon(look.icon);
      marker.setZIndex(look.zIndex);
      marker.setLabel({ text: String(rank + 1), color: look.labelColor, fontSize: '12px', fontWeight: '700' });
    });
    const active = activeKey ? markersRef.current.get(activeKey) : null;
    if (active && !map.getBounds()?.contains(active.coords)) map.panTo(active.coords);
  }, [map, maps, activeKey, shopsWithCoords]);

  return <MapFrame containerRef={containerRef} status={status} className={className} />;
}
