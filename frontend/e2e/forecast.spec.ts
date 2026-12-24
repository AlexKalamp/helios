import { expect, test } from '@playwright/test';
import { mockBackend } from './mockBackend';
import { FORECAST } from './responses';

test('shows the week, the best hours and where the forecast comes from', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await page.getByRole('tab', { name: 'Next 7 days' }).click();

  const panel = page.getByRole('tabpanel', { name: 'Next 7 days' });
  await expect(panel.getByRole('heading', { level: 2 })).toContainText('over the next 7 days');
  await expect(panel).toContainText('Good time to run the washing machine: today, 11:00–14:00');
  const days = panel.getByRole('table', { name: 'Energy and best hours for each day' });
  await expect(days.getByRole('row')).toHaveCount(8);
  await expect(days).toContainText('Tomorrow');
  await expect(days.locator('.range')).toHaveCount(7);
  await expect(days.locator('.range').first()).toHaveText(/^\d+–\d+$/);
  await expect(panel).toContainText('8 of 10');
  await expect(panel).toContainText('21 December');
  await expect(panel.getByRole('link', { name: 'Weather data by Open-Meteo.com' })).toBeVisible();
  await expect(panel.getByRole('heading', { name: 'Assumptions' })).toBeVisible();
  await expect(panel).toContainText('System losses');
});

test('uses the same system for both tabs', async ({ page }) => {
  const requests = await mockBackend(page);
  await page.goto('/');
  await page.getByLabel('Tilt (°)').fill('20');
  await page.getByRole('tab', { name: 'Next 7 days' }).click();
  await expect(page.getByRole('heading', { name: 'over the next 7 days' })).toBeVisible();

  const forecast = requests.find((request) => request.path === '/api/forecast');
  expect(forecast?.body).toMatchObject({
    system: { tilt: 20, azimuth: 180, kwp: 5 },
    weather: { timezone: 'Europe/Athens', hourly: { cloud_cover: [10] } },
  });
});

test('changing the prices does not make the forecast out of date', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/#forecast');
  await expect(page.getByRole('heading', { name: 'over the next 7 days' })).toBeVisible();

  await page.getByLabel('Electricity price').fill('0.3');
  await expect(page.getByText('You changed the inputs')).toBeHidden();
  await page.getByLabel('Size (kWp)').fill('8');
  await expect(page.getByText('You changed the inputs')).toBeVisible();
});

test('opens on the forecast from a link, and tabs work with the arrow keys', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/#forecast');
  const forecastTab = page.getByRole('tab', { name: 'Next 7 days' });
  await expect(forecastTab).toHaveAttribute('aria-selected', 'true');

  await forecastTab.press('ArrowLeft');

  await expect(page.getByRole('tab', { name: 'Should I install?' })).toBeFocused();
  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
});

test('explains an outage and recovers', async ({ page }) => {
  await mockBackend(page);
  let down = true;
  await page.route('**/api/forecast', (route) =>
    down
      ? route.fulfill({ status: 503, json: { code: 'weather_unavailable', detail: 'x' } })
      : route.fallback(),
  );
  await page.goto('/#forecast');
  await expect(page.getByRole('alert')).toContainText('not answering');

  down = false;
  await page.getByRole('button', { name: 'Calculate' }).click();

  await expect(page.getByRole('alert')).toBeHidden();
  await expect(page.getByRole('heading', { name: 'over the next 7 days' })).toBeVisible();
});

test('explains blocked weather, and the yearly tab still works', async ({ page }) => {
  await mockBackend(page);
  await page.route('https://api.open-meteo.com/**', (route) => route.abort());
  await page.goto('/#forecast');
  await expect(page.getByRole('alert')).toContainText('ad blocker');

  await page.getByRole('tab', { name: 'Should I install?' }).click();
  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
  await expect(page.getByRole('alert')).toBeHidden();
});

test('the day table fits a narrow phone, also in the evening', async ({ page }) => {
  await mockBackend(page);
  const [today, tomorrow, ...rest] = FORECAST.days;
  const days = [{ ...today, best_hours: null }, { ...tomorrow, best_hours: null }, ...rest];
  await page.route('**/api/forecast', (route) => route.fulfill({ json: { ...FORECAST, days } }));
  await page.setViewportSize({ width: 340, height: 740 });
  await page.goto('/#forecast');
  await expect(page.getByText('None left')).toBeVisible();

  const { tableRight, pageOverflow } = await page.evaluate(() => ({
    tableRight: document.querySelector('#days')!.getBoundingClientRect().right,
    pageOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  }));
  expect(pageOverflow).toBe(0);
  expect(tableRight).toBeLessThanOrEqual(340 - 20);
});

test('a slow forecast does not leak into the other tab', async ({ page }) => {
  await mockBackend(page);
  let fail = () => {};
  const failed = new Promise<void>((resolve) => (fail = resolve));
  await page.route('**/api/forecast', async (route) => {
    await failed;
    await route.fulfill({ status: 503, json: { code: 'weather_unavailable', detail: 'x' } });
  });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
  await page.getByRole('tab', { name: 'Next 7 days' }).click();
  await expect(page.getByText('Fetching the latest forecast')).toBeVisible();

  await page.getByRole('tab', { name: 'Should I install?' }).click();
  await expect(page.getByText('Fetching the latest forecast')).toBeHidden();
  const response = page.waitForResponse('**/api/forecast');
  fail();
  await response;

  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
  await expect(page.getByRole('alert')).toBeHidden();
});

test('an app left open fetches a new forecast when it is used again', async ({ page }) => {
  const requests = await mockBackend(page);
  const forecasts = () => requests.filter(({ path }) => path === '/api/forecast').length;
  const comeBack = () => page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await page.clock.install();
  await page.goto('/#forecast');
  await expect(page.getByRole('heading', { name: 'over the next 7 days' })).toBeVisible();
  expect(forecasts()).toBe(1);

  await page.clock.fastForward('10:00');
  await comeBack();
  await page.getByRole('tab', { name: 'Should I install?' }).click();
  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
  await page.getByRole('tab', { name: 'Next 7 days' }).click();
  await expect(page.getByRole('heading', { name: 'over the next 7 days' })).toBeVisible();
  expect(forecasts()).toBe(1);

  await page.clock.fastForward('09:00:00');
  await comeBack();
  await expect.poll(forecasts).toBe(2);
});
