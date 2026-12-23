// Keyboard traversal (p18-design-gate A11; p16 §20.11): keyboard equals
// pointer. ↑/↓ select the previous/next edge of the focused node in the drawn
// order, → crosses the selected edge, ← steps back along the way it came,
// Home returns to the query's focus, Esc clears the selected relationship
// (sel -1) and the view also clears the search and the path marks (A11).
// Enter, Space, e, c, +/-, 0, /, p and . are commands
// the view carries out. Pure: the view keeps the state, this decides the next.
import { around, type Drawn } from './model.ts';

/** The crossings kept for ← : a one-way cycle walked for long must not grow the state. */
export const MAX_TRAIL = 200;

export interface Walk {
  at: string; // the focused node
  sel: number; // index into around(at); -1 when nothing is selected
  trail: string[]; // the nodes crossed from, most recent last
}

export type Command = 'open' | 'toggle' | 'expand-all' | 'collapse-all' | 'zoom-in' | 'zoom-out' | 'fit' | 'search' | 'clear' | 'path-mark' | 'pin' | null;

export function start(root: string): Walk {
  return { at: root, sel: 0, trail: [] };
}

/** The walk moved to *at*, remembering where it came from. */
export function cross(w: Walk, at: string): Walk {
  // a search can land where the walk already is: no step to go back over
  return { at, sel: 0, trail: at === w.at ? w.trail : [...w.trail, w.at].slice(-MAX_TRAIL) };
}

export function step(w: Walk, key: string, drawn: readonly Drawn[], root: string): { walk: Walk; command: Command } {
  const edges = around(drawn, w.at);
  const n = edges.length;
  switch (key) {
    case 'ArrowDown':
      return { walk: { ...w, sel: n ? (w.sel + 1) % n : 0 }, command: null };
    case 'ArrowUp':
      return { walk: { ...w, sel: n ? (w.sel < 0 ? n - 1 : (w.sel - 1 + n) % n) : 0 }, command: null };
    case 'ArrowRight': {
      const e = edges[w.sel];
      if (!e) return { walk: w, command: null };
      return { walk: cross(w, e.other), command: null };
    }
    case 'ArrowLeft': {
      if (!w.trail.length) return { walk: w, command: null };
      const back = w.trail[w.trail.length - 1];
      const i = around(drawn, back).findIndex((x) => x.other === w.at);
      return { walk: { at: back, sel: i, trail: w.trail.slice(0, -1) }, command: null };
    }
    case 'Home':
      return { walk: start(root), command: null };
    case 'Enter':
      return { walk: w, command: 'open' };
    case ' ':
      return { walk: w, command: 'toggle' };
    case 'e':
      return { walk: w, command: 'expand-all' };
    case 'c':
      return { walk: w, command: 'collapse-all' };
    case '+':
    case '=':
      return { walk: w, command: 'zoom-in' };
    case '-':
      return { walk: w, command: 'zoom-out' };
    case '0':
      return { walk: w, command: 'fit' };
    case '/':
      return { walk: w, command: 'search' };
    case 'Escape':
      return { walk: { ...w, sel: -1 }, command: 'clear' };
    case 'p':
      return { walk: w, command: 'path-mark' };
    case '.':
      return { walk: w, command: 'pin' };
    default:
      return { walk: w, command: null };
  }
}

export const DOUBLE_TAP_MS = 350;

/** A touch tap on *k* at time *t* opens the node when it follows a tap on the
 * same node within DOUBLE_TAP_MS (A12: tap selects, double-tap opens). */
export function doubleTap(prev: { k: string; t: number } | null, k: string, t: number): boolean {
  return !!prev && prev.k === k && t - prev.t <= DOUBLE_TAP_MS;
}

/** The selected edge of the walk, if any. */
export function selected(w: Walk, drawn: readonly Drawn[]): { edge: Drawn; other: string } | null {
  return around(drawn, w.at)[w.sel] ?? null;
}
