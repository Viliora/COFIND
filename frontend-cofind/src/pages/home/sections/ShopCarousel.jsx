import React from 'react';
import CoffeeShopCard, { SHOP_CAROUSEL_ITEM_CLASS } from '../../../components/CoffeeShopCard';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';
import HorizontalCatalogScroller from '../HorizontalCatalogScroller';

/**
 * Carousel kartu coffee shop dengan judul (Featured dan Top Rated).
 * `ranked` menampilkan nomor urut di pojok kartu.
 */
export default function ShopCarousel({ icon, title, subtitle, shops, ranked = false }) {
  return (
    <LazyFadeIn className="mb-8 sm:mb-10">
    <div className="mb-8 sm:mb-10">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-xl sm:text-2xl md:text-3xl font-bold text-gray-800 dark:text-gray-200 flex items-center gap-2">
          <span className="text-2xl">{icon}</span>
          {title}
        </h2>
      </div>
      <p className="text-sm text-gray-600 dark:text-gray-400 mb-4">
        {subtitle}
      </p>

      <div className="relative min-w-0">
        <HorizontalCatalogScroller>
          {shops.map((shop, index) => (
            <div
              key={shop.place_id}
              className={`${SHOP_CAROUSEL_ITEM_CLASS} hover:shadow-2xl transition duration-300 group`}
            >
              {ranked ? (
                <>
                  <div className="absolute left-2 top-2 z-20 flex h-10 w-10 items-center justify-center rounded-full bg-cofind-primary text-lg font-bold text-cofind-on-primary shadow-cofind-md">
                    {index + 1}
                  </div>
                  <div className="relative w-full h-full">
                    <CoffeeShopCard shop={shop} />
                  </div>
                </>
              ) : (
                <div className="relative">
                  <CoffeeShopCard shop={shop} />
                </div>
              )}
            </div>
          ))}
        </HorizontalCatalogScroller>
      </div>
    </div>
    </LazyFadeIn>
  );
}
