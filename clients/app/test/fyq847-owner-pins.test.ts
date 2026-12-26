// fyq847: Qwen pass-9 findings whose fix contradicts a pinned owner ruling or a
// documented invariant. Each is a todo pin that states the reviewer's desired
// behaviour; it runs as todo and turns into a failure once the owner rules.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { AttentionItem } from '../src/api/generated.ts';
import { Notifier, type Note } from '../src/state/notify.ts';
import { href, parse } from '../src/nav/destinations.ts';

const item = (id: string): AttentionItem => ({
  kind: 'approval', ref: { kind: 'approval', id }, state: 'PENDING', reason_code: 'x', reason: null, mission_id: null, project_id: null, since: '2026-11-09T10:00:00Z',
});

test('OWNER: an approval that arrives while notifications are off is notified once they are on', { todo: 'OWNER: pinned by notify.test.ts:50 ("that item is not saved for later"); Qwen T-9329 F1' }, () => {
  const f = { enabled: false };
  const shown: Note[] = [];
  const n = new Notifier({ enabled: () => f.enabled, hidden: () => true, show: (x) => shown.push(x) });
  n.read([], 1);
  n.read([item('apr_1')], 2);
  f.enabled = true;
  n.read([item('apr_1')], 3);
  assert.equal(shown.length, 1);
});

test('OWNER: a project whose id is "graph" round-trips through href and parse', { todo: 'OWNER: destinations.ts:33 documents "no project id is graph"; Qwen T-9328 F1' }, () => {
  const r = { view: 'world', project: 'graph' } as const;
  assert.deepEqual(parse(href(r)), r);
});
