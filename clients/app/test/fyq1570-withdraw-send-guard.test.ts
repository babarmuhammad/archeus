// fyq1570 (owner answer Q303, option A): the withdraw on leaving the pairing form stays, but a
// send() that throws synchronously (no session) must not throw out of the unmount cleanup;
// .catch() only sees a rejected promise. Source-shape probe, as fyq1509.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const pairStart = control.slice(control.indexOf('function PairStart()'), control.indexOf('// ── appearance'));

test('the withdraw call sits inside a try, so a throwing send() cannot escape the cleanup', () => {
  assert.match(pairStart, /const withdraw = \(shown: PairingCode\): Promise<boolean> => \{\s*try \{\s*return api\.pairWithdraw\(send\(\), \{ code: shown\.code \}\)\.then\(\(\) => true, \(\) => false\);\s*\} catch \{/);
});
