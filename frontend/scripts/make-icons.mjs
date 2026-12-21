/** Draws the PNG icons from the SVGs. Run by hand after changing them: node scripts/make-icons.mjs */
import { readFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const browser = await chromium.launch({ channel: 'chrome' });
for (const [source, target, size] of [
  ['icon', 'icon-192', 192],
  ['icon', 'icon-512', 512],
  ['icon-maskable', 'icon-maskable-512', 512],
  ['icon-maskable', 'apple-touch-icon', 180],
]) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  const svg = await readFile(`public/${source}.svg`, 'utf8');
  await page.setContent(`<style>body{margin:0}svg{display:block}</style>${svg}`);
  await page.screenshot({ path: `public/${target}.png`, omitBackground: true });
}
await browser.close();
