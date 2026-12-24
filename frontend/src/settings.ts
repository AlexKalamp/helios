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
  /** Panels on a second roof side too; the fields below only count then. */
  twoSides: boolean;
  secondTilt: number;
  secondAzimuth: number;
  secondKwp: number;
  secondPanelArea: number;
  systemLossPct: number;
  tempCoeffPct: number;
  costPerKwp: number;
  pricePerKwh: number;
  exportPricePerKwh: number;
  annualUseKwh: number;
  batteryKwh: number;
  batteryCostPerKwh: number;
}

export interface Side {
  tilt: number;
  azimuth: number;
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
    twoSides: false,
    secondTilt: START_TILT,
    secondAzimuth: 0,
    secondKwp: 5,
    secondPanelArea: 25,
    systemLossPct: toPercent(defaults.system_loss),
    tempCoeffPct: toPercent(defaults.temp_coeff),
    costPerKwp: costs.cost_per_kwp,
    pricePerKwh: costs.price_per_kwh,
    exportPricePerKwh: costs.export_price_per_kwh,
    annualUseKwh: costs.annual_use_kwh,
    batteryKwh: costs.battery_kwh,
    batteryCostPerKwh: costs.battery_cost_per_kwh,
  };
}

/** One or two roof sides. */
export function sidesOf(settings: Settings): Side[] {
  const { tilt, azimuth, twoSides, secondTilt, secondAzimuth } = settings;
  const first = { tilt, azimuth };
  return twoSides ? [first, { tilt: secondTilt, azimuth: secondAzimuth }] : [first];
}

export function toPlanRequest(settings: Settings): PlanRequest {
  const size = (kwp: number, area: number) =>
    settings.sizeMode === 'area'
      ? { kwp: null, panel_area_m2: area }
      : { kwp, panel_area_m2: null };
  return {
    system: {
      latitude: settings.latitude,
      longitude: settings.longitude,
      tilt: settings.tilt,
      azimuth: settings.azimuth,
      ...size(settings.kwp, settings.panelArea),
      system_loss: toShare(settings.systemLossPct),
      temp_coeff: toShare(settings.tempCoeffPct),
      second: settings.twoSides
        ? {
            tilt: settings.secondTilt,
            azimuth: settings.secondAzimuth,
            ...size(settings.secondKwp, settings.secondPanelArea),
          }
        : null,
    },
    costs: {
      cost_per_kwp: settings.costPerKwp,
      price_per_kwh: settings.pricePerKwh,
      export_price_per_kwh: settings.exportPricePerKwh,
      annual_use_kwh: settings.annualUseKwh,
      battery_kwh: settings.batteryKwh,
      battery_cost_per_kwh: settings.batteryCostPerKwh,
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
export function loadSettings(storage: Storage, standard: Settings): Settings | null {
  let saved: Record<string, unknown>;
  try {
    const parsed: unknown = JSON.parse(storage.getItem(STORAGE_KEY) ?? 'null');
    if (typeof parsed !== 'object' || parsed === null) return null;
    saved = parsed as Record<string, unknown>;
  } catch {
    return null;
  }
  return complete(saved, standard);
}

/**
 * Fields added since these settings were saved or shared start at their standard values, and
 * fields that no longer exist are dropped. Returns null when they do not describe a system.
 */
export function complete(saved: Record<string, unknown>, standard: Settings): Settings | null {
  // Without these it is not a system someone described.
  if (!['latitude', 'longitude', 'tilt', 'azimuth'].every((key) => key in saved)) return null;
  const entries = Object.entries(standard).map(([key, value]) => [key, saved[key] ?? value]);
  const settings: unknown = Object.fromEntries(entries);
  return isSettings(settings, standard) ? settings : null;
}

function isSettings(value: unknown, standard: Settings): value is Settings {
  const { sizeMode, twoSides, ...numbers } = value as Record<string, unknown>;
  return (
    (sizeMode === 'kwp' || sizeMode === 'area') &&
    typeof twoSides === 'boolean' &&
    Object.keys(standard).every(
      (key) => key === 'sizeMode' || key === 'twoSides' || Number.isFinite(numbers[key]),
    )
  );
}
