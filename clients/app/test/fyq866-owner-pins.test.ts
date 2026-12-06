// fyq866 OWNER pin: an oversized committed event is salvaged, not replayed forever.
// Todo until the owner picks the policy (drop the block and RESYNC, or raise the cap).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const stream = readFileSync(new URL('../src/api/stream.ts', import.meta.url), 'utf8');

test('OWNER: an oversized event block is salvaged, not replayed on every reconnect', {
  todo: 'OWNER: MAX_BUF in api/stream.ts rewinds to the same Last-Event-ID on every attempt. Recommendation: salvage the id, RESYNC, drop only that block.',
}, () => {
  assert.match(stream, /RESYNC/);
});
