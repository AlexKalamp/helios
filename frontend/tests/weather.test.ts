import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getWeather } from '../src/weather';

const REQUEST = {
  url: 'https://api.open-meteo.com/v1/forecast',
  params: { hourly: 'cloud_cover', forecast_days: 9 },
  coord_decimals: 2,
  max_age_s: 3600,
};
const PLACE = { latitude: 35.341234, longitude: 25.129 };
const BODY = { timezone: 'Europe/Athens', hourly: { cloud_cover: [10] } };

function fakeStorage(): Storage {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => void data.set(key, value),
  } as Storage;
}

function answer(reply: () => Response | Promise<Response>) {
  const fetch = vi.fn<(url: URL) => Promise<Response>>(() => Promise.resolve().then(reply));
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

beforeEach(() => {
  vi.useFakeTimers({ now: new Date('2026-12-21T05:00:00Z') });
  vi.stubGlobal('navigator', { onLine: true });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('getWeather', () => {
  it('asks for the place, rounded to about 1 km', async () => {
    const fetch = answer(() => Response.json(BODY));

    const weather = await getWeather(REQUEST, PLACE, fakeStorage());

    const params = fetch.mock.calls[0]![0].searchParams;
    expect(Object.fromEntries(params)).toEqual({
      hourly: 'cloud_cover',
      forecast_days: '9',
      latitude: '35.34',
      longitude: '25.13',
    });
    expect(weather).toEqual({ ...BODY, retrieved_at: '2026-12-21T05:00:00.000Z' });
  });

  it('keeps a forecast for an hour, with its original time', async () => {
    const fetch = answer(() => Response.json(BODY));
    const storage = fakeStorage();
    await getWeather(REQUEST, PLACE, storage);

    vi.advanceTimersByTime(59 * 60_000);
    const again = await getWeather(REQUEST, PLACE, storage);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(again.retrieved_at).toBe('2026-12-21T05:00:00.000Z');

    vi.advanceTimersByTime(2 * 60_000);
    await getWeather(REQUEST, PLACE, storage);
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it('asks again for another place', async () => {
    const fetch = answer(() => Response.json(BODY));
    const storage = fakeStorage();
    await getWeather(REQUEST, PLACE, storage);
    await getWeather(REQUEST, { latitude: 38, longitude: 23.7 }, storage);
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it('explains a blocked request', async () => {
    answer(() => Promise.reject(new TypeError('Failed to fetch')));
    await expect(getWeather(REQUEST, PLACE, fakeStorage())).rejects.toThrow('ad blocker');
  });

  it('says so when the visitor is offline', async () => {
    vi.stubGlobal('navigator', { onLine: false });
    answer(() => Promise.reject(new TypeError('Failed to fetch')));
    await expect(getWeather(REQUEST, PLACE, fakeStorage())).rejects.toThrow('You are offline');
  });

  it('explains a used-up allowance', async () => {
    answer(() => new Response('{}', { status: 429 }));
    await expect(getWeather(REQUEST, PLACE, fakeStorage())).rejects.toThrow('too many requests');
  });

  it('does not keep a broken answer', async () => {
    const storage = fakeStorage();
    answer(() => Response.json({ error: true }));
    await expect(getWeather(REQUEST, PLACE, storage)).rejects.toThrow('not answering properly');
    answer(() => Response.json(BODY));
    await expect(getWeather(REQUEST, PLACE, storage)).resolves.toMatchObject(BODY);
  });
});
