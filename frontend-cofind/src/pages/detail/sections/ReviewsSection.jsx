import React, { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import ReviewList from '../../../components/ReviewList';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';

const NAVBAR_HEIGHT = 60;
const SCROLL_DELAY_MS = 800;

/**
 * Daftar ulasan (hanya untuk pengguna login). Setelah login dengan
 * `state.scrollToReview` atau `?scrollToReview=true`, halaman digulir ke bagian ini.
 */
export default function ReviewsSection({ shop, newReview, onReviewSubmitted }) {
  const location = useLocation();
  const sectionRef = useRef(null);

  useEffect(() => {
    const shouldScrollToReview = location.state?.scrollToReview
      || new URLSearchParams(location.search).get('scrollToReview') === 'true';

    if (shouldScrollToReview && shop && sectionRef.current) {
      // Tunggu konten lain selesai dirender, lalu gulir dengan offset navbar.
      const scrollTimeout = setTimeout(() => {
        if (sectionRef.current) {
          const elementPosition = sectionRef.current.getBoundingClientRect().top;
          const offsetPosition = elementPosition + window.pageYOffset - NAVBAR_HEIGHT;

          window.scrollTo({
            top: offsetPosition,
            behavior: 'smooth'
          });

          console.log('[ShopDetail] Scrolled to review form after login');

          // Bersihkan state agar tidak menggulir lagi saat refresh.
          if (location.state?.scrollToReview) {
            window.history.replaceState({}, '', location.pathname);
          }
        }
      }, SCROLL_DELAY_MS);

      return () => clearTimeout(scrollTimeout);
    }
  }, [shop, location]);

  return (
    <LazyFadeIn className="mt-5 sm:mt-6">
      <section ref={sectionRef} className="scroll-mt-24">
        <header className="mb-3">
          <h2 className="font-display text-lg font-bold text-cofind-ink sm:text-xl dark:text-white">
            Ulasan
          </h2>
          <p className="mt-0.5 text-xs text-cofind-muted">
            Pengalaman dari komunitas Cofind dan ulasan Google.
          </p>
        </header>
        <ReviewList
          layout="compact"
          placeId={shop.place_id}
          shopName={shop.name}
          newReview={newReview}
          onReviewSubmitted={onReviewSubmitted}
        />
      </section>
    </LazyFadeIn>
  );
}
