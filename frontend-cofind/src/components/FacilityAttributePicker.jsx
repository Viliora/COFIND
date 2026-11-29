import React, { useEffect, useRef, useState } from 'react';
import { FACILITY_ATTRIBUTE_GROUPS } from '../constants/reviewPills';
import FacilityTagCarousel from './FacilityTagCarousel';
import FacilitySelectedStrip from './FacilitySelectedStrip';
import Button from './ui/Button';

import { MAX_FACILITY_ATTRIBUTES } from './PreferencePillPicker';

export { MAX_FACILITY_ATTRIBUTES };

function SlidersIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      className="h-4 w-4 shrink-0"
      aria-hidden
    >
      <path d="M4 21v-8" />
      <path d="M4 10V3" />
      <path d="M12 21v-9" />
      <path d="M12 8V3" />
      <path d="M20 21v-5" />
      <path d="M20 12V3" />
      <circle cx="4" cy="13" r="2" />
      <circle cx="12" cy="6" r="2" />
      <circle cx="20" cy="15" r="2" />
    </svg>
  );
}

function ChevronIcon({ open }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      className={`h-4 w-4 shrink-0 transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
      aria-hidden
    >
      <path d="m6 9 6 6 6-6" />
    </svg>
  );
}

export default function FacilityAttributePicker({
  selected,
  selectedAttributes: rawSelectedAttributes,
  onChange,
  onToggleAttribute,
  disabled = false,
  maxSelected = MAX_FACILITY_ATTRIBUTES,
}) {
  const [open, setOpen] = useState(false);
  const currentSelected = selected ?? rawSelectedAttributes ?? [];
  const containerRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;

    const onPointerDown = (event) => {
      if (!containerRef.current?.contains(event.target)) {
        setOpen(false);
      }
    };

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        setOpen(false);
      }
    };

    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);

    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  useEffect(() => {
    if (disabled) {
      setOpen(false);
    }
  }, [disabled]);

  const selectedCount = currentSelected.length;
  const limitReached = selectedCount >= maxSelected;

  const toggleAttribute = (value) => {
    if (disabled) return;

    let nextValues = [];
    if (currentSelected.includes(value)) {
      nextValues = currentSelected.filter((item) => item !== value);
    } else {
      if (limitReached) return;
      nextValues = [...currentSelected, value];
    }

    if (typeof onChange === 'function') {
      onChange(nextValues);
    } else if (typeof onToggleAttribute === 'function') {
      onToggleAttribute(value);
    }
  };

  return (
    <div ref={containerRef} className="relative mt-4 w-full">
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-haspopup="true"
        className={[
          'inline-flex min-h-[2.75rem] items-center gap-2 rounded-control border px-3 py-2 text-sm font-semibold sm:px-4',
          'transition-colors duration-200',
          'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cofind-secondary',
          'disabled:cursor-not-allowed disabled:opacity-50',
          selectedCount > 0
            ? 'border-cofind-primary bg-cofind-primary text-cofind-on-primary shadow-cofind-md hover:bg-cofind-primary-hover'
            : 'border-cofind-rule bg-cofind-surface text-cofind-ink shadow-cofind-sm hover:bg-cofind-paper',
        ].join(' ')}
      >
        <SlidersIcon />
        <span>Fasilitas tambahan</span>
        {selectedCount > 0 && (
          <span className="inline-flex min-h-5 min-w-5 items-center justify-center rounded-control bg-cofind-on-primary/20 px-1.5 text-xs font-bold tabular-nums">
            {selectedCount}
          </span>
        )}
        <ChevronIcon open={open} />
      </button>

      {open && (
        <div
          className="absolute z-30 mt-2 w-[min(28rem,calc(100vw-2rem))] max-h-[min(32rem,70vh)] overflow-y-auto rounded-panel border border-cofind-rule bg-cofind-surface p-4 shadow-cofind-lg"
          role="dialog"
          aria-label="Pilih fasilitas"
        >
          <header className="mb-4 space-y-1 border-b border-cofind-rule pb-3">
            <p className="text-sm font-semibold text-cofind-ink">Detail fasilitas</p>
            <p className="text-sm text-cofind-muted">
              Opsional — pilih hingga {maxSelected} atribut untuk menyaring rekomendasi.
            </p>
            {limitReached && (
              <p className="text-sm font-medium text-amber-800 dark:text-amber-300">
                Batas {maxSelected} tercapai. Lepas satu pilihan untuk mengganti.
              </p>
            )}
          </header>

          <FacilitySelectedStrip
            selectedValues={currentSelected}
            maxSelected={maxSelected}
            disabled={disabled}
            onRemove={toggleAttribute}
            onClear={() => {
              if (typeof onChange === 'function') onChange([]);
            }}
          />

          <div className="mt-4 space-y-4">
            {FACILITY_ATTRIBUTE_GROUPS.map((group) => (
              <FacilityTagCarousel
                key={group.id}
                groupId={group.id}
                groupLabel={group.label}
                options={group.options}
                selectedValues={currentSelected}
                onToggle={toggleAttribute}
                disabled={disabled}
                limitReached={limitReached}
              />
            ))}
          </div>

          <footer className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-cofind-rule pt-3">
            <span className="text-xs text-cofind-muted">
              {selectedCount > 0
                ? `${selectedCount}/${maxSelected} atribut dipilih`
                : 'Belum ada atribut dipilih'}
            </span>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={disabled || selectedCount === 0}
                onClick={() => {
                  if (typeof onChange === 'function') onChange([]);
                }}
              >
                Reset
              </Button>
              <Button type="button" size="sm" onClick={() => setOpen(false)}>
                Selesai
              </Button>
            </div>
          </footer>
        </div>
      )}
    </div>
  );
}