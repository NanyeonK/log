// @ts-check
import { defineConfig } from 'astro/config';
import { loadEnv } from 'vite';
import remarkImages from './scripts/remark-images.mjs';
const env = loadEnv(process.env.NODE_ENV || 'production', process.cwd(), 'PUBLIC_');
const base = '/log';
const IMAGE_BASE = (process.env.PUBLIC_IMAGE_BASE || env.PUBLIC_IMAGE_BASE || `${base}/images`).replace(/\/+$/, '');
export default defineConfig({
  // GitHub Pages project site: https://nanyeonk.github.io/log/
  site: 'https://nanyeonk.github.io',
  base,
  vite: { define: { __IMAGE_BASE__: JSON.stringify(IMAGE_BASE) } },
  markdown: { remarkPlugins: [[remarkImages, IMAGE_BASE]] },
});
