// pv20-fyq316 (round 53, independent Codex review): a second "Tell Archeus"
// press while the first send is in flight must not send again under a new
// idempotency key. The gate is a ref-backed flag set before the first await.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { once } from '../src/data/commands.ts';

const bar = readFileSync(new URL('../src/surfaces/CommandBar.tsx', import.meta.url), 'utf8');

test('a second send while one is in flight is ignored', async () => {
  const busy = { current: false };
  let calls = 0;
  let release!: () => void;
  const first = once(busy, () => {
    calls += 1;
    return new Promise<void>((resolve) => (release = resolve));
  });
  await once(busy, async () => {
    calls += 1;
  });
  assert.equal(calls, 1, 'the second call does not run while the first is pending');
  release();
  await first;
  await once(busy, async () => {
    calls += 1;
  });
  assert.equal(calls, 2, 'the gate opens again once the first send settles');
});

test('the gate reopens even when the send throws', async () => {
  const busy = { current: false };
  await assert.rejects(
    once(busy, async () => {
      throw new Error('network');
    }),
    /network/,
  );
  assert.equal(busy.current, false);
});

test('the Tell button routes through the in-flight gate', () => {
  assert.match(bar, /const tellBusy = useRef\(false\);/);
  assert.match(bar, /onClick=\{\(\) => void once\(tellBusy, tell\)\}/);
});
