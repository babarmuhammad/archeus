// fyq722 (T-9404 F3): the static layer is reused while its cache key is unchanged,
// so every ink paintStatic strokes or fills must be in that key. The hard-contrast
// theme changes --line, --line-strong and --text-3 and nothing else; without them
// in the key, switching contrast leaves the old inks on the graph until a pan or hover.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { staticSig, type Scene } from '../src/graph/render.ts';

const INKS = ['--line', '--line-strong', '--text-2', '--text-3', '--focus', '--state-active', '--thread'];

const model = {}, keys: string[] = [], drawn: never[] = [], pos = new Map(), cam = { x: 0, y: 0, k: 1 };
const scene = (ink: Record<string, string>) =>
  ({ model, keys, drawn, pos, cam, colour: (v: string) => ink[v] ?? '#000' }) as unknown as Scene;

test('a change to any ink paintStatic reads changes the static layer key', () => {
  const base = staticSig(scene({}));
  for (const v of INKS) {
    const sig = staticSig(scene({ [v]: '#fff' }));
    assert.ok(sig.some((x, i) => x !== base[i]), `${v} is not in the static layer key`);
  }
});
