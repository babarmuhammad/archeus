// T-1571: the keyboard walk over a node's drawn edges in graph/keys.ts (18-82):
// the wrap at both ends, the trail arithmetic, Home, the command table, the
// double-tap window and Escape. Pure: Drawn edges are built inline.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DOUBLE_TAP_MS, MAX_TRAIL, cross, doubleTap, selected, start, step } from '../src/graph/keys.ts';
import type { Drawn } from '../src/graph/model.ts';

const dr = (id: string, a: string, b: string): Drawn => ({ id, a, b, count: 1, edges: [], inactive: false, structural: false });

// around('root') in this order: e1 -> a, e2 -> b, e3 -> c
const D: Drawn[] = [dr('e1', 'root', 'a'), dr('e2', 'b', 'root'), dr('e3', 'root', 'c')];

test('test_start_shape', () => {
  assert.deepEqual(start('root'), { at: 'root', sel: 0, trail: [] });
});

test('test_arrow_down_wraps', () => {
  let w = start('root');
  const seen: number[] = [];
  for (let i = 0; i < 3; i++) {
    w = step(w, 'ArrowDown', D, 'root').walk;
    seen.push(w.sel);
  }
  assert.deepEqual(seen, [1, 2, 0]);
  const none = step(start('root'), 'ArrowDown', [], 'root');
  assert.equal(none.walk.sel, 0);
  assert.equal(none.command, null);
});

test('test_arrow_up_wraps_and_from_minus_one', () => {
  assert.equal(step(start('root'), 'ArrowUp', D, 'root').walk.sel, 2, 'from 0 wraps to n-1');
  assert.equal(step({ ...start('root'), sel: -1 }, 'ArrowUp', D, 'root').walk.sel, 2, 'from -1 goes to n-1');
  assert.equal(step({ ...start('root'), sel: 2 }, 'ArrowUp', D, 'root').walk.sel, 1);
});

test('test_arrow_right_crosses_selected_edge', () => {
  const w0 = start('root');
  const none = { ...w0, sel: -1 };
  const r0 = step(none, 'ArrowRight', D, 'root');
  assert.equal(r0.walk, none, 'nothing selected: the same walk');
  assert.equal(r0.command, null);
  assert.equal(selected(none, D), null);

  assert.deepEqual(selected(w0, D), { edge: D[0], other: 'a' });
  const crossed = step(w0, 'ArrowRight', D, 'root').walk;
  assert.deepEqual(crossed, { at: 'a', sel: 0, trail: ['root'] });
});

test('test_arrow_left_steps_back', () => {
  const w0 = start('root');
  assert.equal(step(w0, 'ArrowLeft', D, 'root').walk, w0, 'empty trail: the same walk');
  const atB = step(step(w0, 'ArrowDown', D, 'root').walk, 'ArrowRight', D, 'root').walk;
  assert.deepEqual(atB, { at: 'b', sel: 0, trail: ['root'] });
  const back = step(atB, 'ArrowLeft', D, 'root').walk;
  assert.deepEqual(back, { at: 'root', sel: 1, trail: [] }, 'sel is the index of the edge back to root');
});

test('test_home_returns_to_root', () => {
  const far = { at: 'b', sel: 2, trail: ['root', 'x'] };
  const r = step(far, 'Home', D, 'root');
  assert.deepEqual(r.walk, start('root'));
  assert.equal(r.command, null);
});

test('test_command_keys', () => {
  const w0 = start('root');
  const table: [string, string][] = [
    ['Enter', 'open'],
    [' ', 'toggle'],
    ['e', 'expand-all'],
    ['c', 'collapse-all'],
    ['+', 'zoom-in'],
    ['=', 'zoom-in'],
    ['-', 'zoom-out'],
    ['0', 'fit'],
    ['/', 'search'],
    ['p', 'path-mark'],
    ['.', 'pin'],
  ];
  for (const [key, cmd] of table) {
    const r = step(w0, key, D, 'root');
    assert.equal(r.walk, w0, key);
    assert.equal(r.command, cmd, key);
  }
});

test('test_unknown_key_is_null', () => {
  const w0 = start('root');
  const r = step(w0, 'x', D, 'root');
  assert.equal(r.walk, w0);
  assert.equal(r.command, null);
});

test('test_double_tap_window', () => {
  assert.equal(doubleTap(null, 'a', 0), false);
  assert.equal(doubleTap({ k: 'a', t: 0 }, 'a', DOUBLE_TAP_MS), true);
  assert.equal(doubleTap({ k: 'a', t: 0 }, 'a', DOUBLE_TAP_MS + 1), false);
  assert.equal(doubleTap({ k: 'a', t: 0 }, 'b', 0), false);
});

test('test_escape_clears_selection_then_down', () => {
  const w1 = step(start('root'), 'ArrowDown', D, 'root').walk;
  const esc = step(w1, 'Escape', D, 'root');
  assert.deepEqual(esc.walk, { ...w1, sel: -1 });
  assert.equal(esc.walk.at, w1.at);
  assert.deepEqual(esc.walk.trail, w1.trail);
  assert.equal(esc.command, 'clear');
  assert.equal(step(esc.walk, 'ArrowDown', D, 'root').walk.sel, 0);
});

test('test_a_jump_keeps_the_trail_bounded', () => {
  const full = { at: 'x', sel: 3, trail: Array.from({ length: MAX_TRAIL }, (_, i) => `n${i}`) };
  const w = cross(full, 'y');
  assert.equal(w.trail.length, MAX_TRAIL);
  assert.equal(w.trail.at(-1), 'x');
  assert.deepEqual([w.at, w.sel], ['y', 0]);
});

test('test_the_graph_never_builds_a_trail_by_hand', () => {
  const src = readFileSync(new URL('../src/graph/GraphView.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(src, /\.\.\.walk\.trail/);
});
