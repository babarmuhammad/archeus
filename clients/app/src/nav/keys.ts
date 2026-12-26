// THE table of the app's keys (inventory row 55): every handler asks `pressed`
// which action a key is, and Control > Help lists the same rows, so a key in the
// list is a key that works. What the browser does by itself is not here. Pure.
import { DESTINATIONS, type Destination } from './table.ts';

interface Binding {
  /** KeyboardEvent.key values */
  keys: readonly string[];
  show: string;
  does: string;
}

const b = (keys: string | string[], show: string, does: string): Binding => ({ keys: ([] as string[]).concat(keys), show, does });

export const KEYS = {
  app: {
    command: b('k', 'Ctrl K', 'Open the command bar (⌘ K on a Mac)'),
    help: b('?', '?', 'Open Help, outside a text field'),
    close: b('Escape', 'Esc', 'Close the inspector'),
  },
  palette: {
    next: b('ArrowDown', '↓', 'Next result'),
    previous: b('ArrowUp', '↑', 'Previous result'),
  },
  composer: {
    next: b('ArrowDown', '↓', 'Next command'),
    previous: b('ArrowUp', '↑', 'Previous command'),
    pick: b('Enter', 'Enter', 'Take the chosen command'),
    dismiss: b('Escape', 'Esc', 'Close the list'),
  },
  folder: {
    next: b('ArrowDown', '↓', 'Next folder'),
    previous: b('ArrowUp', '↑', 'Previous folder'),
    take: b('Enter', 'Enter', 'Take the chosen folder'),
    complete: b('Tab', 'Tab', 'Complete with the chosen folder'),
    dismiss: b('Escape', 'Esc', 'Close the list'),
  },
  tabs: {
    previous: b('ArrowLeft', '←', 'Previous tab'),
    next: b('ArrowRight', '→', 'Next tab'),
    first: b('Home', 'Home', 'First tab'),
    last: b('End', 'End', 'Last tab'),
  },
  width: {
    wider: b('ArrowLeft', '←', 'Wider inspector'),
    narrower: b('ArrowRight', '→', 'Narrower inspector'),
    min: b('Home', 'Home', 'Narrowest'),
    max: b('End', 'End', 'Widest'),
  },
  rowMenu: {
    close: b('Escape', 'Esc', 'Close the menu'),
  },
  review: {
    confirm: b('c', 'C', 'Confirm the item'),
    reject: b('r', 'R', 'Reject it'),
    skip: b('s', 'S', 'Skip it for now'),
  },
  graph: {
    next: b('ArrowDown', '↓', 'Select the next connection'),
    previous: b('ArrowUp', '↑', 'Select the previous connection'),
    cross: b('ArrowRight', '→', 'Follow the selected connection'),
    back: b('ArrowLeft', '←', 'Go back the way you came'),
    home: b('Home', 'Home', 'Return to the start'),
    open: b('Enter', 'Enter', 'Open the focused item'),
    drill: b('f', 'F', 'Draw the graph around it'),
    toggle: b(' ', 'Space', 'Expand or collapse it'),
    'expand-all': b('e', 'E', 'Expand all'),
    'collapse-all': b('c', 'C', 'Collapse all'),
    'zoom-in': b(['+', '='], '+', 'Zoom in'),
    'zoom-out': b('-', '−', 'Zoom out'),
    fit: b('0', '0', 'Fit everything'),
    search: b('/', '/', 'Find in this view'),
    clear: b('Escape', 'Esc', 'Clear the selection, search and path'),
    'path-mark': b('p', 'P', 'Mark one end of a path'),
    pin: b('.', '.', 'Pin it in place'),
  },
  graphSearch: {
    leave: b('Escape', 'Esc', 'Back to the graph'),
  },
};

export type Where = keyof typeof KEYS;
type Action<W extends Where> = keyof (typeof KEYS)[W] & string;

const WHERE: Record<Where, string> = {
  app: 'Anywhere',
  palette: 'Command bar',
  composer: 'Command list on Now',
  folder: 'Folder field',
  tabs: 'Tab rows',
  width: 'Inspector edge',
  rowMenu: 'Row menu on Work',
  review: 'To review, in World',
  graph: 'Graph, in World',
  graphSearch: 'Graph search box',
};

export function pressed<W extends Where>(where: W, key: string): Action<W> | undefined {
  return (Object.entries(KEYS[where]) as [Action<W>, Binding][]).find(([, x]) => x.keys.includes(key))?.[0];
}

/** Firefox's tabs own Alt+digit there (Q-A5). */
export const LINUX = typeof navigator !== 'undefined' && /linux/i.test(navigator.platform);

/** A destination's shortcut as it is written, or null where this platform has none. */
export function destinationKey(d: Destination, linux: boolean): string | null {
  if (d.mod === 'ctrl') return `Ctrl ${d.key}`;
  return linux && /\d/.test(d.key) ? null : `Alt ${d.key.toUpperCase()}`;
}

export function keyGroups(linux: boolean): { where: string; rows: { show: string; does: string }[] }[] {
  return (Object.keys(KEYS) as Where[]).map((w) => {
    const rows = Object.values(KEYS[w] as Record<string, Binding>).map(({ show, does }) => ({ show, does }));
    if (w === 'app')
      for (const d of DESTINATIONS) {
        const show = destinationKey(d, linux);
        if (show) rows.push({ show, does: `Go to ${d.label}` });
      }
    return { where: WHERE[w], rows };
  });
}
