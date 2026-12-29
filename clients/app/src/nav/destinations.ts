// THE navigation table (p16-design-gate §4.2): one flat declaration; the
// sidebar, the rail, the phone tab bar, the shortcuts, the command bar, the
// TUI and the tests all read it. Its rows are clients/app/tokens/navigation.json,
// generated into ./table.ts (p17-design-gate A1); this file adds the routes. Pure.
import { CONTROL_SECTIONS, DESTINATIONS, type Destination } from './table.ts';

export { CONTROL_SECTIONS, DESTINATIONS, INSPECTOR_TABS, TAB_LABEL, type Destination } from './table.ts';

/** What a phone shows in its tab bar: never without Attention (§16). */
export const phoneTabs = () => DESTINATIONS.filter((d) => d.phone === 'tab');

// ── routes (hash-based, D7) ──

export type Route =
  | { view: Destination['id']; section?: string; query?: string; project?: string; graph?: 'world' | { kind: string; id: string }; modules?: string; review?: boolean; knowledge?: boolean }
  | { view: 'object'; kind: string; id: string; tab?: string; under: Destination['id'] };

/** The route a hash names; the two bootstrap fragments (`launch=`, `pair=`)
 * and anything unknown are Now. */
export function parse(hash: string, under: Destination['id'] = 'now'): Route {
  const h = hash.replace(/^#/, '');
  if (!h.startsWith('/')) return { view: 'now' };
  // a list's filters ride after `?`, cut off before the path is split and decoded
  const at = h.startsWith('/control/') || h.startsWith('/world/knowledge') ? h.indexOf('?') : -1;
  const query = at < 0 ? '' : h.slice(at + 1);
  let parts: string[];
  try {
    parts = h.slice(1, at < 0 ? undefined : at).split('/').map(decodeURIComponent);
  } catch {
    return { view: 'now' }; // a lone % is not a route; the render must not throw on it
  }
  const [a, b, c, d, e, f] = parts;
  // a dot-only id names no object (fetch would resolve it away): it is Now
  const dot = (s?: string) => !!s && /^\.+$/.test(s);
  if (a === 'o' && b && c) return dot(c) ? { view: 'now' } : { view: 'object', kind: b, id: c, tab: d || undefined, under };
  // the spatial view, a mode of World (p18-design-gate A4); no project id is `graph`
  if (a === 'world' && b === 'graph') {
    if (!c || !d || dot(c) || dot(d)) return { view: 'world', graph: 'world' };
    return e === 'modules' ? { view: 'world', graph: { kind: c, id: d }, modules: f ?? '' } : { view: 'world', graph: { kind: c, id: d } };
  }
  if (a === 'world' && b === 'knowledge') return { view: 'world', knowledge: true, ...(query ? { query } : {}) };
  if (a === 'world' && b === 'review') return c && !dot(c) ? { view: 'world', review: true, project: c } : { view: 'world', review: true };
  if ((a === 'world' || a === 'work') && b && !dot(b)) return { view: a, project: b };
  if (a === 'control') return { view: 'control', section: CONTROL_SECTIONS.some((s) => s.id === b) ? b : 'autonomy', ...(query ? { query } : {}) };
  const known = DESTINATIONS.find((x) => x.id === a);
  return known ? { view: known.id } : { view: 'now' };
}

export function href(r: Route): string {
  if (r.view === 'object') return `#/o/${encodeURIComponent(r.kind)}/${encodeURIComponent(r.id)}${r.tab ? '/' + encodeURIComponent(r.tab) : ''}`;
  if (r.view === 'world' && r.graph) {
    if (r.graph === 'world') return '#/world/graph';
    const base = `#/world/graph/${encodeURIComponent(r.graph.kind)}/${encodeURIComponent(r.graph.id)}`;
    return r.modules === undefined ? base : `${base}/modules${r.modules ? '/' + encodeURIComponent(r.modules) : ''}`;
  }
  if (r.view === 'world' && r.knowledge) return `#/world/knowledge${r.query ? '?' + r.query : ''}`;
  if (r.view === 'world' && r.review) return r.project ? `#/world/review/${encodeURIComponent(r.project)}` : '#/world/review';
  if ((r.view === 'world' || r.view === 'work') && r.project) return `#/${r.view}/${encodeURIComponent(r.project)}`;
  if (r.view === 'control') return `#/control/${encodeURIComponent(r.section ?? 'autonomy')}${r.query ? '?' + r.query : ''}`;
  return `#/${r.view}`;
}

export const objectHref = (kind: string, id: string, tab?: string) =>
  href({ view: 'object', kind, id, tab, under: 'now' });
