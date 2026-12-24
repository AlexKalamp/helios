/**
 * Fetches the weather forecast straight from Open-Meteo. It limits use per internet address,
 * and our free server shares its address with other apps, so the visitor's browser asks.
 */

import { ApiError, unreachable } from './api';

export interface WeatherRequest {
  url: string;
  params: Record<string, string | number>;
  coord_decimals: number;
  max_age_s: number;
}

export interface Weather {
  retrieved_at: string;
  timezone: string;
  hourly: Record<string, (number | null)[]>;
}

const STORAGE_KEY = 'helios.weather';
const TIMEOUT_MS = 20_000;

export async function getWeather(
  request: WeatherRequest,
  place: { latitude: number; longitude: number },
  storage: Storage = localStorage,
): Promise<Weather> {
  const url = new URL(request.url);
  for (const [name, value] of Object.entries(request.params)) {
    url.searchParams.set(name, String(value));
  }
  url.searchParams.set('latitude', place.latitude.toFixed(request.coord_decimals));
  url.searchParams.set('longitude', place.longitude.toFixed(request.coord_decimals));

  const kept = load(storage, url.href, request.max_age_s);
  if (kept) return kept;

  let response: Response;
  try {
    response = await fetch(url, { signal: AbortSignal.timeout(TIMEOUT_MS) });
  } catch {
    if (!navigator.onLine) throw unreachable();
    throw new ApiError(
      'Could not reach the weather service, Open-Meteo. An ad blocker or your network may be blocking it. Allow open-meteo.com and try again.',
    );
  }
  if (response.status === 429) {
    throw new ApiError(
      'The weather service has had too many requests from your network. Try again later.',
    );
  }
  const body = (await response.json().catch(() => null)) as Partial<Weather> | null;
  if (!response.ok || !body?.hourly || !body.timezone) {
    throw new ApiError('The weather service is not answering properly. Try again in a minute.');
  }
  const weather = {
    retrieved_at: new Date().toISOString(),
    timezone: body.timezone,
    hourly: body.hourly,
  };
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify({ url: url.href, weather }));
  } catch {
    // Saving is only a courtesy to Open-Meteo; without it the next visit asks again.
  }
  return weather;
}

function load(storage: Storage, url: string, maxAgeS: number): Weather | null {
  try {
    const kept = JSON.parse(storage.getItem(STORAGE_KEY) ?? 'null') as {
      url: string;
      weather: Weather;
    } | null;
    if (kept?.url !== url) return null;
    const ageMs = Date.now() - Date.parse(kept.weather.retrieved_at);
    return ageMs >= 0 && ageMs < maxAgeS * 1000 ? kept.weather : null;
  } catch {
    return null;
  }
}
