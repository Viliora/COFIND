import React from 'react';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';

/** Empat kartu statistik beranda (jumlah toko, rata-rata rating, top rated, ulasan Cofind). */
export default function StatsCards({ stats }) {
  return (
    <LazyFadeIn className="mb-6 sm:mb-8">
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 sm:gap-4">
      <div className="rounded-panel border border-cofind-primary/30 bg-cofind-primary p-4 sm:p-5 text-cofind-on-primary shadow-cofind-md">
        <div className="text-2xl sm:text-3xl font-bold font-display mb-1">{stats.total}</div>
        <div className="text-xs sm:text-sm opacity-90">Coffee Shops</div>
        <div className="text-xs mt-1 opacity-75">di Pontianak</div>
      </div>

      <div className="rounded-panel border border-amber-900/30 bg-amber-900 p-4 sm:p-5 text-white shadow-cofind-md">
        <div className="text-2xl sm:text-3xl font-bold font-display mb-1 flex items-center">
          ⭐ {stats.avgRating}
        </div>
        <div className="text-xs sm:text-sm opacity-90">Rata-rata Rating</div>
        <div className="text-xs mt-1 opacity-75">Google · tersimpan di DB</div>
      </div>

      <div className="rounded-panel border border-emerald-900/30 bg-emerald-900 p-4 sm:p-5 text-white shadow-cofind-md">
        <div className="text-2xl sm:text-3xl font-bold font-display mb-1">{stats.topRated}</div>
        <div className="text-xs sm:text-sm opacity-90">Top Rated</div>
        <div className="text-xs mt-1 opacity-75">rating ≥ 4.5</div>
      </div>

      <div className="rounded-panel border border-cofind-secondary/30 bg-cofind-secondary p-4 sm:p-5 text-cofind-on-secondary shadow-cofind-md">
        <div className="text-2xl sm:text-3xl font-bold mb-1">{stats.totalReviews.toLocaleString('id-ID')}</div>
        <div className="text-xs sm:text-sm opacity-90">Ulasan Cofind</div>
        <div className="text-xs mt-1 opacity-75">dari pengguna · database</div>
      </div>
    </div>
    </LazyFadeIn>
  );
}
