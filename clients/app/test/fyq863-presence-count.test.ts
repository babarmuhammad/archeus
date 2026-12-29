import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('the presence class reads the same sanitised count as the badge and the title', () => {
  const src = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(src, /presence\(canCommand\(conn\.conn\), countOf\(att\.data\?\.count\)/);
});
