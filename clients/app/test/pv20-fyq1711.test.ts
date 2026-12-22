// fyq1711 (owner Q342 b): a code replaced by Start pairing is withdrawn, and a failed withdraw
// is said about the PREVIOUS code. Source-shape probe, as fyq1509.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const pairStart = control.slice(control.indexOf('function PairStart()'), control.indexOf('// ── appearance'));

test('the new code is shown first, then the old withdraw is awaited', () => {
  assert.match(pairStart, /setCode\(out as PairingCode\);\s*if \(!was\) return;\s*void withdraw\(was\)\.then\(\(ok\) => \{\s*if \(ok \|\| !mounted\.current\) return;\s*setOld\(\(n\) => n \+ 1\);/);
});

test('the warning names the previous code and ends when that code has expired', () => {
  assert.match(pairStart, /setTimeout\(\(\) => setOld\(\(n\) => n - 1\), was\.expires_in \* 1000\);/);
  assert.match(pairStart, /\{old \? \(\s*<p className="warn" role="alert">Could not withdraw the previous code; it stays valid until it expires\.<\/p>/);
});

test('the warning stays when the new code is hidden or expires', () => {
  assert.ok(pairStart.indexOf('{old ? (') > 0);
  assert.ok(pairStart.indexOf('{old ? (') < pairStart.indexOf('{code ? ('));
});
