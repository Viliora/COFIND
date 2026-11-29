import React, { useMemo, useState } from 'react';
import { FACILITY_TAB_SPECS } from '../config/facilityTabsConfig';
import { buildFacilityTabItems } from '../utils/facilityTabItems';
import { isLikelyEnglishFacilityText } from '../utils/facilityLabelsId';

const FacilitiesTab = ({ facilities, googleSnapshot }) => {
  const itemsByTabId = useMemo(
    () => buildFacilityTabItems(facilities, googleSnapshot),
    [facilities, googleSnapshot],
  );

  const tabConfigs = useMemo(
    () =>
      FACILITY_TAB_SPECS.map((spec) => ({
        key: spec.id,
        label: spec.label,
        items: itemsByTabId[spec.id] || [],
        emptyText: spec.emptyText,
        pillClassName: spec.pillClassName,
        iconContainerClassName: spec.iconContainerClassName,
        icon: <span className="text-[10px] leading-none" aria-hidden>{spec.emoji}</span>,
      })),
    [itemsByTabId],
  );

  const editorialRaw = (googleSnapshot?.editorial_summary || '').trim();
  const editorial = editorialRaw && !isLikelyEnglishFacilityText(editorialRaw) ? editorialRaw : '';

  const hasAnyData = tabConfigs.some((tab) => tab.items.length > 0) || editorial;

  const availableTabs = useMemo(
    () => tabConfigs.filter((tab) => tab.items.length > 0),
    [tabConfigs],
  );

  const [selectedTab, setSelectedTab] = useState(FACILITY_TAB_SPECS[0]?.id || 'accessibility');

  const activeTab = useMemo(() => {
    const activeKeyExists = availableTabs.some((tab) => tab.key === selectedTab);
    if (activeKeyExists) {
      return availableTabs.find((tab) => tab.key === selectedTab);
    }
    return availableTabs[0] || tabConfigs[0];
  }, [availableTabs, selectedTab, tabConfigs]);

  if (!facilities && !googleSnapshot) {
    return (
      <div className="rounded-panel border border-dashed border-cofind-rule px-4 py-6 text-center text-sm text-cofind-muted dark:border-zinc-600">
        Informasi belum tersedia
      </div>
    );
  }

  if (!hasAnyData) {
    return (
      <div className="rounded-panel border border-dashed border-cofind-rule bg-cofind-paper/50 px-4 py-6 text-center text-sm text-cofind-muted dark:border-zinc-600 dark:bg-zinc-900/40">
        Informasi fasilitas belum tersedia untuk tempat ini.
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-sm dark:border-zinc-700 dark:bg-zinc-800">
      <div className="p-3 sm:p-4">
        {editorial && (
          <p className="mb-3 rounded-control bg-cofind-paper/70 px-3 py-2 text-sm leading-relaxed text-cofind-ink dark:bg-zinc-900/50 dark:text-gray-200">
            {editorial}
          </p>
        )}

        <div
          className="slide-scroll-hover mb-3 flex gap-1 overflow-x-auto rounded-control border border-cofind-rule bg-cofind-paper/60 p-1 dark:border-zinc-600 dark:bg-zinc-900/40"
          role="tablist"
          aria-label="Kategori fasilitas"
        >
          {tabConfigs.map((tab) => {
            const isActive = activeTab?.key === tab.key;
            const isDisabled = tab.items.length === 0;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => !isDisabled && setSelectedTab(tab.key)}
                disabled={isDisabled}
                className={[
                  'inline-flex shrink-0 items-center gap-1.5 rounded-[calc(var(--radius-control,0.375rem)-2px)] px-2.5 py-1.5 text-xs font-medium transition-colors duration-200 sm:px-3',
                  isActive
                    ? 'bg-cofind-surface text-cofind-ink shadow-cofind-sm dark:bg-zinc-800 dark:text-white'
                    : 'text-cofind-muted',
                  isDisabled
                    ? 'cursor-not-allowed opacity-40'
                    : !isActive && 'hover:text-cofind-ink dark:hover:text-gray-200',
                ].join(' ')}
              >
                <span
                  className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] ${tab.iconContainerClassName}`}
                >
                  {tab.icon}
                </span>
                <span className="whitespace-nowrap">{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div
          className="border-t border-cofind-rule/80 pt-3 dark:border-zinc-600"
          role="tabpanel"
          aria-live="polite"
        >
          {activeTab.items.length > 0 ? (
            <ul className="flex flex-wrap gap-1.5">
              {activeTab.items.map((item) => (
                <li key={`${activeTab.key}-${item}`}>
                  <span
                    className={`inline-flex max-w-full items-center rounded-full px-2.5 py-1 text-xs font-medium leading-snug ${activeTab.pillClassName}`}
                  >
                    {item}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-cofind-muted">{activeTab.emptyText}</p>
          )}
        </div>
      </div>
    </div>
  );
};

export default FacilitiesTab;
