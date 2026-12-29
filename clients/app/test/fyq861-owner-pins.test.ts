// pv20-fyq861 OWNER pins: each todo states the behaviour a review asks for. The current
// code is pinned by the tests named in each reason, so these stay todo until the owner rules.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const src = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8');

test('the graph status line also says when a read is truncated with no node count (OWNER: r52-t2238 finding 10 pins the hiddenCount gate)', { todo: 'OWNER: Core cuts edges past EDGE_MAX without a hidden entry; decide whether the notice shows on truncated alone' }, () => {
  assert.match(src('../src/graph/GraphView.tsx'), /\{data\.truncated \? </);
});

test('SSE blocks with CRLF line endings are normalised before framing (OWNER: stream-parse-gaps.test.ts:119 pins the documented limit)', { todo: 'OWNER: Core writes LF only; decide whether the client accepts CRLF from intermediaries' }, () => {
  assert.match(src('../src/api/stream.ts'), /\\r\\n/);
});
