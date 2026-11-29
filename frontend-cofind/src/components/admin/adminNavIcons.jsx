import React from 'react';

const iconClass = 'h-4 w-4 shrink-0';

export function AdminNavIcon({ id }) {
  switch (id) {
    case 'dashboard':
      return (
        <svg className={iconClass} viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden>
          <path strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" d="M4 13h6V4H4v9zm10 7h6v-9h-6v9zM4 20h6v-3H4v3zm10-10h6V4h-6v6z" />
        </svg>
      );
    case 'users':
      return (
        <svg className={iconClass} viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden>
          <path strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" d="M16 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2M9 11a4 4 0 100-8 4 4 0 000 8zm10 2v2a4 4 0 01-4 4h-1m4-6a4 4 0 10-8 0" />
        </svg>
      );
    case 'facilities':
      return (
        <svg className={iconClass} viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden>
          <path strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" d="M3 21h18M5 21V7l7-4 7 4v14M9 21v-6h6v6" />
        </svg>
      );
    case 'reviews':
      return (
        <svg className={iconClass} viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden>
          <path strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" d="M7 8h10M7 12h6m-6 8l-3 3V5a2 2 0 012-2h14a2 2 0 012 2v12a2 2 0 01-2 2H7z" />
        </svg>
      );
    case 'reports':
      return (
        <svg className={iconClass} viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden>
          <path strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" d="M12 9v4m0 4h.01M4.93 19h14.14c1.54 0 2.5-1.67 1.73-3L13.73 4c-.77-1.33-2.69-1.33-3.46 0L3.2 16c-.77 1.33.19 3 1.73 3z" />
        </svg>
      );
    default:
      return (
        <span className={`${iconClass} rounded-full bg-cofind-rule`} aria-hidden />
      );
  }
}