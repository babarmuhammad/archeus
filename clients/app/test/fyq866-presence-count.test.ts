// fyq866: the presence call reads the sanitised count, the same one the tab title reads.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');

test('presence is fed countOf(...) of the attention count, not the raw body value', () => {
  assert.doesNotMatch(app, /presence\(canCommand\(conn\.conn\), att\.data\?\.count/);
  assert.match(app, /presence\(canCommand\(conn\.conn\), countOf\(att\.data\?\.count\)/);
});
