// fyq1506 (triage fyq1505 residual): the SPA pairing countdown must not follow the
// wall clock. It runs on performance.now() from the moment the code arrives and
// rounds the seconds left up, so a clock step does not move it and it shows 1 s
// until the code is gone. Source-shape probe: the Control surface has no DOM harness.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const pairStart = control.slice(control.indexOf('function PairStart()'), control.indexOf('// ── appearance'));

test('the pairing countdown does not read the wall clock', () => {
  assert.doesNotMatch(pairStart, /Date\.now\(\)/);
  assert.match(pairStart, /performance\.now\(\)/);
});

test('the seconds left round up, so the countdown reaches 1 s and not 0 s early', () => {
  assert.match(pairStart, /Math\.ceil\(/);
  assert.doesNotMatch(pairStart, /Math\.round\(/);
});
