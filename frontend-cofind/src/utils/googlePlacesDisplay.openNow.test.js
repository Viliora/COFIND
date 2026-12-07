import { describe, expect, it } from 'vitest';
import { computeOpenNowFromShop } from './googlePlacesDisplay.js';

describe('computeOpenNowFromShop', () => {
  const shop = {
    opening_hours_display: 'Jumat: 08.00-23.00',
    google_places_snapshot: null,
  };

  it('tutup sebelum jam buka (Jumat 03:14)', () => {
    const friday = new Date('2026-10-30T03:14:00+07:00');
    expect(computeOpenNowFromShop(shop, friday)).toBe(false);
  });

  it('buka di dalam rentang', () => {
    const friday = new Date('2026-10-30T12:00:00+07:00');
    expect(computeOpenNowFromShop(shop, friday)).toBe(true);
  });

  it('tutup setelah jam tutup', () => {
    const friday = new Date('2026-10-30T23:30:00+07:00');
    expect(computeOpenNowFromShop(shop, friday)).toBe(false);
  });
});
