import { access, cp, mkdir, mkdtemp, rm, symlink } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const work = await mkdtemp(path.join(root, '.fixture-work-'));
try {
  for (const item of ['src', 'public', 'scripts', 'astro.config.mjs', 'tsconfig.json', 'package.json']) {
    await cp(path.join(root, item), path.join(work, item), { recursive: true });
  }
  await rm(path.join(work, 'src/content/posts'), { recursive: true, force: true });
  await cp(path.join(root, 'tests/fixtures/site/posts'), path.join(work, 'src/content/posts'), { recursive: true });
  await mkdir(path.join(work, 'public/images'), { recursive: true });
  await cp(path.join(root, 'tests/fixtures/site/images'), path.join(work, 'public/images'), { recursive: true });
  await symlink(path.join(root, 'node_modules'), path.join(work, 'node_modules'), 'dir');
  const output = path.join(work, 'output');
  const result = spawnSync(process.execPath, [path.join(root, 'node_modules/astro/bin/astro.mjs'), 'build', '--outDir', output], { cwd: work, stdio: 'inherit', env: process.env });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`Fixture build exited with status ${result.status}`);
  try {
    await Promise.all(['index.html', 'en/index.html'].map((page) => access(path.join(output, page))));
  } catch {
    throw new Error('Fixture build did not generate both home pages');
  }
  await rm(path.join(root, 'dist-fixtures'), { recursive: true, force: true });
  await cp(output, path.join(root, 'dist-fixtures'), { recursive: true });
} finally {
  await rm(work, { recursive: true, force: true });
}
