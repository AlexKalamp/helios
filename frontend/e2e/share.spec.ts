import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { mockBackend } from './mockBackend';

const LINK =
  'latitude=35.34&longitude=25.13&tilt=20&azimuth=90&sizeMode=kwp&kwp=3' +
  '&twoSides=true&secondTilt=25&secondAzimuth=270&secondKwp=2&pricePerKwh=0.31';
const note = (page: Page) => page.locator('#shared');

test('a copied link opens the same system', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await mockBackend(page);
  await page.goto('/#forecast');
  await expect(page.getByLabel('Tilt (°)')).toHaveValue('30');
  await page.getByLabel('Tilt (°)').fill('17');
  await page.getByRole('button', { name: 'Share' }).click();
  await expect(page.getByText('Link copied')).toContainText('exact place of the roof');
  const link = await page.evaluate(() => navigator.clipboard.readText());

  const other = await context.newPage();
  const requests = await mockBackend(other);
  await other.goto(link);

  await expect(other.getByLabel('Tilt (°)')).toHaveValue('17');
  await expect(other.getByRole('tab', { name: 'Next 7 days' })).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await expect(note(other)).toContainText('comes from a link');
  await expect.poll(() => requests.some(({ path }) => path === '/api/forecast')).toBe(true);
});

test('shows the link when it cannot be copied', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined });
  });
  await mockBackend(page);
  await page.goto('/');
  await expect(page.getByLabel('Tilt (°)')).toHaveValue('30');

  await page.getByRole('button', { name: 'Share' }).click();

  await expect(page.getByLabel('Link to this system')).toHaveValue(/#plan\?latitude=35\.34&/);
  await page.getByLabel('Tilt (°)').fill('10');
  await expect(page.getByLabel('Link to this system')).toBeHidden();
});

test('a link leaves the saved system alone until it is saved', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await expect(page.getByLabel('Tilt (°)')).toHaveValue('30');
  await page.getByLabel('Tilt (°)').fill('11');
  await page.getByRole('button', { name: 'Save system' }).click();

  // Helios is already open, so only the part after the # changes.
  await page.goto(`/#plan?${LINK}`);
  await expect(page.getByLabel('Tilt of side 1 (°)')).toHaveValue('20');
  await expect(page.getByLabel('Tilt of side 2 (°)')).toHaveValue('25');
  await expect(page.getByLabel('Electricity price')).toHaveValue('0.31');
  await expect(note(page)).toContainText('replaces it');

  // It survives changing tabs and reloading.
  await page.getByRole('tab', { name: 'Next 7 days' }).click();
  await page.reload();
  await expect(page.getByLabel('Tilt of side 1 (°)')).toHaveValue('20');

  await page.goto('/');
  await expect(page.getByLabel('Tilt (°)')).toHaveValue('11');

  await page.goto(`/#plan?${LINK}`);
  await note(page).getByRole('button', { name: 'Save it' }).click();
  await expect(note(page)).toContainText('Saved in this browser');
  expect(new URL(page.url()).hash).toBe('');
  await page.reload();
  await expect(page.getByLabel('Tilt of side 1 (°)')).toHaveValue('20');
  await expect(note(page)).toBeHidden();
});

for (const [what, link] of [
  ['cut off', LINK.slice(0, 30)],
  ['out of range', LINK.replace('tilt=20', 'tilt=200')],
]) {
  test(`says so when a link is ${what}`, async ({ page }) => {
    await mockBackend(page);
    await page.goto(`/#plan?${link}`);

    await expect(note(page)).toContainText('damaged or incomplete');
    await expect(note(page).getByRole('button')).toBeHidden();
    await expect(page.getByLabel('Tilt (°)')).toHaveValue('30');
    await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
  });
}

for (const [device, viewport] of [
  ['phone', { width: 375, height: 740 }],
  ['desktop', { width: 1280, height: 720 }],
] as const) {
  test(`a shared system is accessible and fits on a ${device}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await mockBackend(page);
    await page.goto(`/#plan?${LINK}`);
    await expect(note(page)).toBeInViewport();
    await expect(page.getByText('Share of the best possible yield')).toBeVisible();

    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations).toEqual([]);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
  });
}
