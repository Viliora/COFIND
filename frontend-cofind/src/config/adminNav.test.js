import { describe, expect, it } from 'vitest';
import {
  ADMIN_NAV_ITEMS,
  buildAdminSearchCatalog,
  filterAdminNavItems,
  filterAdminSearchCatalog,
} from './adminNav';

describe('filterAdminNavItems', () => {
  it('returns all items when query empty', () => {
    expect(filterAdminNavItems('', ADMIN_NAV_ITEMS)).toHaveLength(ADMIN_NAV_ITEMS.length);
  });

  it('matches label and keywords', () => {
    expect(filterAdminNavItems('laporan', ADMIN_NAV_ITEMS).map((i) => i.id)).toEqual(['reports']);
  });
});

describe('filterAdminSearchCatalog', () => {
  const catalog = buildAdminSearchCatalog();

  it('includes tabs and sections', () => {
    expect(catalog.length).toBeGreaterThan(ADMIN_NAV_ITEMS.length);
    expect(catalog.some((e) => e.kind === 'section' && e.sectionId === 'dashboard-kualitas-rekomendasi')).toBe(true);
  });

  it('finds dashboard subsection by keyword', () => {
    const hits = filterAdminSearchCatalog('pipeline telemetri', catalog);
    expect(hits.some((e) => e.sectionId === 'dashboard-pipeline-operasional')).toBe(true);
  });

  it('finds users subsection', () => {
    const hits = filterAdminSearchCatalog('tambah user', catalog);
    expect(hits.some((e) => e.sectionId === 'users-kelola-akun')).toBe(true);
  });
});