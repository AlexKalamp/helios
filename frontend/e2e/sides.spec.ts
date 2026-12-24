import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { mockBackend } from './mockBackend';

async function openWithTwoSides(page: Page) {
  await mockBackend(page);
  await page.goto('/');
  await expect(page.getByLabel('Direction (°)')).toHaveValue('180');
  await page.getByLabel('Direction (°)').fill('90');
  await page.getByLabel('Panels on a second roof side').check();
}

const dialOf = (page: Page) =>
  page.getByRole('img', { name: 'Roof direction and tilt', exact: true });

test('a second side starts as the back of the first', async ({ page }) => {
  await openWithTwoSides(page);

  await expect(page.getByLabel('Direction of side 2 (°)')).toHaveValue('270');
  await expect(page.getByLabel('Tilt of side 2 (°)')).toHaveValue('30');
  await expect(page.getByLabel('Size of side 2 (kWp)')).toHaveValue('5');
  await expect(page.getByText('Facing east and west, tilted 30°', { exact: true })).toBeVisible();

  await page.getByLabel('Size of side 2 (kWp)').fill('2');
  const sent = page.waitForRequest('**/api/plan');
  await page.getByRole('button', { name: 'Calculate' }).click();
  expect((await sent).postDataJSON().system).toMatchObject({
    azimuth: 90,
    kwp: 5,
    second: { tilt: 30, azimuth: 270, kwp: 2, panel_area_m2: null },
  });
  await expect(page.getByText('Your two sides together make')).toBeVisible();
  const heatmap = page.getByRole('img', { name: 'Yearly yield for every roof' });
  await expect(heatmap).toContainText('Side 1');
  await expect(heatmap).toContainText('Side 2');
});

test('without the second side nothing about it counts', async ({ page }) => {
  await openWithTwoSides(page);
  await page.getByLabel('Tilt of side 2 (°)').fill('500');
  await page.getByLabel('Panels on a second roof side').uncheck();

  await expect(page.getByLabel('Direction of side 2 (°)')).toBeHidden();
  await expect(page.getByText('Facing east, tilted 30°', { exact: true })).toBeVisible();
  const sent = page.waitForRequest('**/api/plan');
  await page.getByRole('button', { name: 'Calculate' }).click();
  expect((await sent).postDataJSON().system.second).toBeNull();
});

test('each side has its own handle on the dial', async ({ page }) => {
  await openWithTwoSides(page);
  const dial = dialOf(page);
  await dial.scrollIntoViewIfNeeded();
  const box = (await dial.boundingBox())!;
  const at = (x: number, y: number) =>
    [box.x + ((x + 1.2) / 2.4) * box.width, box.y + ((y + 1.2) / 2.4) * box.height] as const;

  // Drags the western handle to the south, past the other one's reach.
  await page.mouse.move(...at(-30 / 95, 0));
  await page.mouse.down();
  await page.mouse.move(...at(-0.3, 0.3), { steps: 4 });
  await page.mouse.move(...at(0, 45 / 95), { steps: 4 });
  await page.mouse.up();
  await expect(page.getByLabel('Direction of side 2 (°)')).toHaveValue('180');
  await expect(page.getByLabel('Tilt of side 2 (°)')).toHaveValue('45');
  await expect(page.getByLabel('Direction of side 1 (°)')).toHaveValue('90');

  // The longer description next to it must not push the dial from under the finger.
  expect(await dial.boundingBox()).toEqual(box);

  // A tap moves the nearest one.
  await page.mouse.click(...at(60 / 95, 0));
  await expect(page.getByLabel('Tilt of side 1 (°)')).toHaveValue('60');
  await expect(page.getByLabel('Direction of side 2 (°)')).toHaveValue('180');
});

test('a saved second side comes back as it was', async ({ page }) => {
  await openWithTwoSides(page);
  await page.getByLabel('Direction of side 2 (°)').fill('200');
  await page.getByRole('button', { name: 'Save system' }).click();

  await page.reload();

  await expect(page.getByLabel('Direction of side 2 (°)')).toHaveValue('200');
});

for (const [device, viewport] of [
  ['phone', { width: 375, height: 740 }],
  ['desktop', { width: 1280, height: 720 }],
] as const) {
  test(`two sides are accessible and fit on a ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await openWithTwoSides(page);

    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations).toEqual([]);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
  });
}
