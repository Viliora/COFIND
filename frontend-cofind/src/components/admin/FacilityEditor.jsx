import React, { useMemo, useState } from 'react';
import { FACILITY_TAB_SPECS } from '../../config/facilityTabsConfig';

/**
 * Editor fasilitas coffee shop untuk admin.
 * Mode utama: formulir (toggle per fasilitas + tag teks). Mode lanjutan: JSON mentah.
 * Kunci/kelompok yang belum dikenal tetap dipertahankan saat disimpan.
 */

const ACCESSIBILITY_LABELS = {
  wheelchair_accessible_entrance: 'Pintu masuk ramah kursi roda',
  wheelchair_accessible_restroom: 'Toilet ramah kursi roda',
  wheelchair_accessible_parking: 'Parkir ramah kursi roda',
  wheelchair_accessible_seating: 'Tempat duduk ramah kursi roda',
};

const GROUP_ORDER = [
  'accessibility',
  'service_options',
  'highlights',
  'popular_for',
  'offerings',
  'dining_options',
  'amenities',
  'planning',
  'payments',
  'parking',
  'atmosphere',
  'crowd',
];

const HIDDEN_GROUPS = new Set(['meta']);

const ARRAY_GROUP_META = {
  atmosphere: {
    label: 'Suasana',
    hint: 'Kata kunci suasana, misalnya nyaman, santai, tenang.',
    placeholder: 'Tambah suasana, lalu tekan Enter',
  },
  crowd: {
    label: 'Tipe pengunjung',
    hint: 'Kelompok pengunjung yang dominan, misalnya mahasiswa, keluarga.',
    placeholder: 'Tambah tipe pengunjung, lalu tekan Enter',
  },
};

const GROUP_META = (() => {
  const meta = {};
  FACILITY_TAB_SPECS.forEach((spec) => {
    const key = spec.facilityKey || spec.id;
    meta[key] = {
      label: spec.label,
      labels: spec.labelMap || {},
      order: spec.keyOrder || [],
    };
  });
  meta.accessibility = {
    label: 'Aksesibilitas',
    labels: ACCESSIBILITY_LABELS,
    order: Object.keys(ACCESSIBILITY_LABELS),
  };
  return meta;
})();

function humanize(key) {
  const text = String(key || '').replace(/_/g, ' ').trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : '';
}

function cloneEntry(entry) {
  try {
    return JSON.parse(JSON.stringify(entry || {}));
  } catch {
    return {};
  }
}

function stringify(value) {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return '';
  }
}

function isArrayGroup(groupKey, value) {
  return Array.isArray(value) || (value === undefined && groupKey in ARRAY_GROUP_META);
}

function countEnabled(value) {
  if (Array.isArray(value)) return value.length;
  if (value && typeof value === 'object') {
    return Object.values(value).filter((item) => item === true).length;
  }
  return 0;
}

function CheckIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      className="h-3.5 w-3.5 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M3.5 8.5l3 3 6-7" />
    </svg>
  );
}

function ToggleChip({ label, active, onClick }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={`inline-flex min-h-[36px] cursor-pointer items-center gap-1.5 rounded-control border px-3 text-sm font-medium transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-1 ${
        active
          ? 'border-cofind-primary bg-cofind-primary text-cofind-on-primary hover:bg-cofind-primary-hover'
          : 'border-cofind-rule bg-cofind-surface text-cofind-ink hover:border-cofind-primary hover:bg-cofind-paper'
      }`}
    >
      {active ? <CheckIcon /> : null}
      {label}
    </button>
  );
}

function TagGroup({ items, placeholder, onAdd, onRemove }) {
  const [draft, setDraft] = useState('');

  const commit = () => {
    const value = draft.trim().slice(0, 200);
    if (!value) return;
    onAdd(value);
    setDraft('');
  };

  return (
    <div className="space-y-2.5">
      {items.length > 0 ? (
        <ul className="flex flex-wrap gap-2">
          {items.map((item, index) => (
            <li
              key={`${item}-${index}`}
              className="inline-flex min-h-[36px] items-center gap-1 rounded-control border border-cofind-rule bg-cofind-paper pl-3 pr-1 text-sm text-cofind-ink"
            >
              <span className="max-w-[18rem] truncate">{String(item)}</span>
              <button
                type="button"
                aria-label={`Hapus ${item}`}
                onClick={() => onRemove(index)}
                className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-control text-cofind-muted transition-colors duration-200 hover:bg-cofind-rule hover:text-cofind-ink focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary"
              >
                <svg viewBox="0 0 16 16" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <path d="M4 4l8 8M12 4l-8 8" />
                </svg>
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-cofind-muted">Belum ada data.</p>
      )}
      <div className="flex gap-2">
        <input
          type="text"
          value={draft}
          maxLength={200}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              commit();
            }
          }}
          placeholder={placeholder}
          aria-label={placeholder}
          className="min-h-[40px] min-w-0 flex-1 rounded-control border border-cofind-rule bg-cofind-paper px-3 text-sm text-cofind-ink transition-colors duration-200 hover:border-cofind-secondary focus:border-cofind-secondary focus:bg-cofind-surface focus:outline-none focus:ring-2 focus:ring-cofind-secondary sm:max-w-sm"
        />
        <button
          type="button"
          onClick={commit}
          disabled={!draft.trim()}
          className="inline-flex min-h-[40px] cursor-pointer items-center rounded-control border border-cofind-rule bg-cofind-surface px-4 text-sm font-medium text-cofind-ink transition-colors duration-200 hover:border-cofind-primary hover:bg-cofind-paper focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary disabled:cursor-not-allowed disabled:opacity-50"
        >
          Tambah
        </button>
      </div>
    </div>
  );
}

export default function FacilityEditor({ initialEntry, submitting, onSubmit, onCancel }) {
  const original = useMemo(() => stringify(initialEntry), [initialEntry]);
  const [draft, setDraft] = useState(() => cloneEntry(initialEntry));
  const [mode, setMode] = useState('form');
  const [jsonText, setJsonText] = useState('');
  const [jsonError, setJsonError] = useState('');
  const [query, setQuery] = useState('');

  const facilities = useMemo(
    () =>
      draft.facilities && typeof draft.facilities === 'object' && !Array.isArray(draft.facilities)
        ? draft.facilities
        : {},
    [draft.facilities],
  );

  const setFacilities = (updater) => {
    setDraft((prev) => {
      const current =
        prev.facilities && typeof prev.facilities === 'object' && !Array.isArray(prev.facilities)
          ? prev.facilities
          : {};
      return { ...prev, facilities: updater(current) };
    });
  };

  const groupKeys = useMemo(() => {
    const present = Object.keys(facilities).filter((key) => !HIDDEN_GROUPS.has(key));
    const known = GROUP_ORDER.filter((key) => !HIDDEN_GROUPS.has(key));
    const extras = present.filter((key) => !GROUP_ORDER.includes(key));
    return [...known, ...extras];
  }, [facilities]);

  const totalEnabled = groupKeys.reduce((sum, key) => sum + countEnabled(facilities[key]), 0);

  const parsedJson = useMemo(() => {
    if (mode !== 'json') return null;
    try {
      return JSON.parse(jsonText);
    } catch {
      return undefined;
    }
  }, [mode, jsonText]);

  const currentSerialized =
    mode === 'json' ? (parsedJson === undefined ? null : stringify(parsedJson)) : stringify(draft);
  const isDirty = currentSerialized === null ? true : currentSerialized !== original;

  const switchMode = (next) => {
    if (next === mode) return;
    if (next === 'json') {
      setJsonText(stringify(draft));
      setJsonError('');
      setMode('json');
      return;
    }
    try {
      const parsed = JSON.parse(jsonText);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('Isi JSON harus berupa objek.');
      }
      if (!parsed.facilities || typeof parsed.facilities !== 'object' || Array.isArray(parsed.facilities)) {
        throw new Error('Field "facilities" harus berupa objek.');
      }
      setDraft(parsed);
      setJsonError('');
      setMode('form');
    } catch (error) {
      setJsonError(`JSON belum valid: ${error.message}`);
    }
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    if (mode === 'json') {
      if (parsedJson === undefined) {
        setJsonError('JSON belum valid. Perbaiki dulu sebelum menyimpan.');
        return;
      }
      if (!parsedJson?.facilities || typeof parsedJson.facilities !== 'object' || Array.isArray(parsedJson.facilities)) {
        setJsonError('Field "facilities" harus berupa objek.');
        return;
      }
      onSubmit(parsedJson);
      return;
    }
    onSubmit(draft);
  };

  const toggleOption = (groupKey, optionKey) => {
    setFacilities((current) => {
      const group = current[groupKey] && typeof current[groupKey] === 'object' && !Array.isArray(current[groupKey])
        ? current[groupKey]
        : {};
      return { ...current, [groupKey]: { ...group, [optionKey]: !group[optionKey] } };
    });
  };

  const addTag = (groupKey, value) => {
    setFacilities((current) => {
      const list = Array.isArray(current[groupKey]) ? current[groupKey] : [];
      if (list.some((item) => String(item).toLowerCase() === value.toLowerCase())) return current;
      return { ...current, [groupKey]: [...list, value] };
    });
  };

  const removeTag = (groupKey, index) => {
    setFacilities((current) => {
      const list = Array.isArray(current[groupKey]) ? current[groupKey] : [];
      return { ...current, [groupKey]: list.filter((_, i) => i !== index) };
    });
  };

  const normalizedQuery = query.trim().toLowerCase();

  const renderGroup = (groupKey) => {
    const value = facilities[groupKey];
    const meta = GROUP_META[groupKey];
    const arrayMeta = ARRAY_GROUP_META[groupKey];
    const title = arrayMeta?.label || meta?.label || humanize(groupKey);
    const enabled = countEnabled(value);

    if (isArrayGroup(groupKey, value)) {
      if (normalizedQuery && !title.toLowerCase().includes(normalizedQuery)) return null;
      const items = Array.isArray(value) ? value : [];
      return (
        <section key={groupKey} className="space-y-3 border-t border-cofind-rule pt-5 first:border-t-0 first:pt-0">
          <div>
            <h4 className="text-sm font-semibold text-cofind-ink">
              {title} <span className="ml-1 font-normal tabular-nums text-cofind-muted">{enabled}</span>
            </h4>
            {arrayMeta?.hint ? <p className="mt-0.5 text-xs text-cofind-muted">{arrayMeta.hint}</p> : null}
          </div>
          <TagGroup
            items={items}
            placeholder={arrayMeta?.placeholder || 'Tambah item, lalu tekan Enter'}
            onAdd={(tag) => addTag(groupKey, tag)}
            onRemove={(index) => removeTag(groupKey, index)}
          />
        </section>
      );
    }

    const current = value && typeof value === 'object' ? value : {};
    const labels = meta?.labels || {};
    const orderedKeys = [
      ...(meta?.order || []),
      ...Object.keys(labels).filter((key) => !(meta?.order || []).includes(key)),
      ...Object.keys(current).filter((key) => !(key in labels) && !(meta?.order || []).includes(key)),
    ].filter((key, index, all) => all.indexOf(key) === index);

    const options = orderedKeys
      .map((key) => ({ key, label: labels[key] || humanize(key) }))
      .filter((option) => {
        if (!normalizedQuery) return true;
        return (
          option.label.toLowerCase().includes(normalizedQuery) || title.toLowerCase().includes(normalizedQuery)
        );
      });

    if (options.length === 0) return null;

    return (
      <section key={groupKey} className="space-y-3 border-t border-cofind-rule pt-5 first:border-t-0 first:pt-0">
        <h4 className="text-sm font-semibold text-cofind-ink">
          {title}{' '}
          <span className="ml-1 font-normal tabular-nums text-cofind-muted">
            {enabled} dari {orderedKeys.length}
          </span>
        </h4>
        <div className="flex flex-wrap gap-2">
          {options.map((option) => (
            <ToggleChip
              key={option.key}
              label={option.label}
              active={Boolean(current[option.key])}
              onClick={() => toggleOption(groupKey, option.key)}
            />
          ))}
        </div>
      </section>
    );
  };

  const renderedGroups = mode === 'form' ? groupKeys.map(renderGroup).filter(Boolean) : [];

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div
          role="tablist"
          aria-label="Mode editor"
          className="inline-flex self-start rounded-control border border-cofind-rule bg-cofind-paper p-1"
        >
          {[
            { id: 'form', label: 'Formulir' },
            { id: 'json', label: 'JSON lanjutan' },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={mode === tab.id}
              onClick={() => switchMode(tab.id)}
              className={`min-h-[36px] cursor-pointer rounded-control px-4 text-sm font-medium transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary ${
                mode === tab.id
                  ? 'bg-cofind-primary text-cofind-on-primary'
                  : 'text-cofind-ink hover:bg-cofind-rule'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        {mode === 'form' ? (
          <p className="text-sm tabular-nums text-cofind-muted" aria-live="polite">
            {totalEnabled} fasilitas aktif
          </p>
        ) : null}
      </div>

      {mode === 'form' ? (
        <>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Cari fasilitas, misalnya wifi atau parkir..."
            aria-label="Cari fasilitas"
            className="min-h-[44px] w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 text-sm text-cofind-ink transition-colors duration-200 hover:border-cofind-secondary focus:border-cofind-secondary focus:bg-cofind-surface focus:outline-none focus:ring-2 focus:ring-cofind-secondary"
          />
          <div className="max-h-[56vh] space-y-5 overflow-y-auto pr-1">
            {renderedGroups.length > 0 ? (
              renderedGroups
            ) : (
              <p className="py-8 text-center text-sm text-cofind-muted">
                Tidak ada fasilitas yang cocok dengan pencarian.
              </p>
            )}
          </div>
        </>
      ) : (
        <div className="space-y-2">
          <textarea
            value={jsonText}
            onChange={(event) => {
              setJsonText(event.target.value);
              setJsonError('');
            }}
            rows={22}
            spellCheck={false}
            aria-label="Isi JSON fasilitas"
            className="w-full rounded-control border border-cofind-rule bg-cofind-paper px-4 py-3 font-mono text-xs text-cofind-ink focus:border-cofind-secondary focus:outline-none focus:ring-2 focus:ring-cofind-secondary"
          />
          <p className="text-xs text-cofind-muted">
            Untuk perubahan yang tidak tersedia di formulir. Pastikan JSON tetap valid.
          </p>
        </div>
      )}

      {jsonError ? (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {jsonError}
        </p>
      ) : null}

      <div className="flex flex-col-reverse gap-3 border-t border-cofind-rule pt-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs text-cofind-muted">
          Data Google hanya diperbarui lewat sync Google Places, bukan dari sini.
        </p>
        <div className="flex items-center justify-end gap-3">
          <span className="text-xs text-cofind-muted" aria-live="polite">
            {isDirty ? 'Ada perubahan belum disimpan' : 'Belum ada perubahan'}
          </span>
          <button
            type="button"
            onClick={onCancel}
            className="min-h-[44px] cursor-pointer rounded-control border border-cofind-rule px-4 text-sm font-medium text-cofind-ink transition-colors duration-200 hover:border-cofind-primary hover:bg-cofind-paper focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={submitting || !isDirty}
            className="min-h-[44px] cursor-pointer rounded-control bg-cofind-primary px-5 text-sm font-medium text-cofind-on-primary transition-colors duration-200 hover:bg-cofind-primary-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-cofind-secondary focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting ? 'Menyimpan...' : 'Simpan perubahan'}
          </button>
        </div>
      </div>
    </form>
  );
}
