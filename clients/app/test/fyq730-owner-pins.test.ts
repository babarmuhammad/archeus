// T-9403 #1, T-9403 #2, T-9404 F1, T-9404 F5: the desired behaviour, pinned as
// todo. Each one conflicts with an existing pinned test (named in the todo
// reason), so the fix needs an owner ruling first. Strict: a todo that starts
// passing shows up in the run, and the owner then drops the todo.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DASH, dashOf } from '../src/graph/encoding.ts';
import { travelOf } from '../src/graph/model.ts';
import { chipText, type Current } from '../src/state/chips.ts';
import { Notifier, type Note } from '../src/state/notify.ts';
import type { AttentionItem } from '../src/api/generated.ts';

test('an unknown edge tier is not drawn as the recorded solid line', { todo: 'OWNER: graph-inherited-names-fyq125.test.ts:17 pins an unknown tier name as solid' }, () => {
  assert.notDeepEqual(dashOf('SOMETHING_ELSE'), DASH.solid);
});

test('travelOf refuses a target that is not JSON', { todo: 'OWNER: model-travel-gaps17.test.ts:125 pins a SyntaxError' }, () => {
  assert.equal(travelOf('not json'), null);
});

test('chipText names an unknown action class in words, not as the raw value', { todo: 'OWNER: chips.test.ts:56 pins "mission.start x"' }, () => {
  const c = { action_class: 'mission.start', label: 'x', decision: 'allow', seq: 1 } as unknown as Current;
  assert.notEqual(chipText(c), 'mission.start x');
});

test('an approval that arrives while the setting is off is notified once it is on', { todo: 'OWNER: notify.test.ts:51-60 pins that it is not saved for later' }, () => {
  const f = { enabled: false, hidden: true };
  const shown: Note[] = [];
  const n = new Notifier({ enabled: () => f.enabled, hidden: () => f.hidden, show: (x) => shown.push(x) });
  const item = (id: string) => ({ kind: 'approval', ref: { kind: 'approval', id }, reason: null }) as unknown as AttentionItem;
  n.read([], 1);
  n.read([item('apr_1')], 2);
  f.enabled = true;
  n.read([item('apr_1')], 3);
  assert.deepEqual(shown.map((x) => x.key), ['approval:apr_1']);
});
