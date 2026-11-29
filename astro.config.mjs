// @ts-check
import { defineConfig } from 'astro/config';
import { loadEnv } from 'vite';
import remarkImages from './scripts/remark-images.mjs';
const env = loadEnv(process.env.NODE_ENV || 'production', process.cwd(), 'PUBLIC_');
const base = '/log';
const rawImageBase = process.env.PUBLIC_IMAGE_BASE ?? env.PUBLIC_IMAGE_BASE ?? `${base}/images`;
const imageBasePattern = /^(?:\/[^?#]*|https:\/\/[^/@?#]+(?:\/[^?#]*)?)$/;
const imageBaseMatch = imageBasePattern.exec(rawImageBase);
if (!imageBaseMatch || imageBaseMatch[0] !== rawImageBase) {
  throw new Error('Invalid PUBLIC_IMAGE_BASE: expected absolute path or HTTPS URL without query or fragment');
}
const IMAGE_BASE = rawImageBase.replace(/\/+$/, '');
export default defineConfig({
  // GitHub Pages project site: https://nanyeonk.github.io/log/
  cacheDir: process.env.ASTRO_CACHE_DIR || './node_modules/.astro',
  site: 'https://nanyeonk.github.io',
  base,
  vite: { define: { __IMAGE_BASE__: JSON.stringify(IMAGE_BASE) } },
  markdown: { remarkPlugins: [[remarkImages, IMAGE_BASE]] },
});
