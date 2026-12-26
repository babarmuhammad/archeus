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
  // replace path; the hide path withdraws `was` and waits for the answer (fyq1571, Q297)
  assert.match(pairStart, /const was = code;\s*setCode\(out as PairingCode\);\s*if \(!was\) return;\s*void withdraw\(was\)/);
  assert.match(pairStart, /const hide = \(\) => \{[\s\S]*?withdraw\(was\)/);
});

test('the withdraw sends the code shown, not the form values', () => {
  assert.match(pairStart, /api\.pairWithdraw\(send\(\), \{ code: shown\.code \}\)/);
});

test('a code still shown is withdrawn when the form unmounts (Codex delta47 #1)', () => {
  assert.match(pairStart, /return \(\) => \{\s*mounted\.current = false;\s*if \(shown\.current\) withdraw\(shown\.current\);\s*\};\s*\}, \[\]\);/);
  assert.match(pairStart, /shown\.current = code;/);
});

// fyq1525 (Codex delta48b #2): the request can resolve after the form unmounted. The code it
// returns is then never shown, so it must be withdrawn at once, not left redeemable.
test('a code that arrives after unmount is withdrawn, not shown (Codex delta48b #2)', () => {
  assert.match(pairStart, /const mounted = useRef\(false\);/);
  assert.match(pairStart, /useEffect\(\(\) => \{\s*mounted\.current = true;\s*return \(\) => \{\s*mounted\.current = false;/);
  assert.match(pairStart, /onDone=\{\(out\) => \{\s*(?:\/\/[^\r\n]*\s*)?if \(!mounted\.current\) \{\s*withdraw\(out as PairingCode\);\s*return;\s*\}/);
});
