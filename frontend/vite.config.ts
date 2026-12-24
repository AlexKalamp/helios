import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

const PUBLIC_FILES = ['/icon.svg', '/icon-192.png', '/manifest.json'];
// Fonts for alphabets the page does not use; the browser still fetches them if ever needed.
const SKIPPED = /(cyrillic|vietnamese|latin-ext|greek-ext)/;

/** Writes sw.js with the exact list of files in this build. */
function serviceWorker(): Plugin {
  return {
    name: 'helios-service-worker',
    apply: 'build',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const built = Object.keys(bundle)
        .filter((file) => file !== 'index.html' && !SKIPPED.test(file))
        .map((file) => `/${file}`);
      const files = ['/', ...PUBLIC_FILES, ...built];
      const page = bundle['index.html'];
      const version = createHash('sha256').update(JSON.stringify(files));
      if (page?.type === 'asset') version.update(page.source);
      for (const file of PUBLIC_FILES) version.update(readFileSync(`public${file}`));
      const template = readFileSync('pwa/sw.js', 'utf8');
      version.update(template);
      this.emitFile({
        type: 'asset',
        fileName: 'sw.js',
        source: template
          .replace('__VERSION__', version.digest('hex').slice(0, 12))
          .replace('__FILES__', JSON.stringify(files)),
      });
    },
  };
}

export default defineConfig({
  plugins: [serviceWorker()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  test: { include: ['tests/**/*.test.ts'] },
});
