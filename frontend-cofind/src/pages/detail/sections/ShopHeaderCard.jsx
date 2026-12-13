import React from 'react';
import { Link } from 'react-router-dom';
import OptimizedImage from '../../../components/OptimizedImage';
import ShopOpeningHoursBlock from '../../../components/ShopOpeningHoursBlock';
import ShopPlacesMetaChips from '../../../components/ShopPlacesMetaChips';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';
import { trackEvent } from '../../../services/eventTracker';
import { getCoffeeShopImage } from '../../../utils/coffeeShopImages';
import { fallbackColorFor } from '../normalizeShop';

const ICON_PROPS = {
  fill: 'none',
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  strokeWidth: '2',
  stroke: 'currentColor',
  viewBox: '0 0 24 24',
  'aria-hidden': true,
};

/** Tautan telepon, Google Maps, dan website (masing-masing hanya bila datanya ada). */
function ContactLinks({ shop }) {
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
      {shop.phone && (
        <a
          href={`tel:${shop.phone}`}
          className="inline-flex min-h-[2.5rem] flex-1 items-center gap-2 rounded-control border border-cofind-rule bg-cofind-paper/60 px-3 py-2 text-cofind-ink hover:border-cofind-secondary/40 dark:border-zinc-600 dark:bg-zinc-900/40 dark:text-gray-200"
        >
          <svg className="h-4 w-4 shrink-0 text-cofind-secondary" {...ICON_PROPS}>
            <path d="M3 5a2 2 0 012-2h3.28a1 1 0 01.948.684l1.498 4.493a1 1 0 01-.502 1.21l-2.257 1.13a11.042 11.042 0 005.516 5.516l1.13-2.257a1 1 0 011.21-.502l4.493 1.498a1 1 0 01.684.949V19a2 2 0 01-2 2h-1C9.716 21 3 14.284 3 6V5z" />
          </svg>
          <span className="break-all">{shop.phone}</span>
        </a>
      )}

      {shop.google_maps_url && (
        <a
          href={shop.google_maps_url}
          target="_blank"
          rel="noopener noreferrer"
          onClick={() => trackEvent('maps_click', { place_id: shop.place_id })}
          className="inline-flex min-h-[2.5rem] flex-1 items-center justify-center gap-1.5 rounded-control border border-cofind-rule bg-cofind-surface px-3 py-2 font-medium text-cofind-ink hover:bg-cofind-paper dark:border-zinc-600 dark:bg-zinc-900 dark:text-gray-100 dark:hover:bg-zinc-700"
        >
          Google Maps
        </a>
      )}

      {shop.website && (
        <a
          href={shop.website}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-[2.5rem] flex-1 items-center justify-center gap-1.5 rounded-control bg-cofind-primary px-3 py-2 font-medium text-cofind-on-primary shadow-cofind-sm hover:bg-cofind-primary-hover transition-colors duration-200"
        >
          <span>Website</span>
          <svg className="h-3.5 w-3.5" {...ICON_PROPS}>
            <path d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
          </svg>
        </a>
      )}
    </div>
  );
}

/**
 * Tautan kembali ke daftar + kartu utama toko: foto, nama, chip meta Google,
 * alamat, jam buka, dan kontak.
 */
export default function ShopHeaderCard({ shop, placesMeta }) {
  return (
    <>
      <LazyFadeIn className="mb-3">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 rounded-control border border-cofind-rule bg-cofind-surface px-3 py-1.5 text-sm font-medium text-cofind-ink shadow-cofind-sm hover:bg-cofind-paper transition-colors duration-200 dark:border-zinc-600 dark:bg-zinc-800 dark:text-gray-200 dark:hover:bg-zinc-700"
        >
          <svg className="h-4 w-4" {...ICON_PROPS}>
            <path d="M10 19l-7-7m0 0l7-7m-7 7h18" />
          </svg>
          <span>Kembali ke Daftar</span>
        </Link>
      </LazyFadeIn>
      <LazyFadeIn className="relative z-20 mb-5 sm:mb-6">
        <article className="rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-sm dark:border-zinc-700 dark:bg-zinc-800">
          <div className="md:grid md:grid-cols-5 md:items-stretch">
            <div className="relative h-40 overflow-hidden rounded-t-panel sm:h-48 md:col-span-2 md:h-auto md:min-h-[12.5rem] md:rounded-l-panel md:rounded-tr-none">
              <OptimizedImage
                src={getCoffeeShopImage(shop.place_id || shop.name)}
                alt={shop.name}
                className="absolute inset-0 h-full w-full object-cover object-center"
                fallbackColor={fallbackColorFor(shop.name)}
                shopName={shop.name}
              />
            </div>

            <div className="space-y-3 p-3 sm:p-4 md:col-span-3 md:p-5">
              <header>
                <h1 className="font-display text-xl font-bold leading-snug text-cofind-ink break-words sm:text-2xl dark:text-white">
                  {shop.name}
                </h1>
                <div className="mt-2">
                  <ShopPlacesMetaChips meta={placesMeta} />
                </div>
              </header>

              <div className="space-y-2.5 border-t border-cofind-rule/80 pt-2.5 text-sm dark:border-zinc-600">
                <div className="flex items-start gap-2 text-cofind-ink dark:text-gray-300">
                  <svg className="mt-0.5 h-4 w-4 shrink-0 text-cofind-muted" {...ICON_PROPS}>
                    <path d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" />
                    <path d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" />
                  </svg>
                  <p className="min-w-0 flex-1 break-words leading-relaxed">{shop.address}</p>
                </div>

                <ShopOpeningHoursBlock shop={shop} />

                <ContactLinks shop={shop} />
              </div>
            </div>
          </div>
        </article>
      </LazyFadeIn>
    </>
  );
}
