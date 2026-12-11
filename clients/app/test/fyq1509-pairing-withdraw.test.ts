// fyq1509 (owner answer Q168, option B): PairStart withdraws the shown code on the server
// when the user hides it and when a new code replaces it. Source-shape probe: the Control
// surface has no DOM harness.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const pairStart = control.slice(control.indexOf('function PairStart()'), control.indexOf('// ── appearance'));
const generated = readFileSync(new URL('../src/api/generated.ts', import.meta.url), 'utf8');

test('the generated client has the withdraw call for the route', () => {
  assert.match(generated, /pairWithdraw: \(send: Send, body: PairWithdrawRequest\) =>/);
  assert.match(generated, /'\/v1\/devices\/pair\/withdraw'/);
});

test('the shown code is withdrawn when hidden and when a new one replaces it', () => {
  const sites = pairStart.match(/if \(code\) withdraw\(code\);/g) ?? [];
  assert.ok(sites.length >= 2, `expected the hide and the replace path, found ${sites.length}`);
});

test('the withdraw sends the code shown, not the form values', () => {
  assert.match(pairStart, /api\.pairWithdraw\(send\(\), \{ code: shown\.code \}\)/);
});

test('a code still shown is withdrawn when the form unmounts (Codex delta47 #1)', () => {
  assert.match(pairStart, /useEffect\(\(\) => \(\) => \{\s*if \(shown\.current\) withdraw\(shown\.current\);\s*\}, \[\]\)/);
  assert.match(pairStart, /shown\.current = code;/);
});
