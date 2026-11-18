// pv20-fyq71: staleBy() looks the frame's subject kind up in RULES with a plain
// index, so a kind that names an Object.prototype member (constructor, toString)
// resolves to a function, not a list, and the frame handler throws. Core's kinds
// are a closed set, so this is a guard, not a live path.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { staleBy } from '../src/data/invalidation.ts';

test('a frame whose subject kind names an Object prototype member makes nothing stale', { todo: 'invalidation.ts reads RULES[kind] with no own-key check; an inherited member is not a list and .map throws' }, () => {
  for (const kind of ['constructor', 'toString']) {
    const stale = staleBy({ event: 'x', data: { subject: { kind, id: '1' } } });
    assert.equal(stale('/v1/missions'), false);
  }
});
