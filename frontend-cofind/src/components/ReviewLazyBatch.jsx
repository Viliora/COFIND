import React from 'react';
import LazyFadeIn from './ui/LazyFadeIn';

/** Satu batch ulasan (maks. 5) dengan fade naik dari bawah saat masuk viewport. */
export default function ReviewLazyBatch({ eager = false, compact = false, children }) {
  return (
    <LazyFadeIn
      eager={eager}
      className={compact ? 'space-y-2' : 'space-y-4'}
      rootMargin="0px 0px -6% 0px"
    >
      {children}
    </LazyFadeIn>
  );
}