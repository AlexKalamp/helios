import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { mockBackend } from './mockBackend';

const PHONE = { width: 375, height: 740 };

test('shows that the server is waking up, then carries on', async ({ page }) => {
  await mockBackend(page);
  let asleep = true;
  await page.route('**/api/health', (route) =>
    asleep ? route.fulfill({ status: 200, body: '<html>Starting</html>' }) : route.fallback(),
  );
  await page.goto('/');
  await expect(page.getByText('Waking up the server')).toBeVisible();

  asleep = false;

  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
  await expect(page.getByText('Waking up the server')).toBeHidden();
});

test('offers to try again when the start fails', async ({ page }) => {
  await mockBackend(page);
  let broken = true;
  await page.route('**/api/defaults', (route) =>
    broken ? route.fulfill({ status: 500, body: 'oops' }) : route.fallback(),
  );
  await page.goto('/');
  await expect(page.getByRole('alert')).toContainText('Something went wrong on the server');

  broken = false;
  await page.getByRole('button', { name: 'Try again' }).click();

  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
});

test('fills in the location of a chosen city', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  const city = page.getByRole('combobox', { name: 'City' });
  await expect(city).toHaveValue('Heraklion');

  await city.selectOption('Athens');
  await expect(page.getByLabel('Latitude')).toHaveValue('37.98');
  await expect(page.getByLabel('Longitude')).toHaveValue('23.73');

  await page.getByLabel('Latitude').fill('37.5');
  await expect(city).toHaveValue('');
});

test('a phone user with a saved system lands on the answer', async ({ page }) => {
  await mockBackend(page);
  await page.setViewportSize(PHONE);
  await page.goto('/');
  await expect(page.getByLabel('Tilt (°)')).toHaveValue('30');
  await page.getByRole('button', { name: 'Save system' }).click();

  await page.goto('/#forecast');
  await page.reload();

  await expect(page.getByRole('heading', { name: 'over the next 7 days' })).toBeInViewport();
  await expect(page.getByText('5 kWp, facing south, tilted 30°')).toBeVisible();
  await expect(page.getByLabel('Tilt (°)')).toBeHidden();
  await page.getByRole('button', { name: 'Change' }).click();
  await expect(page.getByLabel('Tilt (°)')).toBeVisible();
  // The map was hidden while it was created, so it has to notice its real size.
  await expect(page.locator('#map .pin')).toBeInViewport();
});

test('the form always stays open on a desktop', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await page.getByRole('button', { name: 'Calculate' }).click();

  await expect(page.getByLabel('Tilt (°)')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Change' })).toBeHidden();
});

for (const [device, viewport] of [
  ['phone', PHONE],
  ['desktop', { width: 1280, height: 800 }],
] as const) {
  for (const hash of ['', '#forecast']) {
    test(`has no accessibility problems (${device}, ${hash || 'plan'})`, async ({ page }) => {
      await mockBackend(page);
      await page.setViewportSize(viewport);
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.goto(`/${hash}`);
      await expect(page.getByRole('heading', { level: 2 }).first()).toContainText('kWh');
      if (!hash) await expect(page.getByText('Share of the best possible yield')).toBeVisible();

      const { violations } = await new AxeBuilder({ page }).analyze();

      expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(', ')}`)).toEqual(
        [],
      );
    });
  }
}

test.describe('installed app', () => {
  test.use({ serviceWorkers: 'allow' });

  test('can be installed', async ({ page, request }) => {
    await mockBackend(page);
    await page.goto('/');
    const href = await page.locator('link[rel=manifest]').getAttribute('href');
    const manifest = await (await request.get(href!)).json();

    expect(manifest).toMatchObject({ short_name: 'Helios', display: 'standalone', start_url: '/' });
    expect(manifest.icons.map((icon: { sizes: string }) => icon.sizes)).toEqual(
      expect.arrayContaining(['192x192', '512x512']),
    );
    for (const icon of manifest.icons) {
      const response = await request.get(icon.src);
      expect(response.headers()['content-type']).toBe(icon.type);
    }
  });

  test('opens without a connection and says it is offline', async ({ page, context }) => {
    await mockBackend(page);
    await page.goto('/');
    await page.evaluate(() => navigator.serviceWorker.ready);
    await page.unrouteAll();
    await context.setOffline(true);

    await page.reload();

    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await expect(page.getByRole('alert')).toContainText('You are offline');
  });

  test('stores the page but never map tiles or answers', async ({ page }) => {
    await mockBackend(page);
    await page.goto('/');
    await page.evaluate(() => navigator.serviceWorker.ready);
    await page.reload();
    await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();

    const stored = await page.evaluate(async () => {
      const urls: string[] = [];
      for (const name of await caches.keys()) {
        for (const request of await (await caches.open(name)).keys()) urls.push(request.url);
      }
      return urls;
    });

    expect(stored.some((url) => url.endsWith('.js'))).toBe(true);
    expect(stored.filter((url) => /openstreetmap|\/api\//.test(url))).toEqual([]);
  });
});

test('says why a tab is empty when the form has a mistake', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
  await page.getByLabel('Tilt (°)').fill('');

  await page.getByRole('tab', { name: 'Next 7 days' }).click();
  await expect(page.getByRole('alert')).toContainText('missing or out of range');

  await page.getByRole('tab', { name: 'Should I install?' }).click();
  await expect(page.getByRole('alert')).toBeHidden();
  await expect(page.getByRole('heading', { name: 'This roof would make' })).toBeVisible();
});
