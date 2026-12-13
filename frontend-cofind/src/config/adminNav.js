export const ADMIN_NAV_ITEMS = [
  {
    id: 'dashboard',
    label: 'Dashboard',
    description: 'Ringkasan metrik, kualitas rekomendasi, permintaan pill, pipeline, kontribusi komunitas, dan status sistem.',
    keywords: ['analitik', 'grafik', 'statistik', 'metrik', 'overview'],
  },
  {
    id: 'users',
    label: 'Users',
    description: 'Kelola akun, role admin, dan status aktif pengguna.',
    keywords: ['pengguna', 'akun', 'admin', 'role', 'member', 'user'],
  },
  {
    id: 'facilities',
    label: 'Coffee Shop',
    description: 'Kelola data coffee shop, fasilitas, koordinat, dan pros/cons.',
    keywords: ['toko', 'kafe', 'tempat', 'fasilitas', 'lokasi', 'pros', 'cons', 'coffee'],
  },
  {
    id: 'reviews',
    label: 'Reviews',
    description: 'Moderasi ulasan, skor, foto, dan engagement komunitas.',
    keywords: ['ulasan', 'review', 'rating', 'moderasi', 'komentar'],
  },
  {
    id: 'reports',
    label: 'Reports',
    description: 'Tinjau laporan review dari user dan tindak lanjuti.',
    keywords: ['laporan', 'report', 'aduan', 'flag', 'pending', 'moderasi'],
  },
];

/** Sub-bagian dalam tiap tab — dipakai navigasi + scroll. */
export const ADMIN_PAGE_SECTIONS = [
  {
    id: 'dashboard-ringkasan-metrik',
    tabId: 'dashboard',
    label: 'Ringkasan metrik',
    description: 'Kartu KPI: pengguna, coffee shop, review, laporan, kualitas LLM.',
    keywords: ['kpi', 'stat', 'kartu', 'indikator', 'pending', 'llm'],
  },
  {
    id: 'dashboard-kualitas-rekomendasi',
    tabId: 'dashboard',
    label: 'Kualitas rekomendasi',
    description: 'Grafik feedback LLM dan per preferensi.',
    keywords: ['feedback', 'membantu', 'donut', 'preferensi', 'thumbs'],
  },
  {
    id: 'dashboard-pipeline-operasional',
    tabId: 'dashboard',
    label: 'Operasional pipeline',
    description: 'Request rekomendasi per hari, rincian hasil (berhasil, tanpa hasil, ditolak, error), latensi, dan token.',
    keywords: ['pipeline', 'telemetri', 'latensi', 'token', 'rerank', 'embedding', 'error', 'ditolak', 'tanpa hasil'],
  },
  {
    id: 'dashboard-permintaan-pill',
    tabId: 'dashboard',
    label: 'Permintaan pill',
    description: 'Pill yang paling sering diminta, dan berapa yang berakhir tanpa hasil.',
    keywords: ['pill', 'permintaan', 'aktivitas', 'fasilitas', 'tanpa hasil', 'demand'],
  },
  {
    id: 'dashboard-kontribusi-komunitas',
    tabId: 'dashboard',
    label: 'Kontribusi komunitas',
    description: 'Tren review, kontributor teratas, coffee shop paling di-review, dan aktivitas terbaru.',
    keywords: ['top', 'ranking', 'komunitas', 'review', 'tren', 'kontributor', 'aktivitas'],
  },
  {
    id: 'dashboard-status-sistem',
    tabId: 'dashboard',
    label: 'Status sistem',
    description: 'Ketersediaan LLM, cache Redis, cakupan embedding, dan event aplikasi 24 jam.',
    keywords: ['status', 'llm', 'redis', 'cache', 'embedding', 'event', 'kesehatan'],
  },
  {
    id: 'users-kelola-akun',
    tabId: 'users',
    label: 'Kelola akun user',
    description: 'Tambah user, edit role admin, dan status aktif.',
    keywords: ['tambah user', 'buat akun', 'password', 'edit user'],
  },
  {
    id: 'users-daftar-filter',
    tabId: 'users',
    label: 'Daftar & filter user',
    description: 'Cari user, filter role dan status, tabel pagination.',
    keywords: ['cari user', 'tabel', 'role', 'aktif', 'nonaktif', 'pagination'],
  },
  {
    id: 'facilities-kelola-toko',
    tabId: 'facilities',
    label: 'Kelola coffee shop',
    description: 'Tambah toko, edit metadata, koordinat, pros/cons, dan editor fasilitas JSON.',
    keywords: ['tambah coffee shop', 'tambah toko', 'edit toko', 'koordinat', 'google', 'json', 'jsonb', 'fasilitas'],
  },
  {
    id: 'facilities-daftar-filter',
    tabId: 'facilities',
    label: 'Daftar & filter coffee shop',
    description: 'Cari toko dan filter yang belum punya pros/cons.',
    keywords: ['cari toko', 'pros cons', 'tabel', 'pagination'],
  },
  {
    id: 'reviews-moderasi',
    tabId: 'reviews',
    label: 'Moderasi review',
    description: 'Cari ulasan, filter per coffee shop, hapus atau tinjau.',
    keywords: ['hapus review', 'filter shop', 'skor', 'foto', 'engagement'],
  },
  {
    id: 'reports-moderasi',
    tabId: 'reports',
    label: 'Moderasi laporan review',
    description: 'Status laporan, catatan admin, hapus review terkait.',
    keywords: ['pending', 'dismissed', 'resolved', 'moderasi', 'alasan laporan'],
  },
];

export function adminSectionElementId(sectionId) {
  return sectionId ? `admin-section-${sectionId}` : '';
}

function tabLabelById(tabId) {
  return ADMIN_NAV_ITEMS.find((t) => t.id === tabId)?.label || tabId;
}

function entryHaystack(entry) {
  const tabLabel = tabLabelById(entry.tabId);
  return [
    entry.tabId,
    tabLabel,
    entry.sectionId || '',
    entry.label,
    entry.description,
    ...(entry.keywords || []),
  ]
    .join(' ')
    .toLowerCase();
}

function matchesQuery(haystack, q) {
  if (!q) return true;
  return haystack.includes(q) || q.split(/\s+/).every((token) => haystack.includes(token));
}

/**
 * @returns {Array<{ key: string, kind: 'tab'|'section', tabId: string, sectionId: string|null, label: string, description: string, parentLabel: string|null }>}
 */
export function buildAdminSearchCatalog() {
  const tabs = ADMIN_NAV_ITEMS.map((tab) => ({
    key: `tab:${tab.id}`,
    kind: 'tab',
    tabId: tab.id,
    sectionId: null,
    label: tab.label,
    description: tab.description,
    keywords: tab.keywords || [],
    parentLabel: null,
  }));

  const sections = ADMIN_PAGE_SECTIONS.map((section) => ({
    key: `section:${section.id}`,
    kind: 'section',
    tabId: section.tabId,
    sectionId: section.id,
    label: section.label,
    description: section.description,
    keywords: section.keywords || [],
    parentLabel: tabLabelById(section.tabId),
  }));

  return [...tabs, ...sections];
}

/**
 * @param {string} query
 * @param {ReturnType<typeof buildAdminSearchCatalog>} [catalog]
 */
export function filterAdminSearchCatalog(query, catalog = buildAdminSearchCatalog()) {
  const q = String(query || '').trim().toLowerCase();
  if (!q) return catalog;
  return catalog.filter((entry) => matchesQuery(entryHaystack(entry), q));
}

/**
 * @param {string} query
 * @param {typeof ADMIN_NAV_ITEMS} items
 */
export function filterAdminNavItems(query, items = ADMIN_NAV_ITEMS) {
  const q = String(query || '').trim().toLowerCase();
  if (!q) return items;
  return items.filter((item) => {
    const haystack = [item.id, item.label, item.description, ...(item.keywords || [])].join(' ').toLowerCase();
    return matchesQuery(haystack, q);
  });
}