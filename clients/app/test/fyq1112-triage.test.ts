// fyq1112 (T-2567 triage item 8b): an onDone that throws is caught and shown as the error row,
// so a throwing READ render does not break the thread.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const ui = readFileSync(new URL('../src/components/ui.tsx', import.meta.url), 'utf8');

test('an onDone that throws is caught and shown as the error row', () => {
  assert.match(ui, /try \{\s*onDone\?\.\(out\);\s*\} catch \(e\) \{[\s\S]*?setErr\(/);
  assert.match(ui, /report\?\.\(\{ ok: true, out \}\);/);
});
