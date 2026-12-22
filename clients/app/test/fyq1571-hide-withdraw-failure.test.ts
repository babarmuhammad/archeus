// fyq1571 (owner answer Q297, option b): Hide code waits for the withdraw. On success the
// code goes; on failure it stays shown with a note that it is still valid. Leaving the
// page (unmount) stays silent (Q303); replacing the code warns on failure (Q342, fyq1711). Source-shape probe, as fyq1509.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const pairStart = control.slice(control.indexOf('function PairStart()'), control.indexOf('// ── appearance'));

test('hide clears the code only when the withdraw succeeded', () => {
  assert.match(pairStart, /void withdraw\(was\)\.then\(\(ok\) => \{\s*if \(!mounted\.current\) return;\s*if \(ok\) setCode\(\(c\) => \(c === was \? null : c\)\);\s*else setStuck\(true\);/);
  assert.doesNotMatch(pairStart, /const hide = \(\) => \{\s*if \(code\) withdraw\(code\);\s*setCode\(null\);/);
});

test('a failed withdraw is said next to the code, with the seconds left', () => {
  assert.match(pairStart, /\{stuck \? \(\s*<p className="warn">Could not withdraw this code; it stays valid for \{left\} s\.<\/p>/);
});

test('a new or expired code clears the note', () => {
  assert.match(pairStart, /useEffect\(\(\) => \{\s*setStuck\(false\);\s*if \(!code\) return;/);
});
