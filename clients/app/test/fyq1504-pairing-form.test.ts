// fyq1504 (Qwen T-2734 #1): the SPA pairing form must not offer or send the admin
// scope; pair/start refuses it with 400. Source-shape probe: the Control surface
// has no DOM harness in clients/app.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const pairStart = control.slice(control.indexOf('function PairStart()'), control.indexOf('// ── appearance'));

test('the pairing form offers no admin grant checkbox', () => {
  assert.doesNotMatch(pairStart, /type="checkbox"/);
  assert.doesNotMatch(pairStart, /Also grant admin/);
});

test('the pairing request always carries observe, control and approve, never admin', () => {
  assert.match(pairStart, /scopes: \['observe', 'control', 'approve'\]/);
  assert.doesNotMatch(pairStart, /'admin'\]/);
});
