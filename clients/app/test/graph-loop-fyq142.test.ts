// fyq142: the one animation loop (graph/loop.ts tick) when a draw asks for a frame.
// The frame is kept; the reported state must follow it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Loop, type LoopHost, type LoopState } from '../src/graph/loop.ts';

function fakeHost() {
  const st = { t: 0, frames: [] as { id: number; cb: (t: number) => void }[], seq: 0 };
  const host: LoopHost = {
    raf: (cb) => {
      const id = ++st.seq;
      st.frames.push({ id, cb });
      return id;
    },
    caf: (id) => {
      st.frames = st.frames.filter((f) => f.id !== id);
    },
    now: () => st.t,
    hidden: () => false,
    focused: () => true,
    reduced: () => false,
  };
  return { host, st };
}

test('a frame requested by a draw keeps the reported state running', { todo: 'loop.ts tick: the final else reports parked although the frame the draw requested is pending' }, () => {
  const { host, st } = fakeHost();
  const states: LoopState[] = [];
  let asked = false;
  const loop: Loop = new Loop(
    host,
    () => {
      if (!asked) {
        asked = true;
        loop.request();
      }
    },
    (s) => states.push(s),
  );
  loop.request();
  st.frames.shift()!.cb(0);
  assert.equal(st.frames.length, 1, 'the requested frame is pending');
  assert.equal(loop.state, 'running');
  assert.equal(states.at(-1), loop.state, 'the last reported state matches the loop state');
});
