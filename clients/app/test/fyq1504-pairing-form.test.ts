// fyq1815 (owner Q505, replacing fyq1504's rule): the pairing form offers admin as a box that
// starts unticked, warns before the code is made, and asks for it by name only when ticked.
// Source-shape probe: the Control surface has no DOM harness in clients/app.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const pairStart = control.slice(control.indexOf('function PairStart()'), control.indexOf('// ── appearance'));

test('the admin box starts unticked and is a real checkbox with a label', () => {
  assert.match(pairStart, /const \[admin, setAdmin\] = useState\(false\)/);
  assert.match(pairStart, /<input type="checkbox" checked=\{admin\}[\s\S]*?\/> Give this device admin rights/);
});

test('the warning is shown when ticked, before the code exists', () => {
  assert.match(pairStart, /admin \? <p className="warn"[^>]*>\{ADMIN_WARNING\}<\/p>/);
  assert.ok(pairStart.indexOf('{ADMIN_WARNING}') < pairStart.indexOf('label="Start pairing"'));
});

// fyq1557: unticked, Core grants its default scopes (auth.PAIR_SCOPES); the form does not restate them
test('admin is asked for by name only when ticked, and the box is cleared after', () => {
  assert.match(pairStart, /scopes: admin \? WITH_ADMIN : null/);
  assert.match(pairStart, /setAdmin\(false\)/);
});

test('the code and the device list say admin rights', () => {
  assert.match(pairStart, /code\.scopes\.includes\('admin'\)/);
  assert.match(control, /x\.origin === 'paired' && x\.scopes\.includes\('admin'\)/);
});
