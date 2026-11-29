import React from 'react';
import { FACILITY_ATTRIBUTE_LABELS } from '../constants/reviewPills';
import { FacilityPillIcon } from './icons/facilityPillIcons';

function DismissIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      aria-hidden
      className="h-3.5 w-3.5"
    >
      <path d="M18 6 6 18" />
      <path d="M6 6l12 12" />
    </svg>
  );
}

/** Ringkasan pilihan fasilitas aktif — bisa dicopot per item. */
export default function FacilitySelectedStrip({
  selectedValues = [],
  onRemove,
  onClear,
  disabled = false,
  maxSelected = 3,
}) {
  if (selectedValues.length === 0) return null;

  return (
    <div
      className="rounded-panel border border-cofind-rule bg-cofind-paper px-3 py-2.5"
      role="status"
      aria-live="polite"
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-cofind-muted">
          {selectedValues.length}/{maxSelected} dipilih
        </p>
        <button
          type="button"
          disabled={disabled}
          onClick={onClear}
          className="text-xs font-semibold text-cofind-secondary underline-offset-2 hover:underline disabled:opacity-50"
        >
          Hapus semua
        </button>
      </div>
      <ul className="flex flex-wrap gap-2">
        {selectedValues.map((value) => (
          <li key={value}>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onRemove(value)}
              className="inline-flex min-h-[2.25rem] items-center gap-1.5 rounded-control border border-cofind-primary bg-cofind-surface px-2.5 py-1 text-xs font-semibold text-cofind-ink shadow-cofind-sm transition-colors hover:bg-cofind-paper focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cofind-secondary disabled:opacity-50"
              aria-label={`Hapus ${FACILITY_ATTRIBUTE_LABELS[value] || value}`}
            >
              <FacilityPillIcon value={value} className="text-cofind-secondary" />
              <span>{FACILITY_ATTRIBUTE_LABELS[value] || value}</span>
              <DismissIcon />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}