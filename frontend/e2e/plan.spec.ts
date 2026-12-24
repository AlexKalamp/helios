import { expect, test } from '@playwright/test';
import { mockBackend } from './mockBackend';

test('shows the yield, payback, best roof, cross-check and assumptions', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');

  const results = page.getByRole('region', { name: 'Results' });
  await expect(results).toContainText('7,750 kWh a year');
  await expect(results).toContainText('1,550 kWh');
  await expect(results).toContainText('about 9½ years');
  await expect(results).toContainText('84% of the best');
  await expect(results).toContainText('2.1% above');
  await expect(results.getByRole('heading', { name: 'Assumptions' })).toBeVisible();
  await expect(results).toContainText('System losses');
  await expect(page.getByRole('contentinfo')).toContainText('PVGIS');
  await expect(page.getByRole('contentinfo')).toContainText('European Commission');
});

test('calculates again with the numbers the user typed', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await expect(page.getByRole('region', { name: 'Results' })).toContainText('kWh a year');

  await page.getByLabel('Tilt (°)').fill('20');
  await expect(page.getByText('You changed the inputs')).toBeVisible();
  const sent = page.waitForRequest('**/api/plan');
  await page.getByRole('button', { name: 'Calculate' }).click();

  expect((await sent).postDataJSON()).toMatchObject({
    system: { tilt: 20, azimuth: 180, kwp: 5 },
  });
  await expect(page.getByText('You changed the inputs')).toBeHidden();
});

test('picks the location from the map', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await expect(page.getByLabel('Latitude')).toHaveValue('35.34');

  await page.locator('#map').click({ position: { x: 60, y: 60 } });

  await expect(page.getByLabel('Latitude')).not.toHaveValue('35.34');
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
  await expect(page.getByText('Facing east, tilted 45°', { exact: true })).toBeVisible();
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

test('says what still works while PVGIS is down', async ({ page }) => {
  await mockBackend(page);
  await page.route('**/api/plan', (route) =>
    route.fulfill({ status: 503, json: { code: 'weather_unavailable', detail: 'HTTP 302' } }),
  );
  await page.goto('/');

  await expect(page.getByRole('alert')).toContainText('PVGIS');
  await expect(page.getByRole('alert')).toContainText('cities in the list');
});

test('shows what a battery would change', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  const results = page.getByRole('region', { name: 'Results' });

  await expect(results).toContainText('about 20% of the output itself');
  await expect(results).toContainText('With a 5 kWh battery you would use 39%');
  await expect(results.getByRole('row', { name: /^10 kWh/ })).toContainText('18 years');

  await page.getByLabel('Battery size (kWh)').fill('0');
  await page.getByLabel('Your use (kWh a year)').fill('6000');
  const sent = page.waitForRequest('**/api/plan');
  await page.getByRole('button', { name: 'Calculate' }).click();
  expect((await sent).postDataJSON().costs).toMatchObject({
    annual_use_kwh: 6000,
    battery_kwh: 0,
    battery_cost_per_kwh: 500,
  });
  await expect(results).toContainText('Enter a battery size');
});
