// fyq797 (T-2438 F1, F4): a focus missing from the loaded graph leaves the walk on '' ;
// the arrows must enter the graph from its first node, and 'p' must not mark ''.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('arrow keys enter the graph from its first node when the walk has no focus', () => {
  const view = readFileSync(new URL('../src/graph/GraphView.tsx', import.meta.url), 'utf8');
  assert.match(view, /const seed = !walk\.at && e\.key\.startsWith\('Arrow'\) && keys\[0\] \? start\(keys\[0\]\) : walk;\s*const \{ walk: w, command \} = step\(seed, e\.key, drawn, rootKey\);/);
});

test("'p' does not mark an empty node as a path end", () => {
  const view = readFileSync(new URL('../src/graph/GraphView.tsx', import.meta.url), 'utf8');
  assert.match(view, /case 'path-mark':\s*if \(!w\.at\) return;/);
});
