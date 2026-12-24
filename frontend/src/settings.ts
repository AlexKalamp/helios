/** The system description and costs, in the units the form shows (percent, not fractions). */

import type { Defaults, PlanRequest } from './api';

export interface Settings {
  latitude: number;
  longitude: number;
  tilt: number;
  azimuth: number;
  sizeMode: 'kwp' | 'area';
  kwp: number;
  panelArea: number;
  systemLossPct: number;
  tempCoeffPct: number;
  costPerKwp: number;
  pricePerKwh: number;
  selfConsumptionPct: number;
  exportPricePerKwh: number;
}

const STORAGE_KEY = 'helios.system';

const toPercent = (share: number) => Number((share * 100).toFixed(4));
const toShare = (percent: number) => Number((percent / 100).toFixed(6));

/** A common tilt, and about the best one for Greece. */
export const START_TILT = 30;

/** Starts at Heraklion with a south roof. */
export function settingsFromDefaults(defaults: Defaults): Settings {
  const costs = defaults.example_costs;
  return {
    latitude: 35.34,
    longitude: 25.13,
    tilt: START_TILT,
    azimuth: 180,
    sizeMode: 'kwp',
    kwp: 5,
    panelArea: 25,
    systemLossPct: toPercent(defaults.system_loss),
    tempCoeffPct: toPercent(defaults.temp_coeff),
    costPerKwp: costs.cost_per_kwp,
    pricePerKwh: costs.price_per_kwh,
    selfConsumptionPct: toPercent(costs.self_consumption),
    exportPricePerKwh: costs.export_price_per_kwh,
  };
}

export function toPlanRequest(settings: Settings): PlanRequest {
  const byArea = settings.sizeMode === 'area';
  return {
    system: {
      latitude: settings.latitude,
      longitude: settings.longitude,
      tilt: settings.tilt,
      azimuth: settings.azimuth,
      kwp: byArea ? null : settings.kwp,
      panel_area_m2: byArea ? settings.panelArea : null,
      system_loss: toShare(settings.systemLossPct),
      temp_coeff: toShare(settings.tempCoeffPct),
    },
    costs: {
      cost_per_kwp: settings.costPerKwp,
      price_per_kwh: settings.pricePerKwh,
      self_consumption: toShare(settings.selfConsumptionPct),
      export_price_per_kwh: settings.exportPricePerKwh,
    },
  };
}

/** Returns false when the browser does not allow saving. */
export function saveSettings(storage: Storage, settings: Settings): boolean {
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(settings));
    return true;
  } catch {
    return false;
  }
}

/** Returns null when nothing usable is saved. */
export function loadSettings(storage: Storage): Settings | null {
  try {
    const saved: unknown = JSON.parse(storage.getItem(STORAGE_KEY) ?? 'null');
    return isSettings(saved) ? saved : null;
  } catch {
    return null;
  }
}

function isSettings(value: unknown): value is Settings {
  if (typeof value !== 'object' || value === null) return false;
  const saved = value as Record<string, unknown>;
  const numbers = [
    'latitude',
    'longitude',
    'tilt',
    'azimuth',
    'kwp',
    'panelArea',
    'systemLossPct',
    'tempCoeffPct',
    'costPerKwp',
    'pricePerKwh',
    'selfConsumptionPct',
    'exportPricePerKwh',
  ];
  return (
    (saved.sizeMode === 'kwp' || saved.sizeMode === 'area') &&
    numbers.every((key) => Number.isFinite(saved[key]))
  );
}
