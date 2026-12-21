/** Calls to the Helios backend. The browser never talks to PVGIS itself. */

export interface Defaults {
  system_loss: number;
  temp_coeff: number;
  kwp_per_m2: number;
  example_costs: PlanRequest['costs'];
}

export interface PlanRequest {
  system: {
    latitude: number;
    longitude: number;
    tilt: number;
    azimuth: number;
    kwp: number | null;
    panel_area_m2: number | null;
    system_loss: number;
    temp_coeff: number;
  };
  costs: {
    cost_per_kwp: number;
    price_per_kwh: number;
    self_consumption: number;
    export_price_per_kwh: number;
  };
}

export interface Plan {
  kwp: number;
  annual_kwh: number;
  monthly_kwh: number[];
  specific_yield: number;
  economics: { installed_cost: number; annual_savings: number; payback_years: number | null };
  pvgis: {
    annual_kwh: number;
    monthly_kwh: number[];
    year_to_year_sd_kwh: number;
    difference: number;
  } | null;
  weather_source: { radiation_db: string; year_min: number; year_max: number };
  assumptions: { key: string; label: string; value: number; unit: string; source: string }[];
}

export interface RoofComparison {
  tilts: number[];
  azimuths: number[];
  specific_yield: number[][];
  best: { tilt: number; azimuth: number; specific_yield: number };
  yours: { specific_yield: number; share_of_best: number };
}

/** An error whose message is written for the user. */
export class ApiError extends Error {}

const MESSAGES: Record<string, string> = {
  no_data_here:
    'There is no solar data for this spot, most likely because it is in the sea. Pick a point on land.',
  weather_unavailable: 'The PVGIS weather service is not answering. Try again in a minute.',
};

async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: body ? 'POST' : 'GET',
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : null,
    });
  } catch {
    throw new ApiError('Could not reach the Helios server. Check your connection and try again.');
  }
  if (response.ok) return (await response.json()) as T;
  const problem = (await response.json().catch(() => ({}))) as { code?: string };
  throw new ApiError(
    MESSAGES[problem.code ?? ''] ??
      (response.status === 422
        ? 'Some of the numbers are out of range. Check the form and try again.'
        : 'Something went wrong on the server. Try again in a minute.'),
  );
}

export const getDefaults = () => call<Defaults>('/api/defaults');
export const getPlan = (request: PlanRequest) => call<Plan>('/api/plan', request);
export const getRoofComparison = (request: PlanRequest) =>
  call<RoofComparison>('/api/optimize', { system: request.system });
