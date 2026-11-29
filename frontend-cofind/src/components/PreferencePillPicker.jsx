import React, { useState } from 'react';
import {
  CONTEXT_PILL_OPTIONS,
  CONTEXT_PILL_THEMES,
  CONTEXT_PILL_THEME_DEFAULT,
  FACILITY_ATTRIBUTE_GROUPS,
  FACILITY_ATTRIBUTE_OPTIONS,
} from '../constants/reviewPills';
import FacilityTagCarousel from './FacilityTagCarousel';
import FacilitySelectedStrip from './FacilitySelectedStrip';

/** Sinkron recommendation/request_prefs.py _MAX_ATTRIBUTE_PILLS */
export const MAX_FACILITY_ATTRIBUTES = 3;

const TABS = [
  { id: 'activity', label: 'Aktivitas' },
  { id: 'facility', label: 'Fasilitas' },
];

export default function PreferencePillPicker({
  selectedActivities = [],
  selectedFacilities = [],
  onActivitiesChange,
  onFacilitiesChange,
  disabled = false,
  maxActivities = 1,
  maxFacilities = MAX_FACILITY_ATTRIBUTES,
}) {
  const [activeTab, setActiveTab] = useState('activity');

  const activityCount = selectedActivities.length;
  const facilityCount = selectedFacilities.length;
  const facilityLimitReached = facilityCount >= maxFacilities;

  const toggleActivity = (value) => {
    if (disabled) return;
    if (selectedActivities.includes(value)) {
      onActivitiesChange([]);
      return;
    }
    onActivitiesChange([value].slice(0, maxActivities));
  };

  const toggleFacility = (value) => {
    if (disabled) return;
    if (selectedFacilities.includes(value)) {
      onFacilitiesChange(selectedFacilities.filter((item) => item !== value));
      return;
    }
    if (facilityLimitReached) return;
    onFacilitiesChange([...selectedFacilities, value].slice(0, maxFacilities));
  };

  return (
    <div className="rounded-panel border border-cofind-rule bg-cofind-surface p-3 sm:p-4 shadow-cofind-sm">
      <div
        role="tablist"
        aria-label="Preferensi pill"
        className="mb-4 grid grid-cols-2 gap-px rounded-panel border border-cofind-rule bg-cofind-rule p-px"
      >
        {TABS.map((tab) => {
          const count = tab.id === 'activity' ? activityCount : facilityCount;
          const selected = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`tab-${tab.id}`}
              aria-selected={selected}
              aria-controls={`panel-${tab.id}`}
              disabled={disabled}
              onClick={() => setActiveTab(tab.id)}
              className={[
                'min-h-[2.75rem] rounded-[calc(var(--cofind-radius-panel)-1px)] px-3 py-2 text-sm font-semibold transition-colors',
                'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cofind-secondary',
                'disabled:cursor-not-allowed disabled:opacity-50',
                selected
                  ? 'bg-cofind-surface text-cofind-ink shadow-cofind-sm'
                  : 'bg-cofind-paper text-cofind-muted hover:text-cofind-ink',
              ].join(' ')}
            >
              <span className="inline-flex items-center justify-center gap-1.5">
                {tab.label}
                {count > 0 ? (
                  <span
                    className={[
                      'inline-flex min-w-[1.25rem] justify-center rounded-control px-1 text-[11px] font-bold tabular-nums',
                      selected
                        ? 'bg-cofind-primary text-cofind-on-primary'
                        : 'bg-cofind-rule text-cofind-ink',
                    ].join(' ')}
                  >
                    {count}
                  </span>
                ) : null}
              </span>
            </button>
          );
        })}
      </div>

      {activeTab === 'activity' && (
        <div
          role="tabpanel"
          id="panel-activity"
          aria-labelledby="tab-activity"
          className="space-y-3"
        >
          <p className="text-sm text-cofind-muted">
            Pilih satu aktivitas (opsional jika Anda hanya butuh fasilitas).
          </p>
          <div className="flex flex-wrap gap-2">
            {CONTEXT_PILL_OPTIONS.map((field) => {
              const isSelected = selectedActivities.includes(field.value);
              const theme = CONTEXT_PILL_THEMES[field.value] || CONTEXT_PILL_THEME_DEFAULT;
              return (
                <button
                  key={field.value}
                  type="button"
                  disabled={disabled}
                  onClick={() => toggleActivity(field.value)}
                  className={[
                    'min-h-[2.75rem] rounded-control px-3 py-2 text-sm font-semibold sm:px-4',
                    'transition-colors duration-200 ease-out',
                    'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cofind-secondary',
                    'disabled:cursor-not-allowed disabled:opacity-50',
                    isSelected ? theme.selected : theme.idle,
                  ].join(' ')}
                >
                  {field.label}
                </button>
              );
            })}
          </div>
          {selectedActivities.length > 0 && (() => {
            const selectedActivity = CONTEXT_PILL_OPTIONS.find(
              (option) => selectedActivities.includes(option.value),
            );
            if (!selectedActivity?.desc) return null;
            return (
              <p className="rounded-control border border-cofind-rule bg-cofind-paper px-3 py-2 text-sm text-cofind-ink">
                <span className="font-semibold">{selectedActivity.label}:</span>{' '}
                {selectedActivity.desc}
              </p>
            );
          })()}
        </div>
      )}

      {activeTab === 'facility' && (
        <div
          role="tabpanel"
          id="panel-facility"
          aria-labelledby="tab-facility"
          className="space-y-4"
        >
          <div className="space-y-1">
            <p className="text-sm text-cofind-muted">
              Pilih hingga {maxFacilities} atribut fasilitas. Aktivitas tidak wajib.
            </p>
            {facilityLimitReached && (
              <p className="text-sm font-medium text-amber-800 dark:text-amber-300">
                Batas {maxFacilities} tercapai — lepas satu pilihan untuk mengganti.
              </p>
            )}
          </div>

          <FacilitySelectedStrip
            selectedValues={selectedFacilities}
            maxSelected={maxFacilities}
            disabled={disabled}
            onRemove={toggleFacility}
            onClear={() => onFacilitiesChange([])}
          />

          <div className="space-y-4">
            {FACILITY_ATTRIBUTE_GROUPS.map((group) => (
              <FacilityTagCarousel
                key={group.id}
                groupId={group.id}
                groupLabel={group.label}
                options={group.options}
                selectedValues={selectedFacilities}
                onToggle={toggleFacility}
                disabled={disabled}
                limitReached={facilityLimitReached}
              />
            ))}
          </div>

          {selectedFacilities.length > 0 && (
            <div className="space-y-2 rounded-panel border border-cofind-rule bg-cofind-paper px-3 py-2.5">
              <p className="text-xs font-semibold text-cofind-muted">Catatan pilihan</p>
              {selectedFacilities.map((value) => {
                const opt = FACILITY_ATTRIBUTE_OPTIONS.find((o) => o.value === value);
                if (!opt?.desc) return null;
                return (
                  <p key={value} className="text-sm text-cofind-ink">
                    <span className="font-semibold">{opt.label}:</span> {opt.desc}
                  </p>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}