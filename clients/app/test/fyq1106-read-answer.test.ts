// T-2567 triage (fyq1106): a READ answer whose result is null or a scalar renders, not throws;
// `.read-answer dd` keeps the line breaks of a multi-line value.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { readRows } from '../src/data/slash.ts';

test('a READ answer with a null result renders as none', () => {
  assert.deepEqual(readRows(null as unknown as object), [['result', 'none']]);
});

test('a READ answer with a scalar result renders as one row, not digit-labelled rows', () => {
  assert.deepEqual(readRows('3 missions' as unknown as object), [['result', '3 missions']]);
});

test('a READ answer with an object result keeps its keys as labels', () => {
  assert.deepEqual(readRows({ state: 'ok' }), [['state', 'ok']]);
});

test('the read answer value keeps its line breaks', () => {
  const css = readFileSync(new URL('../src/styles/app.css', import.meta.url), 'utf8');
  const dd = /\.read-answer dd \{([^}]*)\}/.exec(css);
  assert.ok(dd, 'a .read-answer dd rule exists');
  assert.match(dd[1], /white-space:\s*pre-wrap/);
});
