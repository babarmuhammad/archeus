// fyq866: the static layer's signature covers every state colour paintStatic can read,
// so a theme change that only moves a state token redraws the layer.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { staticSig } from '../src/graph/render.ts';

const scene = (colours: Record<string, string>) => ({
  model: null, keys: null, drawn: null, pos: null, cam: { x: 0, y: 0, k: 1 }, focus: null,
  world: null, context: null, live: null, liveStatic: null, halo: null, opaque: false,
  width: 1, height: 1, dpr: 1, colour: (v: string) => colours[v] ?? '#000',
}) as never;

const STATE_TOKENS = ['--state-attention', '--state-blocked', '--state-paused', '--state-thinking', '--state-done'];

for (const token of STATE_TOKENS) {
  test(`a change of ${token} moves the static signature`, () => {
    const before = staticSig(scene({ [token]: '#111111' }));
    const after = staticSig(scene({ [token]: '#222222' }));
    assert.notDeepEqual(before, after);
  });
}
