/** Pill konteks aktivitas di beranda (rekomendasi berbasis review). */
export const CONTEXT_PILL_OPTIONS = [
  {
    label: 'Belajar/Baca Buku',
    value: 'belajar',
    desc: 'Suasana tenang dan kondusif untuk membaca buku atau mengerjakan tugas/skripsi.',
  },
  {
    label: 'Working Space/WFC',
    value: 'kerja',
    desc: 'Kebutuhan kerja remote/WFC berdurasi lama, laptopan, dan fokus deadline.',
  },
  {
    label: 'Main Game',
    value: 'bermain game',
    desc: 'Koneksi stabil untuk mabar game online tanpa pembatasan waktu ketat.',
  },
  {
    label: 'Meeting/Rapat',
    value: 'meeting_sosialisasi',
    desc: 'Kapasitas meja kelompok dan ruang yang nyaman untuk diskusi/rapat.',
  },
  {
    label: 'Ramah Keluarga',
    value: 'keluarga',
    desc: 'Tempat luas, ramah anak, nyaman untuk keluarga, dan menu variatif.',
  },
  {
    label: 'Foto-foto',
    value: 'instagrammable',
    desc: 'Estetika visual, pencahayaan bagus, dan spot foto untuk konten/feeds.',
  },
  {
    label: 'Nongkrong/Hangout',
    value: 'nongkrong_hangout',
    desc: 'Ngobrol lama, nongkrong atau nongki santai bareng teman tanpa agenda formal.',
  },
];

/**
 * Atribut fasilitas (tab Fasilitas). Multi-select per kluster carousel horizontal.
 * Nilai `value` = kunci preferensi di API (sinkron pill_config.FACILITY_ATTRIBUTE_PILLS).
 */
export const FACILITY_ATTRIBUTE_GROUPS = [
  {
    id: 'suasana',
    label: 'Suasana & atmosfer',
    options: [
      {
        label: 'Suasana tenang',
        value: 'suasana_tenang',
        desc: 'Untuk introvert, fokus belajar, atau kerja remote yang butuh ketenangan.',
      },
      {
        label: 'Outdoor area',
        value: 'area_outdoor',
        icon: '🌿',
        desc: 'Ruang terbuka hijau atau area luar yang nyaman.',
      },
      {
        label: 'Ruangan sejuk',
        value: 'ruangan_dingin',
        icon: '❄️',
        desc: 'Ruangan adem, AC atau sirkulasi udara nyaman.',
      },
      {
        label: 'Smoking area',
        value: 'smoking_area',
        icon: '🚬',
        desc: 'Area merokok terpisah yang nyaman.',
      },
      {
        label: 'Live music',
        value: 'live_music',
        icon: '🎵',
        desc: 'Hiburan musik langsung, cocok nongkrong malam.',
      },
    ],
  },
  {
    id: 'produktivitas',
    label: 'Kerja & digital',
    options: [
      {
        label: 'Wi-Fi cepat',
        value: 'wifi_kencang',
        icon: '📶',
        desc: 'Internet stabil, cepat untuk unggah/unduh.',
      },
      {
        label: 'Banyak colokan',
        value: 'banyak_colokan_terminal',
        icon: '🔌',
        desc: 'Steker listrik melimpah di meja.',
      },
      {
        label: 'Buka 24 jam',
        value: 'buka_24_jam',
        icon: '🌙',
        desc: 'Shift malam, begadang, atau kuliner tengah malam.',
      },
    ],
  },
  {
    id: 'keluarga_akses',
    label: 'Keluarga, hewan & akses',
    options: [
      {
        label: 'Ramah anak',
        value: 'ramah_anak',
        icon: '👶',
        desc: 'Fasilitas bermain atau menu khusus anak.',
      },
      {
        label: 'Ramah hewan',
        value: 'ramah_hewan',
        icon: '🐾',
        desc: 'Boleh membawa hewan peliharaan (anjing/kucing).',
      },
      {
        label: 'Akses kursi roda',
        value: 'akses_kursi_roda',
        icon: '♿',
        desc: 'Ramah disabilitas, lansia, atau pengguna stroller.',
      },
      {
        label: 'Parkir luas',
        value: 'parkir_luas',
        icon: '🅿️',
        desc: 'Parkir mobil dan motor aman tanpa membingungkan.',
      },
    ],
  },
  {
    id: 'fasilitas_umum',
    label: 'Fasilitas umum',
    options: [
      { label: 'Ada musholla', value: 'musholla', icon: '🕌', desc: 'Tempat beribadah orang muslim (salat).' },
      { label: 'Toilet bersih', value: 'toilet_bersih', icon: '🚻', desc: 'WC terawat dan higienis.' },
    ],
  },
  {
    id: 'menu',
    label: 'Menu',
    options: [
      {
        label: 'Menu lengkap',
        value: 'makanan_berat',
        icon: '🍽️',
        desc: 'Makanan berat dan minuman lengkap.',
      },
      { label: 'Dessert', value: 'dessert', icon: '🍰', desc: 'Kue, pastry, dan pencuci mulut.' },
    ],
  },
];

export const FACILITY_ATTRIBUTE_OPTIONS = FACILITY_ATTRIBUTE_GROUPS.flatMap(
  (group) => group.options,
);

export const FACILITY_ATTRIBUTE_LABELS = Object.fromEntries(
  FACILITY_ATTRIBUTE_OPTIONS.map((option) => [option.value, option.label]),
);

/** Chip idle — editorial surface, no gradient fills */
const PILL_IDLE =
  'border border-cofind-rule bg-cofind-surface text-cofind-ink shadow-cofind-sm hover:border-cofind-muted hover:bg-cofind-paper';

const PILL_SELECTED_PRIMARY =
  'border border-cofind-primary bg-cofind-primary text-cofind-on-primary shadow-cofind-md';

const PILL_SELECTED_SECONDARY =
  'border border-cofind-secondary bg-cofind-secondary text-cofind-on-secondary shadow-cofind-md';

/**
 * Gaya Tailwind per nilai pill: `idle` vs `selected` (solid tokens, no indigo/violet gradients).
 */
export const CONTEXT_PILL_THEMES = {
  belajar: {
    idle: PILL_IDLE,
    selected: PILL_SELECTED_SECONDARY,
  },
  kerja: {
    idle: PILL_IDLE,
    selected: PILL_SELECTED_PRIMARY,
  },
  'bermain game': {
    idle: PILL_IDLE,
    selected: 'border border-stone-700 bg-stone-700 text-white shadow-cofind-md',
  },
  meeting_sosialisasi: {
    idle: PILL_IDLE,
    selected: 'border border-amber-800 bg-amber-800 text-white shadow-cofind-md',
  },
  keluarga: {
    idle: PILL_IDLE,
    selected: 'border border-rose-800 bg-rose-800 text-white shadow-cofind-md',
  },
  instagrammable: {
    idle: PILL_IDLE,
    selected: PILL_SELECTED_PRIMARY,
  },
  nongkrong_hangout: {
    idle: PILL_IDLE,
    selected: PILL_SELECTED_SECONDARY,
  },
};

export const CONTEXT_PILL_THEME_DEFAULT = {
  idle: PILL_IDLE,
  selected: PILL_SELECTED_PRIMARY,
};