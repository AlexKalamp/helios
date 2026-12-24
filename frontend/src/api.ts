/** Calls to the Helios backend. The browser never talks to PVGIS itself. */

import type { Weather, WeatherRequest } from './weather';

export interface Defaults {
  system_loss: number;
  temp_coeff: number;
  kwp_per_m2: number;
  roof_coverage: number;
  cities: { name: string; latitude: number; longitude: number }[];
  example_costs: PlanRequest['costs'];
  forecast_request: WeatherRequest;
}

interface SideRequest {
  tilt: number;
  azimuth: number;
  kwp: number | null;
  panel_area_m2: number | null;
}

export interface PlanRequest {
  system: SideRequest & {
    latitude: number;
    longitude: number;
    second: SideRequest | null;
    system_loss: number;
    temp_coeff: number;
  };
  costs: {
    cost_per_kwp: number;
    price_per_kwh: number;
    export_price_per_kwh: number;
    annual_use_kwh: number;
    battery_kwh: number;
    battery_cost_per_kwh: number;
  };
}

export interface Assumption {
  key: string;
  label: string;
  value: number;
  unit: string;
  source: string;
}

export interface Household {
  used_share: number;
  covered_share: number;
}

export interface Battery extends Household {
  capacity_kwh: number;
  cost: number;
  extra_savings: number;
  payback_years: number | null;
}

export interface Plan {
  kwp: number;
  annual_kwh: number;
  monthly_kwh: number[];
  specific_yield: number;
  economics: { installed_cost: number; annual_savings: number; payback_years: number | null };
  household: Household;
  batteries: Battery[];
  pvgis: {
    annual_kwh: number;
    monthly_kwh: number[];
    year_to_year_sd_kwh: number;
    difference: number;
  } | null;
  weather_source: { radiation_db: string; year_min: number; year_max: number };
  assumptions: Assumption[];
}

export interface RoofComparison {
  tilts: number[];
  azimuths: number[];
  specific_yield: number[][];
  best: { tilt: number; azimuth: number; specific_yield: number };
  yours: { specific_yield: number; share_of_best: number };
}

export interface BestHours {
  start: string;
  end: string;
}

export interface ForecastDay {
  date: string; // local to the roof
  energy_kwh: number;
  low_kwh: number;
  high_kwh: number;
  best_hours: BestHours | null;
}

export interface Forecast {
  kwp: number;
  timezone: string;
  retrieved_at: string;
  hours: { time: string; power_kw: number; cloud_cover: number; temp_air: number }[];
  days: ForecastDay[];
  assumptions: Assumption[];
}

/** An error whose message is written for the user. */
export class ApiError extends Error {}

const MESSAGES: Record<string, string> = {
  no_data_here:
    'There is no solar data for this spot, most likely because it is in the sea. Pick a point on land.',
  weather_unavailable: 'The weather service is not answering. Try again in a minute.',
};

/** The yearly answers come from PVGIS, which is stored on the server for the listed cities. */
const PVGIS_MESSAGES = {
  weather_unavailable:
    'PVGIS, the source of the yearly solar data, is not answering. Until it is back, only the cities in the list work here. The next 7 days work everywhere.',
};

async function call<T>(
  path: string,
  body?: unknown,
  messages: Record<string, string> = MESSAGES,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: body ? 'POST' : 'GET',
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : null,
    });
  } catch {
    throw unreachable();
  }
  if (response.ok) return (await response.json()) as T;
  const problem = (await response.json().catch(() => ({}))) as { code?: string };
  throw new ApiError(
    messages[problem.code ?? ''] ??
      MESSAGES[problem.code ?? ''] ??
      (response.status === 422
        ? 'Some of the numbers are out of range. Check the form and try again.'
        : 'Something went wrong on the server. Try again in a minute.'),
  );
}

export function unreachable(): ApiError {
  return new ApiError(
    navigator.onLine
      ? 'Could not reach the Helios server. Check your connection and try again.'
      : 'You are offline. Helios needs a connection to fetch weather data.',
  );
}

const SLOW_AFTER_MS = 2_500;
const ASK_AGAIN_AFTER_MS = 2_000;
const GIVE_UP_AFTER_MS = 120_000;

/**
 * Resolves once the server answers. The free host puts it to sleep when idle, and meanwhile
 * either lets requests hang or answers them with a page of its own.
 */
export async function waitForServer(onWaking: () => void): Promise<void> {
  const deadline = Date.now() + GIVE_UP_AFTER_MS;
  let told = false;
  const tell = () => {
    if (!told) onWaking();
    told = true;
  };
  const slow = setTimeout(tell, SLOW_AFTER_MS);
  try {
    while (Date.now() < deadline) {
      if (await isAwake()) return;
      tell();
      await new Promise((resolve) => setTimeout(resolve, ASK_AGAIN_AFTER_MS));
    }
  } finally {
    clearTimeout(slow);
  }
  throw new ApiError('The server did not start. Try again in a few minutes.');
}

async function isAwake(): Promise<boolean> {
  let response: Response;
  try {
    response = await fetch('/api/health', { cache: 'no-store' });
  } catch {
    throw unreachable();
  }
  if (!response.ok) return false;
  // The host's own page is HTML, which fails to parse.
  const body = (await response.json().catch(() => null)) as { status?: string } | null;
  return body?.status === 'ok';
}

export const getDefaults = () => call<Defaults>('/api/defaults');
export const getPlan = (request: PlanRequest) => call<Plan>('/api/plan', request, PVGIS_MESSAGES);
export const getForecast = (request: PlanRequest, weather: Weather) =>
  call<Forecast>('/api/forecast', { system: request.system, weather });
export const getRoofComparison = (request: PlanRequest) =>
  call<RoofComparison>('/api/optimize', { system: request.system }, PVGIS_MESSAGES);
