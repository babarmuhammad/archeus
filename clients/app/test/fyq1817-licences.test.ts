// The built app holds copies of these packages, and their licences ask that the
// notice goes with every copy. `public/` is copied into the build as it is.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';

const read = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');

test('every package built into the app has its licence shipped with it', () => {
  const shipped = read('../public/THIRD-PARTY-LICENSES.txt');
  const { packages } = JSON.parse(read('../package-lock.json')) as { packages: Record<string, { dev?: boolean; license?: string }> };
  const runtime = Object.entries(packages).filter(([path, p]) => path && !p.dev);
  assert.ok(runtime.length >= 4);
  for (const [path, p] of runtime) {
    const name = path.split('node_modules/').at(-1)!;
    assert.equal(p.license, 'MIT', `${name}: only MIT texts are in the file so far`);
    assert.match(shipped, new RegExp(`^- ${name}$`, 'm'), name);
    const own = new URL(`../${path}/LICENSE`, import.meta.url);
    if (existsSync(own)) assert.ok(shipped.includes(readFileSync(own, 'utf8').replace(/\r\n/g, '\n').trim()), `${name}: its own text`);
  }
  assert.match(shipped, /Copyright \(c\) 2009 Kazuhiko Arase/);
});
