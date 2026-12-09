import React from 'react';
import FacilitiesTab from '../../../components/FacilitiesTab';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';

/** Ringkasan fasilitas (popular_for, highlights, atmosphere, amenities). */
export default function FacilitiesSection({ shop }) {
  return (
    <LazyFadeIn className="mt-6 sm:mt-8">
    <div className="mt-6 sm:mt-8">
      <h2 className="text-xl sm:text-2xl font-bold text-gray-900 dark:text-white mb-4">
        Fasilitas
      </h2>
      <FacilitiesTab
        facilities={shop.facilities}
        googleSnapshot={shop.google_places_snapshot}
      />
    </div>
    </LazyFadeIn>
  );
}
