import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { mockBackend } from './mockBackend';

/** Opens the map close up, with the pin on a house of about 110 m² that is in the test tile. */
async function openAtHouse(page: Page) {
  await mockBackend(page);
  await page.goto('/');
  await page.getByLabel('Latitude').fill('35.23674');
  await page.getByLabel('Longitude').fill('25.15885');
  await page.getByRole('button', { name: 'Zoom in to the pin' }).click();
  await expect(page.getByText('Click your building')).toBeVisible();
}

/** Clicks the map at a distance in pixels from its centre. */
async function clickMap(page: Page, right: number, down: number) {
  const map = page.locator('#map');
  const box = (await map.boundingBox())!;
  await map.click({ position: { x: box.width / 2 + right, y: box.height / 2 + down } });
}

const roofCard = (page: Page) => page.locator('#roof');

test('clicking a building fills in location, direction and size', async ({ page }) => {
  await openAtHouse(page);

  await clickMap(page, 0, 0);

  await expect(roofCard(page)).toContainText('This building covers about 110 m²');
  await expect(page.getByLabel('South (195°)')).toBeChecked();
  await expect(page.getByLabel('Direction (°)')).toHaveValue('195');
  await expect(page.getByLabel('Panel area', { exact: true })).toBeChecked();
  await expect(page.getByLabel('Area covered by panels')).toHaveValue('38.6');
  await expect(page.locator('#map .outline')).toHaveCount(1);
  await expect(page.locator('#map')).toContainText('OpenMapTiles');

  const sent = page.waitForRequest('**/api/plan');
  await page.getByRole('button', { name: 'Calculate' }).click();
  expect((await sent).postDataJSON()).toMatchObject({
    system: { azimuth: 195, tilt: 30, kwp: null, panel_area_m2: 38.6 },
  });
});

test('the side and the covered share can be changed', async ({ page }) => {
  await openAtHouse(page);
  await clickMap(page, 0, 0);

  await page.getByLabel('East (105°)').check();
  await expect(page.getByLabel('Direction (°)')).toHaveValue('105');

  await page.getByLabel('Covered with panels').fill('50');
  await expect(page.getByLabel('Area covered by panels')).toHaveValue('55.2');
  await expect(roofCard(page)).toContainText('50%');

  await page.getByLabel('Tilt (°)').fill('10');
  await page.getByLabel('Flat roof').check();
  await expect(page.getByLabel('Direction (°)')).toHaveValue('180');
  await expect(page.getByLabel('Tilt (°)')).toHaveValue('30');
  await expect(page.getByLabel('Flat roof')).toBeChecked();

  // Clicking the same building again keeps what was chosen.
  await clickMap(page, 3, 3);
  await expect(page.getByLabel('Area covered by panels')).toHaveValue('55.2');
  await expect(page.getByLabel('Flat roof')).toBeChecked();
});

test('both sides of a pitched roof can be chosen', async ({ page }) => {
  await openAtHouse(page);
  await clickMap(page, 0, 0);

  await page.getByLabel('East and west (105° and 285°)').check();
  await expect(page.getByLabel('Direction of side 1 (°)')).toHaveValue('105');
  await expect(page.getByLabel('Direction of side 2 (°)')).toHaveValue('285');
  // As much on each side as there was on one.
  await expect(page.getByLabel('Panels on side 1 (m²)')).toHaveValue('38.6');
  await expect(page.getByLabel('Panels on side 2 (m²)')).toHaveValue('38.6');
  await expect(roofCard(page)).toContainText('70%');

  await page.getByLabel('Covered with panels').fill('50');
  await expect(page.getByLabel('Panels on side 1 (m²)')).toHaveValue('27.6');
  await expect(page.getByLabel('Panels on side 2 (m²)')).toHaveValue('27.6');

  await page.getByLabel('West (285°)').check();
  await expect(page.getByLabel('Panels on a second roof side')).not.toBeChecked();
  await expect(page.getByLabel('Direction (°)')).toHaveValue('285');
  await expect(roofCard(page)).toContainText('25%');
});

test('moving elsewhere removes the outline', async ({ page }) => {
  await openAtHouse(page);
  await clickMap(page, 0, 0);
  await expect(roofCard(page)).toBeVisible();

  await page.getByRole('combobox', { name: 'City' }).selectOption('Athens');

  await expect(roofCard(page)).toBeHidden();
  await expect(page.locator('#map .outline')).toHaveCount(0);
});

test('a spot without a building still sets the location', async ({ page }) => {
  await openAtHouse(page);
  await page.route('https://tiles.openfreemap.org/v1/**', (route) =>
    route.fulfill({ body: '', headers: { 'Access-Control-Allow-Origin': '*' } }),
  );

  await clickMap(page, 60, 60);

  await expect(page.getByText('No building is mapped here')).toBeVisible();
  await expect(page.getByLabel('Latitude')).not.toHaveValue('35.23674');
});

test('the location still works when the outlines cannot be loaded', async ({ page }) => {
  await openAtHouse(page);
  await page.route('https://tiles.openfreemap.org/**', (route) => route.abort());

  await clickMap(page, 60, 60);

  await expect(page.getByText('Building outlines could not be loaded')).toBeVisible();
  await expect(page.getByLabel('Latitude')).not.toHaveValue('35.23674');
});

test('a late answer does not bring back a place the user has left', async ({ page }) => {
  await openAtHouse(page);
  let answer = () => {};
  const waiting = new Promise<void>((resolve) => (answer = resolve));
  await page.route('https://tiles.openfreemap.org/v1/**', async (route) => {
    await waiting;
    await route.fallback();
  });
  await clickMap(page, 0, 0);
  await expect(page.getByText('Looking up the building')).toBeVisible();

  await page.getByRole('combobox', { name: 'City' }).selectOption('Athens');
  const answered = page.waitForResponse('https://tiles.openfreemap.org/v1/**');
  answer();
  await (await answered).finished();

  await expect(page.getByLabel('Latitude')).toHaveValue('37.98');
  await expect(roofCard(page)).toBeHidden();
});

test('a roof can be drawn, corrected and used', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await page.getByRole('button', { name: 'Draw the roof' }).click();
  const finish = page.getByRole('button', { name: 'Finish' });
  await expect(finish).toBeDisabled();

  await clickMap(page, -40, -30);
  await clickMap(page, 40, -30);
  await expect(page.getByText(/Last side \d+\.\d m/)).toBeVisible();
  await clickMap(page, 90, 90);
  await page.getByRole('button', { name: 'Undo corner' }).click();
  await expect(finish).toBeDisabled();
  await clickMap(page, 40, 30);
  await clickMap(page, -40, 30);
  await expect(page.locator('#map .corner')).toHaveCount(4);
  // Back at the first corner closes the shape.
  await clickMap(page, -38, -30);

  // 80 x 60 pixels at zoom 18, where one pixel is 0.487 m at Heraklion.
  await expect(roofCard(page)).toContainText(/You drew about 1,1[0-9]0 m²/);
  await expect(page.getByLabel('South (180°)')).toBeChecked();
  await expect(roofCard(page)).toContainText('100%');
  await expect(page.getByRole('button', { name: 'Draw the roof' })).toBeVisible();
});

test('a drawing whose sides cross is not accepted, and can be cancelled', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await expect(page.getByLabel('Latitude')).toHaveValue('35.34');
  await page.getByRole('button', { name: 'Draw the roof' }).click();
  for (const [x, y] of [
    [-40, -30],
    [40, 30],
    [40, -30],
    [-40, 30],
  ] as const) {
    await clickMap(page, x, y);
  }

  await page.getByRole('button', { name: 'Finish' }).click();
  await expect(page.getByText('The sides cross each other')).toBeVisible();

  await page.getByRole('button', { name: 'Cancel' }).click();
  await expect(page.locator('#map .corner')).toHaveCount(0);
  await expect(page.getByLabel('Latitude')).toHaveValue('35.34');
});

for (const [device, viewport] of [
  ['phone', { width: 375, height: 740 }],
  ['desktop', { width: 1280, height: 720 }],
] as const) {
  test(`the picked roof is accessible and fits on a ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await openAtHouse(page);
    await clickMap(page, 0, 0);
    await expect(roofCard(page)).toBeVisible();

    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations).toEqual([]);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
  });
}
