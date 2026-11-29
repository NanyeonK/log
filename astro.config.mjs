// @ts-check
import { defineConfig } from 'astro/config';
import { loadEnv } from 'vite';
import remarkImages from './scripts/remark-images.mjs';
const env = loadEnv(process.env.NODE_ENV || 'production', process.cwd(), 'PUBLIC_');
const base = '/log';
const IMAGE_BASE = (process.env.PUBLIC_IMAGE_BASE || env.PUBLIC_IMAGE_BASE || `${base}/images`).replace(/\/+$/, '');
if (/^https?:\/\//i.test(IMAGE_BASE)) {
  const url = new URL(IMAGE_BASE);
  if (url.username || url.password || url.search || url.hash) throw new Error('PUBLIC_IMAGE_BASE must not contain userinfo, query or fragment');
}
export default defineConfig({
  // GitHub Pages project site: https://nanyeonk.github.io/log/
  cacheDir: process.env.ASTRO_CACHE_DIR || './node_modules/.astro',
  site: 'https://nanyeonk.github.io',
  base,
  vite: { define: { __IMAGE_BASE__: JSON.stringify(IMAGE_BASE) } },
  markdown: { remarkPlugins: [[remarkImages, IMAGE_BASE]] },
});
