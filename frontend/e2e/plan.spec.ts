import { expect, test, type Page } from '@playwright/test';
import { DEFAULTS, OPTIMIZE, PLAN } from './responses';

/** Answers the API with recorded data and keeps map tiles off the network. */
async function mockBackend(page: Page) {
  const requests: { path: string; body: unknown }[] = [];
  await page.route('https://tile.openstreetmap.org/**', (route) => route.abort());
  await page.route('**/api/*', (route) => {
    const path = new URL(route.request().url()).pathname;
    requests.push({ path, body: route.request().postDataJSON() });
    const json = { '/api/defaults': DEFAULTS, '/api/plan': PLAN, '/api/optimize': OPTIMIZE }[path];
    return route.fulfill({ json });
  });
  return requests;
}

test('shows the yield, payback, best roof, cross-check and assumptions', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');

  const results = page.getByRole('region', { name: 'Results' });
  await expect(results).toContainText('7,750 kWh a year');
  await expect(results).toContainText('1,550 kWh');
  await expect(results).toContainText('about 7 years');
  await expect(results).toContainText('84% of the best');
  await expect(results).toContainText('2.1% above');
  await expect(results.getByRole('heading', { name: 'Assumptions' })).toBeVisible();
  await expect(results).toContainText('System losses');
  await expect(page.getByRole('contentinfo')).toContainText('PVGIS');
  await expect(page.getByRole('contentinfo')).toContainText('European Commission');
});

test('calculates again with the numbers the user typed', async ({ page }) => {
  const requests = await mockBackend(page);
  await page.goto('/');
  await expect(page.getByRole('region', { name: 'Results' })).toContainText('kWh a year');
  requests.length = 0;

  await page.getByLabel('Tilt (°)').fill('20');
  await expect(page.getByText('You changed the inputs')).toBeVisible();
  await page.getByRole('button', { name: 'Calculate' }).click();
  await expect(page.getByText('You changed the inputs')).toBeHidden();

  const plan = requests.find((request) => request.path === '/api/plan');
  expect(plan?.body).toMatchObject({ system: { tilt: 20, azimuth: 180, kwp: 5 } });
});

test('picks the location from the map', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  const before = await page.getByLabel('Latitude').inputValue();

  await page.locator('#map').click({ position: { x: 60, y: 60 } });

  await expect(page.getByLabel('Latitude')).not.toHaveValue(before);
});

test('remembers a saved system', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await expect(page.getByLabel('Tilt (°)')).toHaveValue('30');
  await page.getByLabel('Tilt (°)').fill('15');
  await page.getByRole('button', { name: 'Save system' }).click();
  await expect(page.getByText('Saved in this browser')).toBeVisible();

  await page.reload();

  await expect(page.getByLabel('Tilt (°)')).toHaveValue('15');
});

test('explains a point in the sea', async ({ page }) => {
  await mockBackend(page);
  await page.route('**/api/plan', (route) =>
    route.fulfill({ status: 422, json: { code: 'no_data_here', detail: 'Location over the sea' } }),
  );
  await page.goto('/');

  await expect(page.getByRole('alert')).toContainText('Pick a point on land');
});

test('fits a phone screen', async ({ page }) => {
  await mockBackend(page);
  await page.setViewportSize({ width: 375, height: 740 });
  await page.goto('/');
  await expect(page.getByRole('region', { name: 'Results' })).toContainText('kWh a year');

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBe(0);
});

test('sets the direction from the dial', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  const dial = page.getByRole('img', { name: 'Roof direction and tilt', exact: true });
  const box = (await dial.boundingBox())!;

  await dial.click({ position: { x: box.width * 0.7, y: box.height / 2 } });

  await expect(page.getByLabel('Direction (°)')).toHaveValue('90');
  await expect(page.getByText('Facing east')).toBeVisible();
});

for (const [device, viewport] of [
  ['phone', { width: 375, height: 740 }],
  ['desktop', { width: 1280, height: 720 }],
] as const) {
  test(`jumps to the answer after calculating on a ${device}`, async ({ page }) => {
    await mockBackend(page);
    await page.setViewportSize(viewport);
    await page.goto('/');
    const headline = page.getByRole('heading', { name: 'This roof would make' });
    await expect(headline).toBeAttached();

    await page.getByRole('button', { name: 'Calculate' }).click();

    await expect
      .poll(async () => {
        const top = (await headline.boundingBox())!.y;
        return top >= 0 && top < 150;
      })
      .toBe(true);
  });
}

test('shows a yield for each roof on the heatmap', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  const heatmap = page.getByRole('img', { name: 'Yearly yield for every roof' });
  await expect(page.getByText('Point at a roof')).toBeVisible();
  const box = (await heatmap.boundingBox())!;

  await heatmap.hover({ position: { x: box.width / 2, y: box.height * 0.15 } });

  await expect(page.getByText(/A roof facing north, tilted \d+° makes about/)).toBeVisible();
});
