// T-9786 #1: a falsy subject id (0, false) made the stale predicate match every read under
// the object's path, because `subject.id || ''` turned it into the empty pattern. T-9786 #2: READ
// depth was counted for objects only, so nested lists recursed without end.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { staleBy } from '../src/data/invalidation.ts';
import { readRows } from '../src/data/slash.ts';

test('a falsy subject id stales nothing, while a real id still stales its own reads', () => {
  const frame = (id: unknown) => ({ event: 'x', data: { subject: { kind: 'execution', id } } });
  assert.equal(staleBy(frame('exe_9'))('/v1/executions/exe_9/log'), true, 'control: the rule matches a real id');
  for (const id of [0, false]) {
    assert.equal(staleBy(frame(id))('/v1/executions/exe_9/log'), false, `falsy id ${String(id)} must not match`);
  }
});

const deep = (n: number): unknown => (n === 0 ? { x: 1 } : [deep(n - 1)]);

test('READ depth limits nested lists as well as nested objects', () => {
  const rows = readRows({ a: deep(10) });
  assert.ok(rows.some(([, v]) => v === 'nested deeper than shown'), 'the list nesting is cut at the depth limit');
  assert.equal(rows.some(([, v]) => v === '1'), false, 'nothing below the limit is shown');
});
