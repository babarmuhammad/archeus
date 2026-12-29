// fyq855: a throwing draw must not strand a running animation. The error still surfaces.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Loop, type LoopHost } from '../src/graph/loop.ts';

function fakeHost() {
  const frames: ((t: number) => void)[] = [];
  const host: LoopHost = {
    raf: (cb) => {
      frames.push(cb);
      return frames.length;
    },
    caf: () => {},
    now: () => 0,
    hidden: () => false,
    focused: () => true,
    reduced: () => false,
  };
  return { host, frames };
}

test('a throwing frame keeps the animation scheduled and rethrows the error', () => {
  const { host, frames } = fakeHost();
  let draws = 0;
  const loop = new Loop(host, () => {
    if (++draws === 1) throw new Error('boom');
  });
  assert.equal(loop.animate('execution-pulse'), true);
  assert.throws(() => frames.shift()?.(0), /boom/);
  assert.equal(frames.length, 1);
  assert.equal(loop.state, 'running');
  frames.shift()?.(16);
  assert.equal(draws, 2);
});
