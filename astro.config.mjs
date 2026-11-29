// @ts-check
import { defineConfig } from 'astro/config';
import { loadEnv } from 'vite';
import remarkImages from './scripts/remark-images.mjs';
const env = loadEnv(process.env.NODE_ENV || 'production', process.cwd(), 'PUBLIC_');
const base = '/log';
const IMAGE_BASE = (process.env.PUBLIC_IMAGE_BASE || env.PUBLIC_IMAGE_BASE || `${base}/images`).replace(/\/+$/, '');
if (IMAGE_BASE.startsWith('/') && !IMAGE_BASE.startsWith('//')) {
  if (/[?#\s]/.test(IMAGE_BASE)) throw new Error('Invalid PUBLIC_IMAGE_BASE');
} else {
  let url;
  try { url = new URL(IMAGE_BASE); } catch { throw new Error('Invalid PUBLIC_IMAGE_BASE'); }
  if (url.protocol !== 'https:' || !url.hostname || url.username || url.password || /[?#\s]/.test(IMAGE_BASE)) throw new Error('Invalid PUBLIC_IMAGE_BASE');
}
export default defineConfig({
  // GitHub Pages project site: https://nanyeonk.github.io/log/
  cacheDir: process.env.ASTRO_CACHE_DIR || './node_modules/.astro',
  site: 'https://nanyeonk.github.io',
  base,
  vite: { define: { __IMAGE_BASE__: JSON.stringify(IMAGE_BASE) } },
  markdown: { remarkPlugins: [[remarkImages, IMAGE_BASE]] },
});
