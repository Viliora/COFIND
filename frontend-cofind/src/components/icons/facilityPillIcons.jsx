import React from 'react';

function IconBase({ children, className = '' }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`h-4 w-4 shrink-0 ${className}`}
      aria-hidden
    >
      {children}
    </svg>
  );
}

const ICONS = {
  quiet: (
    <IconBase>
      <path d="M11 5L6 9H3v6h3l5 4V5z" />
      <path d="M15.5 9.5a4 4 0 0 1 0 5" />
    </IconBase>
  ),
  outdoor: (
    <IconBase>
      <path d="M12 22V8" />
      <path d="M5 12l7-7 7 7" />
      <path d="M5 19h14" />
    </IconBase>
  ),
  ac: (
    <IconBase>
      <path d="M12 3v18" />
      <path d="M4 9h16" />
      <path d="M4 15h16" />
    </IconBase>
  ),
  smoking: (
    <IconBase>
      <path d="M4 18h6" />
      <path d="M16 18h4" />
      <path d="M18 14v4" />
      <path d="M20 10v2" />
    </IconBase>
  ),
  music: (
    <IconBase>
      <path d="M9 18V6l10-2v12" />
      <circle cx="7" cy="18" r="2" />
      <circle cx="17" cy="16" r="2" />
    </IconBase>
  ),
  gem: (
    <IconBase>
      <path d="M6 3h12l4 6-10 12L2 9z" />
    </IconBase>
  ),
  vintage: (
    <IconBase>
      <path d="M4 20h16" />
      <path d="M6 20V8l6-4 6 4v12" />
      <path d="M10 12h4" />
    </IconBase>
  ),
  photo: (
    <IconBase>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <circle cx="8.5" cy="10.5" r="1.5" />
      <path d="M21 17l-5-5-4 4-2-2-4 4" />
    </IconBase>
  ),
  wifi: (
    <IconBase>
      <path d="M5 12.5a14 14 0 0 1 14 0" />
      <path d="M8.5 16a8.5 8.5 0 0 1 7 0" />
      <path d="M12 20h.01" />
    </IconBase>
  ),
  outlet: (
    <IconBase>
      <rect x="4" y="4" width="16" height="16" rx="2" />
      <path d="M9 9v6" />
      <path d="M15 9v6" />
    </IconBase>
  ),
  laptop: (
    <IconBase>
      <rect x="3" y="6" width="18" height="11" rx="2" />
      <path d="M2 19h20" />
    </IconBase>
  ),
  cowork: (
    <IconBase>
      <path d="M3 21V8l9-4 9 4v13" />
      <path d="M9 21V12h6v9" />
    </IconBase>
  ),
  door: (
    <IconBase>
      <path d="M13 4h5v16h-5z" />
      <path d="M9 4H4v16h5z" />
      <circle cx="12" cy="12" r="1" />
    </IconBase>
  ),
  night: (
    <IconBase>
      <path d="M21 14A8 8 0 1 1 10 3a6 6 0 0 0 11 11z" />
    </IconBase>
  ),
  child: (
    <IconBase>
      <circle cx="12" cy="8" r="3" />
      <path d="M6 20v-1a6 6 0 0 1 12 0v1" />
    </IconBase>
  ),
  pet: (
    <IconBase>
      <circle cx="11" cy="6" r="2" />
      <circle cx="6" cy="10" r="2" />
      <circle cx="16" cy="10" r="2" />
      <circle cx="8" cy="16" r="2" />
      <circle cx="14" cy="16" r="2" />
    </IconBase>
  ),
  wheelchair: (
    <IconBase>
      <circle cx="9" cy="7" r="2" />
      <path d="M5 20l4-8h4l2 4" />
      <circle cx="17" cy="18" r="3" />
    </IconBase>
  ),
  parking: (
    <IconBase>
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <path d="M9 8h4a3 3 0 0 1 0 6H9z" />
    </IconBase>
  ),
  mosque: (
    <IconBase>
      <path d="M12 3v3" />
      <path d="M8 6h8" />
      <path d="M6 21V10l6-4 6 4v11" />
    </IconBase>
  ),
  toilet: (
    <IconBase>
      <path d="M9 3h6v4H9z" />
      <path d="M8 10h8v8a3 3 0 0 1-6 0v-8z" />
    </IconBase>
  ),
  meal: (
    <IconBase>
      <path d="M4 10v9" />
      <path d="M4 10c2-2 4-2 4 0v9" />
      <path d="M16 10v9" />
      <path d="M16 10c2-2 4-2 4 0v9" />
      <path d="M12 4v15" />
    </IconBase>
  ),
  dessert: (
    <IconBase>
      <path d="M12 5v14" />
      <path d="M6 19h12" />
      <path d="M8 5h8l-1 4H9z" />
    </IconBase>
  ),
  default: (
    <IconBase>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 8v4" />
      <path d="M12 16h.01" />
    </IconBase>
  ),
};

/** Peta nilai atribut fasilitas → kunci ikon SVG. */
export const FACILITY_ICON_BY_VALUE = {
  suasana_tenang: 'quiet',
  area_outdoor: 'outdoor',
  ruangan_dingin: 'ac',
  smoking_area: 'smoking',
  live_music: 'music',
  wifi_kencang: 'wifi',
  banyak_colokan_terminal: 'outlet',
  buka_24_jam: 'night',
  ramah_anak: 'child',
  ramah_hewan: 'pet',
  akses_kursi_roda: 'wheelchair',
  parkir_luas: 'parking',
  musholla: 'mosque',
  toilet_bersih: 'toilet',
  makanan_berat: 'meal',
  dessert: 'dessert',
};

export function FacilityPillIcon({ value, className }) {
  const key = FACILITY_ICON_BY_VALUE[value] || 'default';
  const icon = ICONS[key] || ICONS.default;
  return React.cloneElement(icon, {
    className: `h-4 w-4 shrink-0 ${className || ''}`.trim(),
  });
}

export function CheckIcon({ className = '' }) {
  return (
    <IconBase className={className}>
      <path d="M20 6 9 17l-5-5" />
    </IconBase>
  );
}