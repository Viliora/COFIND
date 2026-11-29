import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { buildAdminSearchCatalog, filterAdminSearchCatalog } from '../../config/adminNav';

export default function AdminFeatureSearch({ onNavigate, className = '' }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [highlightIndex, setHighlightIndex] = useState(0);
  const inputRef = useRef(null);
  const rootRef = useRef(null);

  const catalog = useMemo(() => buildAdminSearchCatalog(), []);

  const results = useMemo(
    () => (open ? filterAdminSearchCatalog(query, catalog) : []),
    [catalog, open, query],
  );

  const close = useCallback(() => {
    setOpen(false);
    setQuery('');
    setHighlightIndex(0);
  }, []);

  const selectEntry = useCallback(
    (entry) => {
      if (!entry) return;
      onNavigate({
        tabId: entry.tabId,
        sectionId: entry.sectionId,
      });
      close();
    },
    [close, onNavigate],
  );

  useEffect(() => {
    const onKeyDown = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setOpen(true);
        window.setTimeout(() => inputRef.current?.focus(), 0);
      }
      if (event.key === 'Escape') close();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [close]);

  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (event) => {
      if (rootRef.current && !rootRef.current.contains(event.target)) close();
    };
    document.addEventListener('mousedown', onPointerDown);
    return () => document.removeEventListener('mousedown', onPointerDown);
  }, [close, open]);

  useEffect(() => {
    setHighlightIndex(0);
  }, [query, results.length]);

  const handleInputKeyDown = (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setHighlightIndex((i) => Math.min(i + 1, Math.max(0, results.length - 1)));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setHighlightIndex((i) => Math.max(i - 1, 0));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      selectEntry(results[highlightIndex]);
    }
  };

  return (
    <div ref={rootRef} className={`relative w-full ${className}`}>
      <label className="sr-only" htmlFor="admin-feature-search">
        Cari tab atau bagian admin
      </label>
      <div className="flex items-center gap-2 rounded-panel border border-cofind-rule bg-cofind-paper px-3 py-2 shadow-cofind-sm transition-colors duration-200 focus-within:border-cofind-secondary focus-within:ring-2 focus-within:ring-cofind-secondary/20">
        <svg className="h-4 w-4 shrink-0 text-cofind-muted" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
          <path
            fillRule="evenodd"
            d="M9 3.5a5.5 5.5 0 100 11 5.5 5.5 0 000-11zM2 9a7 7 0 1112.452 4.391l3.328 3.329a.75.75 0 11-1.06 1.06l-3.329-3.328A7 7 0 012 9z"
            clipRule="evenodd"
          />
        </svg>
        <input
          ref={inputRef}
          id="admin-feature-search"
          type="search"
          autoComplete="off"
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={handleInputKeyDown}
          placeholder="Cari tab atau bagian…"
          className="min-w-0 flex-1 bg-transparent text-sm text-cofind-ink placeholder:text-cofind-muted focus:outline-none"
        />
        <kbd className="hidden shrink-0 rounded-md border border-cofind-rule bg-cofind-surface px-1.5 py-0.5 text-[10px] font-medium text-cofind-muted sm:inline">
          Ctrl+K
        </kbd>
      </div>

      {open ? (
        <div className="absolute left-0 right-0 top-[calc(100%+6px)] z-50 overflow-hidden rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-md">
          {results.length === 0 ? (
            <p className="px-3 py-4 text-sm text-cofind-muted">Tidak ada tab atau bagian yang cocok.</p>
          ) : (
            <ul className="max-h-80 overflow-y-auto py-1" role="listbox">
              {results.map((entry, index) => {
                const active = index === highlightIndex;
                return (
                  <li key={entry.key} role="option" aria-selected={active}>
                    <button
                      type="button"
                      onMouseEnter={() => setHighlightIndex(index)}
                      onClick={() => selectEntry(entry)}
                      className={`flex w-full cursor-pointer flex-col gap-0.5 px-3 py-2.5 text-left transition-colors ${
                        active
                          ? 'bg-cofind-paper text-cofind-ink'
                          : 'text-cofind-muted hover:bg-cofind-paper/80 hover:text-cofind-ink'
                      }`}
                    >
                      <span className="flex items-center gap-2 text-sm font-semibold text-cofind-ink">
                        {entry.label}
                        {entry.kind === 'tab' ? (
                          <span className="rounded-md bg-cofind-rule/80 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-cofind-muted">
                            Tab
                          </span>
                        ) : (
                          <span className="rounded-md bg-cofind-secondary/15 px-1.5 py-0.5 text-[10px] font-medium text-cofind-secondary">
                            Bagian
                          </span>
                        )}
                      </span>
                      <span className="text-xs leading-snug text-cofind-muted">
                        {entry.parentLabel ? `${entry.parentLabel} · ` : ''}
                        {entry.description}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      ) : null}
    </div>
  );
}