// The cut entries are "+N" stubs only when they can be drawn: a parentless entry
// threw inside build() during render, a zero count drew "+0 more", and the status
// line summed entries the stub filter had dropped (a string count concatenated).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build, hiddenStubs, type GraphData } from '../src/graph/model.ts';

const P = { kind: 'workspace', id: 'w' };
const data = (hidden: unknown[]) => ({ nodes: [], edges: [], truncated: true, hidden }) as unknown as GraphData;
const stubs = (hidden: unknown[]) => build(data(hidden)).nodes.filter((n) => n.kind === 'more');

test('a hidden entry without a parent is skipped instead of throwing in build', () => {
  assert.deepEqual(stubs([{ kind: 'file', count: 3 }]), []);
  assert.deepEqual(stubs([{ parent: null, kind: 'file', count: 3 }]), []);
});

test('a hidden entry that counts nothing is not a "+0 more" node', () => {
  assert.deepEqual(stubs([{ parent: P, kind: 'file', count: 0 }]), []);
  assert.deepEqual(stubs([{ parent: P, kind: 'file', count: -3 }]), []);
});

test('the status count sums exactly the entries that become stubs', () => {
  const hidden = [
    { parent: P, kind: 'file', count: 2 },
    { parent: P, kind: 'session', count: '3' },
    { parent: P, kind: 'x', count: 1e400 },
    { parent: null, kind: 'y', count: 5 },
    { parent: P, kind: 'z', count: 5 },
  ];
  assert.equal(stubs(hidden).length, 2);
  assert.equal(hiddenStubs(data(hidden)).reduce((a, h) => a + h.count, 0), 7);
});
