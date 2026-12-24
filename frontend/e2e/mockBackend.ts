import type { Page } from '@playwright/test';
import { DEFAULTS, FORECAST, OPTIMIZE, PLAN } from './responses';

/** Answers the API with recorded data and keeps map tiles off the network. */
export async function mockBackend(page: Page) {
  const requests: { path: string; body: unknown }[] = [];
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort());
  await page.route('https://api.open-meteo.com/**', (route) =>
    route.fulfill({ json: { timezone: 'Europe/Athens', hourly: { cloud_cover: [10] } } }),
  );
  await page.route('**/api/*', (route) => {
    const path = new URL(route.request().url()).pathname;
    requests.push({ path, body: route.request().postDataJSON() });
    const json = {
      '/api/health': { status: 'ok' },
      '/api/defaults': DEFAULTS,
      '/api/plan': PLAN,
      '/api/optimize': OPTIMIZE,
      '/api/forecast': FORECAST,
    }[path];
    return route.fulfill({ json });
  });
  return requests;
}
