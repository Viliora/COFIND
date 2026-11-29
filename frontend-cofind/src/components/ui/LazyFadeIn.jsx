import React, { useEffect, useRef, useState } from 'react';
import { cn } from '../../utils/cn';

/**
 * Scroll reveal: konten selalu di DOM, fade + naik dari bawah saat masuk viewport.
 * mode defer: tidak render anak sampai terlihat (opsional, dengan placeholder).
 */
export default function LazyFadeIn({
  children,
  className,
  rootMargin = '0px 0px -8% 0px',
  eager = false,
  defer = false,
  staggerMs = 0,
  placeholderClassName,
  as: Component = 'div',
  ...rest
}) {
  const ref = useRef(null);
  const [visible, setVisible] = useState(eager);

  useEffect(() => {
    if (eager || visible) return undefined;
    const el = ref.current;
    if (!el) return undefined;

    if (!('IntersectionObserver' in window)) {
      setVisible(true);
      return undefined;
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin, threshold: 0.08 },
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, [eager, visible, rootMargin]);

  if (eager) {
    return (
      <Component className={className} {...rest}>
        {children}
      </Component>
    );
  }

  const revealClass = cn(
    'lazy-fade-reveal',
    visible && 'lazy-fade-reveal--in',
    className,
  );

  const style =
    staggerMs > 0 && visible
      ? { transitionDelay: `${staggerMs}ms` }
      : staggerMs > 0 && !visible
        ? { transitionDelay: `${staggerMs}ms` }
        : undefined;

  if (defer && !visible) {
    return (
      <Component ref={ref} className={className} style={style} {...rest}>
        <div
          className={cn(
            'min-h-[8rem] rounded-panel border border-cofind-rule skeleton-shimmer',
            placeholderClassName,
          )}
          aria-hidden
        />
      </Component>
    );
  }

  return (
    <Component
      ref={ref}
      className={revealClass}
      style={style}
      {...rest}
    >
      {children}
    </Component>
  );
}