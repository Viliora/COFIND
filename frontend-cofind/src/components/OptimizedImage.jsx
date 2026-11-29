// src/components/OptimizedImage.jsx
import React, { useState, useEffect, useRef } from 'react';

/**
 * OptimizedImage Component
 * Fitur:
 * - Lazy loading (hanya load saat terlihat di viewport)
 * - Progressive loading (blur placeholder -> sharp image)
 * - Error handling dengan fallback
 * - Skeleton loading state
 */
const OptimizedImage = ({ 
  src, 
  alt, 
  className = '', 
  fallbackColor = '#4F46E5',
  isHero = false,
  style = {},
  onError = null
}) => {
  const [imageState, setImageState] = useState('loading'); // loading, loaded, error
  const [imageSrc, setImageSrc] = useState(null);
  const imgRef = useRef(null);
  const observerRef = useRef(null);

  // Generate SVG placeholder
  const getPlaceholderSVG = () => {
    const svg = `
      <svg width="800" height="400" xmlns="http://www.w3.org/2000/svg">
        <rect width="800" height="400" fill="${fallbackColor}"/>
        <text x="50%" y="50%" font-family="Georgia, serif" font-size="32" fill="#faf6f0" text-anchor="middle" dy=".3em" opacity="0.6">Cofind</text>
      </svg>
    `.trim();
    return 'data:image/svg+xml;base64,' + btoa(unescape(encodeURIComponent(svg)));
  };

  // Lazy loading dengan Intersection Observer
  useEffect(() => {
    const imgEl = imgRef.current;
    if (!imgEl) return;

    // Jika browser tidak support IntersectionObserver, langsung load
    if (!('IntersectionObserver' in window)) {
      setImageSrc(src);
      return;
    }

    // Setup Intersection Observer
    observerRef.current = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            // Gambar terlihat di viewport, mulai load
            setImageSrc(src);
            // Stop observing setelah mulai load
            if (observerRef.current && imgEl) {
              observerRef.current.unobserve(imgEl);
            }
          }
        });
      },
      {
        rootMargin: '50px', // Mulai load 50px sebelum masuk viewport
        threshold: 0.01
      }
    );

    if (imgEl) {
      observerRef.current.observe(imgEl);
    }

    // Cleanup
    return () => {
      if (observerRef.current && imgEl) {
        observerRef.current.unobserve(imgEl);
      }
    };
  }, [src]);

  // Handle image load success
  const handleLoad = () => {
    setImageState('loaded');
  };

  // Handle image load error
  const handleError = () => {
    setImageState('error');
    setImageSrc(getPlaceholderSVG());
    // Call custom onError handler if provided
    if (onError) {
      onError();
    }
  };

  return (
    <div className="relative w-full h-full overflow-hidden" ref={imgRef}>
      {/* Skeleton Loading State */}
      {imageState === 'loading' && (
        <div className="absolute inset-0 skeleton-shimmer" aria-hidden />
      )}

      {/* Actual Image */}
      {imageSrc && (
        <img
          src={imageSrc}
          alt={alt}
          className={`${className} lazy-image-fade ${
            imageState === 'loaded' ? 'lazy-image-fade--ready' : ''
          }`}
          style={{
            ...style,
            ...(isHero ? {
              imageRendering: 'auto',
              WebkitImageRendering: '-webkit-optimize-contrast',
              backfaceVisibility: 'hidden',
              WebkitBackfaceVisibility: 'hidden',
              transform: 'translateZ(0)',
              willChange: 'transform',
              WebkitTransform: 'translateZ(0)',
              msTransform: 'translateZ(0)'
            } : {})
          }}
          onLoad={handleLoad}
          onError={handleError}
          loading={isHero ? "eager" : "lazy"} // Eager loading untuk hero images
          decoding="async" // Async decoding untuk performa
          fetchpriority={isHero ? "high" : "auto"} // High priority untuk hero images
          sizes={isHero ? "100vw" : "(max-width: 640px) 100vw, (max-width: 1024px) 100vw, 1200px"}
        />
      )}

    </div>
  );
};

export default OptimizedImage;

