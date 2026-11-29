import React from 'react';
import { FacilityPillIcon, CheckIcon } from './icons/facilityPillIcons';

/**
 * Kluster atribut fasilitas — chip wrap (bukan carousel horizontal).
 */
export default function FacilityTagCarousel({
  groupId,
  groupLabel,
  options = [],
  selectedValues = [],
  onToggle,
  disabled = false,
  limitReached = false,
}) {
  return (
    <section
      aria-labelledby={`facility-group-${groupId}`}
      className="border-b border-cofind-rule pb-4 last:border-b-0 last:pb-0"
    >
      <h4
        id={`facility-group-${groupId}`}
        className="mb-2 text-sm font-semibold text-cofind-ink"
      >
        {groupLabel}
      </h4>
      <div role="group" className="flex flex-wrap gap-2">
        {options.map((option) => {
          const checked = selectedValues.includes(option.value);
          const blocked = !checked && limitReached;
          const inactive = disabled || blocked;

          return (
            <button
              key={option.value}
              type="button"
              disabled={inactive}
              title={option.desc || option.label}
              onClick={() => onToggle(option.value)}
              aria-pressed={checked}
              className={[
                'inline-flex min-h-[2.75rem] max-w-full items-center gap-2',
                'rounded-control border px-3 py-2 text-left text-sm font-medium',
                'transition-colors duration-200 ease-out',
                'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cofind-secondary',
                'disabled:cursor-not-allowed disabled:opacity-50',
                checked
                  ? 'border-cofind-primary bg-cofind-primary text-cofind-on-primary shadow-cofind-sm'
                  : 'border-cofind-rule bg-cofind-surface text-cofind-ink shadow-cofind-sm hover:border-cofind-muted hover:bg-cofind-paper',
              ].join(' ')}
            >
              <FacilityPillIcon
                value={option.value}
                className={checked ? 'opacity-95' : 'text-cofind-secondary'}
              />
              <span className="min-w-0 leading-snug">{option.label}</span>
              {checked ? (
                <CheckIcon className="ml-auto h-4 w-4 opacity-95" />
              ) : null}
            </button>
          );
        })}
      </div>
    </section>
  );
}