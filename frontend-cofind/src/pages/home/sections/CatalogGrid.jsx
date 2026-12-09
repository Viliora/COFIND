import React, { useEffect, useState } from 'react';
import CoffeeShopCard, { SHOP_CATALOG_GRID_CLASS } from '../../../components/CoffeeShopCard';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';
import { CATALOG_PAGE_SIZE } from '../catalog';

function CatalogLoadError({ message }) {
  return (
    <div className="bg-red-50 dark:bg-red-900/20 border-l-4 border-red-400 p-4 mb-6">
      <div className="flex">
        <div className="flex-shrink-0">
          <svg className="h-5 w-5 text-red-400" viewBox="0 0 20 20" fill="currentColor">
            <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
          </svg>
        </div>
        <div className="ml-3 flex-1">
          <h3 className="text-sm font-medium text-red-800 dark:text-red-200">Error loading data</h3>
          <p className="mt-1 text-sm text-red-700 dark:text-red-300">{message}</p>
          <div className="mt-3 flex gap-2">
            <button
              onClick={() => window.location.reload()}
              className="text-sm px-3 py-1.5 bg-red-600 hover:bg-red-700 text-white rounded-md font-medium transition-colors"
            >
              Try Again →
            </button>
            <button
              onClick={() => {
                window.location.reload();
              }}
              className="text-sm px-3 py-1.5 bg-gray-600 hover:bg-gray-700 text-white rounded-md font-medium transition-colors"
            >
              Reload Page
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function EmptyCatalog() {
  return (
    <div className="text-center py-12">
      <svg className="mx-auto h-12 w-12 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M12 20a8 8 0 100-16 8 8 0 000 16z" />
      </svg>
      <h3 className="mt-2 text-sm font-medium text-gray-900 dark:text-gray-100">No coffee shops found</h3>
      <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">Check if the backend is returning data correctly.</p>
    </div>
  );
}

/**
 * "All Coffee Shops": judul + badge offline, pesan error, grid bertahap (See more per 10),
 * dan keadaan kosong.
 */
export default function CatalogGrid({ shops, error, isLoading, isOnline, hasSelectedPills }) {
  const [visibleCount, setVisibleCount] = useState(CATALOG_PAGE_SIZE);

  // Katalog berganti (mis. cache → data segar): mulai lagi dari halaman pertama.
  useEffect(() => {
    setVisibleCount(CATALOG_PAGE_SIZE);
  }, [shops.length]);

  const visibleShops = shops.slice(0, visibleCount);

  return (
    <>
      <LazyFadeIn className="mb-4 sm:mb-6">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h2 className="text-xl sm:text-2xl md:text-3xl font-bold text-gray-800 dark:text-gray-200 border-b pb-2 flex-1">
          All Coffee Shops ({shops.length})
        </h2>
        <div className="flex items-center gap-2">
          {!isOnline && !isLoading && (
            <span className="px-2 py-1 text-xs bg-blue-100 dark:bg-blue-900/30 text-blue-800 dark:text-blue-200 rounded-full">
              📡 Offline
            </span>
          )}
        </div>
      </div>
      </LazyFadeIn>

      {error && <CatalogLoadError message={error} />}

      {!error && shops.length > 0 && (
        <>
          <div className={SHOP_CATALOG_GRID_CLASS}>
            {visibleShops.map((shop, index) => (
              <LazyFadeIn
                key={shop.place_id}
                staggerMs={Math.min(index * 55, 330)}
              >
                <div className="block hover:shadow-2xl transition duration-300">
                  <CoffeeShopCard shop={shop} />
                </div>
              </LazyFadeIn>
            ))}
          </div>
          {visibleCount < shops.length && (
            <div className="mt-8 flex flex-col items-center gap-2">
              <p className="text-sm text-gray-500 dark:text-gray-400">
                Menampilkan {visibleShops.length} dari {shops.length} coffee shop
              </p>
              <button
                type="button"
                onClick={() => {
                  setVisibleCount((prev) => Math.min(prev + CATALOG_PAGE_SIZE, shops.length));
                }}
                className="px-6 py-2.5 rounded-lg bg-cofind-primary hover:bg-cofind-primary-hover text-white font-medium text-sm shadow-md transition-colors"
              >
                See more
              </button>
            </div>
          )}
        </>
      )}

      {!error && !isLoading && shops.length === 0 && !hasSelectedPills && <EmptyCatalog />}
    </>
  );
}
