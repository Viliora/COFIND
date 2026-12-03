import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { resolveSummaryEvidenceSpans } from '../utils/summaryEvidenceSpans';

const BUBBLE_WIDTH = 288;
const VIEWPORT_GUTTER = 12;
const ANCHOR_GAP = 8;

function EvidenceBubble({ anchor, evidence, onClose }) {
  const bubbleRef = useRef(null);
  const [position, setPosition] = useState(null);

  const reposition = useCallback(() => {
    if (!anchor || !bubbleRef.current) return;
    const rect = anchor.getBoundingClientRect();
    const height = bubbleRef.current.offsetHeight;
    const width = Math.min(BUBBLE_WIDTH, window.innerWidth - VIEWPORT_GUTTER * 2);
    const center = rect.left + rect.width / 2;
    const left = Math.min(
      Math.max(VIEWPORT_GUTTER, center - width / 2),
      window.innerWidth - width - VIEWPORT_GUTTER
    );
    const fitsBelow = rect.bottom + ANCHOR_GAP + height <= window.innerHeight - VIEWPORT_GUTTER;
    const top = fitsBelow
      ? rect.bottom + ANCHOR_GAP
      : Math.max(VIEWPORT_GUTTER, rect.top - ANCHOR_GAP - height);
    setPosition({
      left,
      top,
      width,
      arrowLeft: Math.min(Math.max(16, center - left), width - 16),
      placement: fitsBelow ? 'below' : 'above',
    });
  }, [anchor]);

  useLayoutEffect(() => {
    reposition();
  }, [reposition, evidence]);

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key !== 'Escape') return;
      event.stopPropagation();
      onClose();
      anchor?.focus();
    };
    const onPointerDown = (event) => {
      if (bubbleRef.current?.contains(event.target) || anchor?.contains(event.target)) return;
      onClose();
    };
    window.addEventListener('keydown', onKeyDown, true);
    document.addEventListener('pointerdown', onPointerDown, true);
    window.addEventListener('resize', reposition);
    window.addEventListener('scroll', reposition, true);
    return () => {
      window.removeEventListener('keydown', onKeyDown, true);
      document.removeEventListener('pointerdown', onPointerDown, true);
      window.removeEventListener('resize', reposition);
      window.removeEventListener('scroll', reposition, true);
    };
  }, [anchor, onClose, reposition]);

  const author = String(evidence?.author_name || '').trim() || 'Pengunjung';
  const review = String(evidence?.quote_full || evidence?.quote || '').trim();

  return createPortal(
    <div
      ref={bubbleRef}
      role="dialog"
      aria-label={`Ulasan dari ${author}`}
      style={{
        position: 'fixed',
        zIndex: 130,
        left: position?.left ?? 0,
        top: position?.top ?? 0,
        width: position?.width ?? BUBBLE_WIDTH,
        visibility: position ? 'visible' : 'hidden',
      }}
      className="animate-fade-in rounded-panel border border-cofind-rule bg-cofind-surface px-3 py-2.5 text-left shadow-cofind-md dark:border-gray-600 dark:bg-gray-800"
    >
      <span
        aria-hidden="true"
        style={{ left: position?.arrowLeft ?? 16 }}
        className={`absolute h-2 w-2 -translate-x-1/2 rotate-45 border-cofind-rule bg-cofind-surface dark:border-gray-600 dark:bg-gray-800 ${
          position?.placement === 'above'
            ? 'bottom-[-5px] border-b border-r'
            : 'top-[-5px] border-l border-t'
        }`}
      />
      <p className="text-[11px] font-semibold uppercase tracking-wide text-cofind-secondary">
        Bukti dari ulasan pengunjung lain
      </p>
      <p className="mt-1 truncate text-xs font-semibold text-cofind-ink dark:text-gray-100">{author}</p>
      <p className="mt-1 max-h-40 overflow-y-auto text-xs leading-relaxed text-cofind-muted dark:text-gray-300">
        {review}
      </p>
    </div>,
    document.body
  );
}

export default function SummaryWithEvidenceLinks({
  text,
  spans: spansProp,
  rec,
  summaryText,
  className = '',
}) {
  const summary = String(text ?? summaryText ?? '');
  const [active, setActive] = useState(null);
  const closeBubble = useCallback(() => setActive(null), []);

  if (!summary) return null;

  const spans = spansProp ?? (rec ? resolveSummaryEvidenceSpans(rec, summary) : []);

  if (!Array.isArray(spans) || !spans.length) {
    return <p className={className}>{summary}</p>;
  }

  const parts = [];
  let cursor = 0;

  spans.forEach((span, index) => {
    const start = Math.max(cursor, Math.min(summary.length, span.start));
    const end = Math.max(start, Math.min(summary.length, span.end));
    if (start > cursor) {
      parts.push({ type: 'text', key: `t-${index}-pre`, value: summary.slice(cursor, start) });
    }
    if (end > start) {
      parts.push({
        type: 'evidence',
        key: `e-${index}`,
        value: summary.slice(start, end),
        evidence: span.evidence,
      });
      cursor = end;
    }
  });

  if (cursor < summary.length) {
    parts.push({ type: 'text', key: 't-tail', value: summary.slice(cursor) });
  }

  return (
    <p className={className}>
      {parts.map((part) => {
        if (part.type === 'text') {
          return <React.Fragment key={part.key}>{part.value}</React.Fragment>;
        }
        const isActive = active?.key === part.key;
        const toggle = (event) => {
          event.stopPropagation();
          setActive(isActive ? null : { key: part.key, anchor: event.currentTarget, evidence: part.evidence });
        };
        // Elemen inline (bukan <button> inline-block) supaya kutipan panjang bisa terpotong
        // antarbaris mengikuti alur kalimat; tetap dapat difokus dan dioperasikan dengan keyboard.
        return (
          <span
            key={part.key}
            role="button"
            tabIndex={0}
            aria-expanded={isActive}
            onClick={toggle}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                toggle(event);
              }
            }}
            className={`cursor-pointer rounded-sm text-inherit underline decoration-cofind-secondary decoration-dotted decoration-[1.5px] underline-offset-[3px] transition-colors duration-200 [box-decoration-break:clone] hover:bg-[color-mix(in_srgb,var(--cofind-secondary)_12%,transparent)] focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary ${
              isActive ? 'bg-[color-mix(in_srgb,var(--cofind-secondary)_16%,transparent)]' : ''
            }`}
          >
            {part.value}
          </span>
        );
      })}
      {active ? (
        <EvidenceBubble anchor={active.anchor} evidence={active.evidence} onClose={closeBubble} />
      ) : null}
    </p>
  );
}
