import React, { useEffect, useRef } from 'react';

/** Baris kartu yang bisa digeser horizontal; roda mouse vertikal ikut menggeser ke samping. */
export default function HorizontalCatalogScroller({ children, className = '' }) {
  const scrollerRef = useRef(null);

  useEffect(() => {
    const el = scrollerRef.current;
    if (!el) return undefined;

    const onWheel = (event) => {
      if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) return;

      const maxScroll = el.scrollWidth - el.clientWidth;
      if (maxScroll <= 1) return;

      let delta = event.deltaY;
      if (event.deltaMode === 1) delta *= 16;
      if (event.deltaMode === 2) delta *= el.clientHeight;
      delta *= 0.28;

      const goingRight = delta > 0;
      const atStart = el.scrollLeft <= 1;
      const atEnd = el.scrollLeft >= maxScroll - 1;

      // Di ujung baris: biarkan halaman ikut menggulir seperti biasa.
      if ((goingRight && atEnd) || (!goingRight && atStart)) return;

      event.preventDefault();
      el.scrollLeft += delta;
    };

    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  return (
    <div
      ref={scrollerRef}
      className={`slide-scroll-hover flex gap-4 overflow-x-auto pb-4 snap-x snap-proximity ${className}`}
    >
      {children}
    </div>
  );
}
