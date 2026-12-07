// triage fyq1068 F7 (card fyq1073): a READ typed in the command bar keeps its answer on screen,
// not only a notice to resend it from Now. Source-shape pin: clients/app has no DOM harness.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const bar = readFileSync(new URL('../src/surfaces/CommandBar.tsx', import.meta.url), 'utf8');
const tell = bar.slice(bar.indexOf('async function tell()'), bar.indexOf('return (', bar.indexOf('async function tell()')));

test('the command bar sets the read answer rows from a READ send', () => {
  assert.match(tell, /setAnswer\(read \? \{ command: read\.command, rows: readRows\(read\.result\) \} : null\);/);
});

test('the command bar draws the answer rows and clears them when the text changes', () => {
  assert.match(bar, /answer \? \(\s*<dl className="read-answer">/);
  assert.match(bar, /onChange=\{\(e\) => \{\s*setQ\(e\.target\.value\);\s*setActive\(0\);\s*setMsg\(null\);\s*setAnswer\(null\);/);
});
