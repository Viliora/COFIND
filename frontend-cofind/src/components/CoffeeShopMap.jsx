import React, { useEffect, useMemo, useRef } from 'react';
import { DEFAULT_MAP_CENTER } from '../config/mapsEnv';
import { fitMapToPoints, useGoogleMap } from './maps/useGoogleMap';
import { trackEvent } from '../services/eventTracker';
import { buildInfoContent } from './maps/infoContent';
import MapFrame from './maps/MapFrame';

function formatRadius(m) {
  if (m >= 1000) return `${(m / 1000).toFixed(1)} km`;
  return `${m} m`;
}

/** Marker toko + lingkaran radius + titik lokasi pengguna di atas satu instance Google Map. */
function useShopMarkers({ map, maps, markers, userLocation, radiusMeters }) {
  useEffect(() => {
    if (!map || !maps) return undefined;
    const overlays = [];
    const infoWindow = new maps.InfoWindow();
    const points = [];

    if (userLocation) {
      overlays.push(
        new maps.Circle({
          map,
          center: userLocation,
          radius: radiusMeters,
          strokeColor: '#1f6b5c',
          strokeWeight: 2,
          fillColor: '#1f6b5c',
          fillOpacity: 0.15,
          clickable: false,
        }),
        new maps.Marker({
          map,
          position: userLocation,
          title: 'Lokasi Anda',
          zIndex: 1,
          icon: {
            path: maps.SymbolPath.CIRCLE,
            scale: 8,
            fillColor: '#1f6b5c',
            fillOpacity: 1,
            strokeWeight: 3,
            strokeColor: '#ffffff',
          },
        }),
      );
      points.push(userLocation);
    }

    markers.forEach((shop) => {
      const position = { lat: Number(shop.latitude), lng: Number(shop.longitude) };
      const marker = new maps.Marker({ map, position, title: shop.name, zIndex: 10 });
      marker.addListener('click', () => {
        infoWindow.setContent(
          buildInfoContent({
            title: shop.name,
            rating: shop.rating
              ? `⭐ ${Number(shop.rating).toFixed(1)}${shop.total_reviews ? ` (${shop.total_reviews} reviews)` : ''}`
              : null,
            lines: [
              shop._distanceKm != null
                ? {
                    text: `${shop._distanceKm.toFixed(1)} km`,
                    style: 'font-size:11px;margin-top:3px;color:#1f6b5c;font-weight:600;',
                  }
                : null,
              shop.address ? { text: `📍 ${shop.address}` } : null,
            ],
            userLocation,
            destination: position,
            onRouteClick: () =>
              trackEvent('directions_click', { place_id: shop.place_id, source: 'list_popup' }),
          }),
        );
        infoWindow.open({ map, anchor: marker });
      });
      overlays.push(marker);
      points.push(position);
    });

    if (points.length) fitMapToPoints(map, maps, points, { padding: 50 });

    return () => {
      infoWindow.close();
      overlays.forEach((o) => {
        maps.event.clearInstanceListeners(o);
        o.setMap(null);
      });
    };
  }, [map, maps, markers, userLocation, radiusMeters]);
}

export default function CoffeeShopMap({
  coffeeShops = [],
  userLocation = null,
  radiusMeters = 2000,
  setRadiusMeters,
  locationLoading = false,
  locationError = null,
  getCurrentLocation,
  shopsInRadius = [],
}) {
  const allWithCoords = useMemo(
    () => coffeeShops.filter((shop) => shop.latitude != null && shop.longitude != null),
    [coffeeShops],
  );

  const markers = userLocation ? shopsInRadius : allWithCoords;

  const centerLat = userLocation?.lat
    ?? (allWithCoords.length > 0
      ? allWithCoords.reduce((sum, shop) => sum + shop.latitude, 0) / allWithCoords.length
      : -0.0311);

  const centerLng = userLocation?.lng
    ?? (allWithCoords.length > 0
      ? allWithCoords.reduce((sum, shop) => sum + shop.longitude, 0) / allWithCoords.length
      : 109.337);

  const containerRef = useRef(null);
  const { map, maps, status } = useGoogleMap(containerRef, {
    center: { lat: centerLat ?? DEFAULT_MAP_CENTER.lat, lng: centerLng ?? DEFAULT_MAP_CENTER.lng },
    zoom: 13,
  });
  useShopMarkers({ map, maps, markers, userLocation, radiusMeters });

  if (allWithCoords.length === 0) {
    return (
      <div className="mb-6 sm:mb-8 w-full rounded-panel border border-cofind-rule bg-cofind-paper">
        <div className="flex h-64 items-center justify-center p-4">
          <p className="text-center text-cofind-muted">
            Tidak ada data koordinat untuk ditampilkan di peta
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="mb-6 sm:mb-8 w-full overflow-hidden rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-md">
      <div className="border-b border-cofind-rule p-4 sm:p-5">
        <h2 className="mb-2 flex items-center gap-2 font-display text-xl font-bold text-cofind-ink sm:text-2xl">
          <span className="text-2xl" aria-hidden>
            🗺️
          </span>
          Peta coffee shop
        </h2>
        <p className="mb-4 text-sm text-cofind-muted">
          {userLocation
            ? `Menampilkan toko dalam radius ${formatRadius(radiusMeters)} dari lokasi Anda.`
            : 'Semua coffee shop di peta. Aktifkan lokasi untuk filter radius.'}
        </p>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
          <button
            type="button"
            onClick={getCurrentLocation}
            disabled={locationLoading || !getCurrentLocation}
            className="inline-flex items-center justify-center gap-2 rounded-control bg-cofind-primary px-4 py-2.5 font-medium text-cofind-on-primary transition-colors hover:bg-cofind-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
          >
            {locationLoading ? (
              <>
                <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                Mengambil lokasi...
              </>
            ) : (
              <>
                <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden>
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"
                  />
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"
                  />
                </svg>
                Dapatkan lokasi saya
              </>
            )}
          </button>
          {userLocation && typeof setRadiusMeters === 'function' ? (
            <div className="flex items-center gap-3">
              <label className="whitespace-nowrap text-sm font-medium text-cofind-ink">
                Radius:{' '}
                <span className="font-semibold text-cofind-secondary">
                  {formatRadius(radiusMeters)}
                </span>
              </label>
              <input
                type="range"
                min={0}
                max={5000}
                step={10}
                value={radiusMeters}
                onChange={(e) => setRadiusMeters(Number(e.target.value))}
                className="h-2 w-32 cursor-pointer appearance-none rounded-lg bg-cofind-rule accent-cofind-secondary sm:w-40"
                aria-label="Radius pencarian"
              />
            </div>
          ) : null}
        </div>
        {locationError ? (
          <p className="mt-3 text-sm text-red-600 dark:text-red-400">{locationError}</p>
        ) : null}
      </div>

      <MapFrame containerRef={containerRef} status={status} className="h-80 w-full sm:h-96" />
      {userLocation && markers.length === 0 ? (
        <p className="border-t border-cofind-rule px-4 py-3 text-center text-sm text-cofind-muted">
          Tidak ada coffee shop dalam radius {formatRadius(radiusMeters)}. Coba perbesar radius.
        </p>
      ) : null}
    </div>
  );
}
