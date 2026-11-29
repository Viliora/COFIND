import React from 'react';
import { AdminNavIcon } from './adminNavIcons';

export default function AdminSidebar({ items, activeSection, onChangeSection }) {
  return (
    <aside className="w-full shrink-0 overflow-hidden rounded-panel border border-cofind-rule bg-cofind-surface shadow-cofind-sm lg:w-60 xl:w-64">
      <div className="border-b border-cofind-rule bg-cofind-paper px-5 py-4">
        <h1 className="font-display text-base font-semibold tracking-wide text-cofind-ink">
          Cofind Admin
        </h1>
        <p className="mt-0.5 text-xs leading-snug text-cofind-muted">Kelola data & moderasi</p>
      </div>

      <nav className="p-2" aria-label="Menu admin">
        {items.map((item) => {
          const isActive = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onChangeSection(item.id)}
              className={`mb-0.5 flex w-full cursor-pointer items-start gap-3 rounded-panel border px-3 py-2.5 text-left transition-colors duration-200 last:mb-0 ${
                isActive
                  ? 'border-cofind-secondary/35 bg-cofind-paper shadow-cofind-sm'
                  : 'border-transparent hover:border-cofind-rule hover:bg-cofind-paper'
              }`}
            >
              <span className={isActive ? 'text-cofind-secondary' : 'text-cofind-muted'}>
                <AdminNavIcon id={item.id} />
              </span>
              <span className="min-w-0 flex-1">
                <span
                  className={`block text-sm leading-tight ${
                    isActive ? 'font-semibold text-cofind-ink' : 'font-medium text-cofind-ink/90'
                  }`}
                >
                  {item.label}
                </span>
                {isActive ? (
                  <span className="mt-1 block text-[11px] font-normal leading-snug text-cofind-muted">
                    {item.description}
                  </span>
                ) : null}
              </span>
            </button>
          );
        })}
      </nav>
    </aside>
  );
}