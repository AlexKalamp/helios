import { describe, expect, it } from 'vitest';
import {
  loadSettings,
  saveSettings,
  settingsFromDefaults,
  toPlanRequest,
  type Settings,
} from '../src/settings';

const DEFAULTS = {
  system_loss: 0.14,
  temp_coeff: -0.004,
  kwp_per_m2: 0.2,
  roof_coverage: 0.35,
  cities: [],
  forecast_request: { url: '', params: {}, coord_decimals: 2, max_age_s: 3600 },
  example_costs: {
    cost_per_kwp: 1200,
    price_per_kwh: 0.2,
    self_consumption: 0.4,
    export_price_per_kwh: 0.05,
  },
};
const SETTINGS: Settings = settingsFromDefaults(DEFAULTS);

function fakeStorage(): Storage {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => void data.set(key, value),
  } as Storage;
}

describe('settings', () => {
  it('shows shares as percentages', () => {
    expect(SETTINGS.systemLossPct).toBe(14);
    expect(SETTINGS.tempCoeffPct).toBe(-0.4);
    expect(SETTINGS.selfConsumptionPct).toBe(40);
  });

  it('sends fractions back to the API without rounding noise', () => {
    const request = toPlanRequest(SETTINGS);

    expect(request.system.system_loss).toBe(0.14);
    expect(request.system.temp_coeff).toBe(-0.004);
    expect(request.costs.self_consumption).toBe(0.4);
  });

  it('sends only the chosen way of giving the size', () => {
    expect(toPlanRequest({ ...SETTINGS, sizeMode: 'kwp', kwp: 6 }).system).toMatchObject({
      kwp: 6,
      panel_area_m2: null,
    });
    expect(toPlanRequest({ ...SETTINGS, sizeMode: 'area', panelArea: 30 }).system).toMatchObject({
      kwp: null,
      panel_area_m2: 30,
    });
  });

  it('comes back after saving', () => {
    const storage = fakeStorage();
    saveSettings(storage, { ...SETTINGS, tilt: 12 });

    expect(loadSettings(storage)).toEqual({ ...SETTINGS, tilt: 12 });
  });

  it('ignores damaged or outdated saved data', () => {
    const storage = fakeStorage();
    expect(loadSettings(storage)).toBeNull();

    storage.setItem('helios.system', '{"tilt": 12}');
    expect(loadSettings(storage)).toBeNull();

    storage.setItem('helios.system', 'not json');
    expect(loadSettings(storage)).toBeNull();
  });

  it('survives a browser that blocks storage', () => {
    const blocked = {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('blocked');
      },
    } as unknown as Storage;

    expect(loadSettings(blocked)).toBeNull();
    expect(saveSettings(blocked, SETTINGS)).toBe(false);
  });
});
