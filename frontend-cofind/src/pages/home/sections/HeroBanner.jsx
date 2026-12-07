import React from 'react';
import heroBgImage from '../../../assets/1R modern cafe 1.5.jpg';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';

/** Banner bergambar di antara Featured dan Top Rated: ajakan menjelajah + jumlah coffee shop. */
export default function HeroBanner({ shopCount }) {
  return (
    <LazyFadeIn className="mb-6 sm:mb-8">
    <div className="relative h-48 sm:h-56 md:h-64 flex items-center justify-center overflow-hidden w-full">
      <div
        className="absolute inset-0 bg-cover bg-center"
        style={{
          backgroundImage: `url(${heroBgImage})`,
        }}
      >
        {/* Overlay gelap agar teks terbaca */}
        <div className="absolute inset-0 bg-gradient-to-b from-black/60 via-black/50 to-black/70"></div>
      </div>

      <div className="relative z-10 text-center px-4 sm:px-6 max-w-4xl mx-auto">
        <h1 className="text-2xl sm:text-3xl md:text-4xl lg:text-5xl font-extrabold text-white mb-3 sm:mb-4 leading-tight">
          <span className="block mb-1 sm:mb-2 font-display text-cofind-paper drop-shadow-lg">
            Temukan Coffee Shop
          </span>
          <span className="block text-white drop-shadow-2xl">
            Yang Sesuai Dengan Keinginan Anda!
          </span>
        </h1>

        <p className="text-sm sm:text-base md:text-lg text-gray-200 font-medium drop-shadow-lg">
          Jelajahi <span className="text-amber-400 font-bold">{shopCount}</span> coffee shop di Pontianak
        </p>
      </div>

      <div className="absolute bottom-0 left-0 right-0 h-16 bg-gradient-to-t from-cofind-background to-transparent"></div>
    </div>
    </LazyFadeIn>
  );
}
