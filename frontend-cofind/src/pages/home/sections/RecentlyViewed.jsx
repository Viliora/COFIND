import React from 'react';
import CoffeeShopCard, { SHOP_CATALOG_GRID_CLASS } from '../../../components/CoffeeShopCard';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';

/** Grid "Just Seen": coffee shop yang baru dibuka pengguna (dari localStorage). */
export default function RecentlyViewed({ shops }) {
  return (
    <LazyFadeIn className="mb-8 sm:mb-10">
    <div className="mb-8 sm:mb-10">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-xl sm:text-2xl md:text-3xl font-bold text-gray-800 dark:text-gray-200 flex items-center gap-2">
          <span className="text-2xl">🕒</span>
          Just Seen Coffee Shops
        </h2>
      </div>
      <p className="text-sm text-gray-600 dark:text-gray-400 mb-4">
        Coffee shop yang baru saja Anda lihat
      </p>

      <div className={SHOP_CATALOG_GRID_CLASS}>
        {shops.map((shop) => (
          <div key={shop.place_id} className="block hover:shadow-2xl transition duration-300">
            <CoffeeShopCard shop={shop} />
          </div>
        ))}
      </div>
    </div>
    </LazyFadeIn>
  );
}
