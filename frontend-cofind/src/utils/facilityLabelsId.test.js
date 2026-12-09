import { describe, expect, it } from 'vitest';

import { humanizeFacilitySnakeCase, localizeFacilityLabel } from './facilityLabelsId';
import { toReadableLabel } from './facilityTabItems';

describe('facilityLabelsId', () => {
  it('maps quick_bite to Indonesian without underscore', () => {
    expect(localizeFacilityLabel('quick_bite')).toBe('Cemilan cepat');
    expect(toReadableLabel('quick_bite')).toBe('Cemilan cepat');
  });

  it('never returns raw snake_case for unknown keys', () => {
    const label = localizeFacilityLabel('good_for_kids');
    expect(label).not.toMatch(/_/);
    expect(label.length).toBeGreaterThan(0);
  });

  it('humanizes partial tokens to readable Indonesian', () => {
    expect(humanizeFacilitySnakeCase('late_night_food')).toBe('Makanan larut malam');
  });
});