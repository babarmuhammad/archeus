// The help page's key list (inventory row 55): one table of the app's keys,
// which the handlers themselves resolve through, so a key in the list works.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CONTROL_SECTIONS, DESTINATIONS } from '../src/nav/table.ts';
import { step, start } from '../src/graph/keys.ts';
import { reviewKey } from '../src/state/review.ts';
import { keyWidth } from '../src/state/inspector.ts';
import { moveActive } from '../src/state/palette.ts';

const SRC = fileURLToPath(new URL('../src', import.meta.url));
const walk = (dir: string): string[] =>
  readdirSync(dir).flatMap((f) => (statSync(join(dir, f)).isDirectory() ? walk(join(dir, f)) : /\.tsx?$/.test(f) ? [join(dir, f)] : []));
const sources = walk(SRC).map((p) => ({ name: relative(SRC, p).replaceAll('\\', '/'), text: readFileSync(p, 'utf8') }));
const table = () => import('../src/nav/keys.ts');

test('no handler names a key of its own: every key comes from the table', () => {
  const own = sources
    .filter((s) => s.name !== 'nav/keys.ts')
    .flatMap((s) =>
      s.text
        .split('\n')
        .filter((l) => /'(ArrowUp|ArrowDown|ArrowLeft|ArrowRight|Escape|Enter|Home|End|Tab)'|\b(Arrow(Up|Down|Left|Right)|Home|End):|\be\.key(\.toLowerCase\(\))? *[!=]==? *'/.test(l))
        .map((l) => `${s.name}: ${l.trim()}`),
    );
  assert.deepEqual(own, []);
});

test('every key in the table is one a handler takes', async () => {
  const { KEYS, pressed } = await table();
  const handlers: Record<string, string> = {
    app: 'App.tsx', palette: 'state/palette.ts', composer: 'surfaces/Now.tsx', folder: 'components/FolderField.tsx',
    tabs: 'components/ui.tsx', width: 'state/inspector.ts', rowMenu: 'surfaces/Work.tsx', review: 'state/review.ts',
    graph: 'graph/keys.ts', graphSearch: 'graph/GraphView.tsx',
  };
  assert.deepEqual(Object.keys(KEYS).sort(), Object.keys(handlers).sort());
  for (const [where, file] of Object.entries(handlers)) {
    const text = sources.filter((s) => s.name === file || (where === 'graph' && s.name === 'graph/GraphView.tsx') || (where === 'review' && s.name === 'surfaces/Review.tsx')).map((s) => s.text).join('\n');
    assert.match(text, new RegExp(`(pressed\\('${where}'|reviewKey)`), `${file} does not ask the table about ${where}`);
    for (const [name, b] of Object.entries(KEYS[where as keyof typeof KEYS]) as [string, { keys: readonly string[] }][]) {
      for (const k of b.keys) assert.equal(pressed(where as keyof typeof KEYS, k), name, `${where} ${k}`);
      if (where !== 'review') assert.ok(text.includes(`'${name}'`) || text.includes(`${name}:`), `${file} never acts on ${where}.${name}`);
    }
  }
});

test('the pure deciders act on exactly their keys', async () => {
  const { KEYS } = await table();
  const all = (w: keyof typeof KEYS) => Object.values(KEYS[w]).flatMap((b: { keys: readonly string[] }) => [...b.keys]);
  for (const k of all('palette')) assert.notEqual(moveActive(1, 3, k), null, k);
  for (const k of all('width')) assert.notEqual(keyWidth(420, k), null, k);
  for (const k of all('review')) assert.notEqual(reviewKey({ key: k, target: null }), null, k);
  // `f` is the view's own (open the node as the new focus), not the walk's
  const idle = { at: 'a', sel: 0, trail: ['b'] };
  const drawn = [{ id: 'e1', a: 'a', b: 'c', count: 1, edges: [], inactive: false, structural: false }];
  for (const k of all('graph').filter((k) => k !== 'f')) {
    const got = step(idle, k, drawn, 'r');
    assert.ok(got.command !== null || got.walk !== idle, k);
  }
  for (const k of ['q', 'z', '?', 'PageDown']) {
    assert.equal(moveActive(1, 3, k), null);
    assert.equal(keyWidth(420, k), null);
    assert.equal(reviewKey({ key: k, target: null }), null);
  }
  assert.equal(start('a').sel, 0);
});

test('the list shows every binding and every destination shortcut; Linux loses Alt+digit', async () => {
  const { KEYS, keyGroups } = await table();
  const shown = (linux: boolean) => keyGroups(linux).flatMap((g) => g.rows.map((r) => `${r.show} ${r.does}`));
  const rows = shown(false);
  for (const w of Object.values(KEYS)) for (const b of Object.values(w) as { show: string; does: string }[]) assert.ok(rows.includes(`${b.show} ${b.does}`), b.does);
  for (const d of DESTINATIONS) assert.ok(rows.some((r) => r.endsWith(`Go to ${d.label}`)), d.label);
  assert.ok(rows.includes('Alt 1 Go to Now'));
  assert.ok(!shown(true).some((r) => /^Alt \d/.test(r)));
  assert.ok(shown(true).includes('Alt J Go to Attention'));
});

test('every Control section, Help among them, has one line saying what it is for', () => {
  assert.ok(CONTROL_SECTIONS.some((s) => s.id === 'help'));
  for (const s of CONTROL_SECTIONS as readonly { id: string; blurb?: string }[]) assert.ok(s.blurb, s.id);
  assert.match(sources.find((s) => s.name === 'surfaces/Help.tsx')?.text ?? '', /CONTROL_SECTIONS\.map/);
});
