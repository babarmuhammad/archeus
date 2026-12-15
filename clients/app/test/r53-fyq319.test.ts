// r53 fyq319: the low-severity client guards from the Qwen review triage
// (T-9025 to T-9029). One block per item. Pure modules are loaded directly;
// the read cache imports react, so it loads behind the same stub cache-gaps uses.
// TSX components are not loadable under strip-types: those items use a source probe.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { register } from 'node:module';
import { paths } from '../src/api/generated.ts';
import { staleBy } from '../src/data/invalidation.ts';
import { keptData } from '../src/data/snapshot.ts';
import { newKey } from '../src/data/commands.ts';
import { step, start } from '../src/graph/keys.ts';
import { build, pulseFor } from '../src/graph/model.ts';
import { href, parse } from '../src/nav/destinations.ts';
import { Chips } from '../src/state/chips.ts';
import { Notifier } from '../src/state/notify.ts';
import { explainState, statusLine } from '../src/state/present.ts';
import { Timeline } from '../src/state/timeline.ts';

const here = new URL('.', import.meta.url);
const src = (rel: string) => readFileSync(new URL('../src/' + rel, here), 'utf8');

const REACT_STUB = [
  'export const useCallback = (f) => f;',
  'export const useEffect = () => {};',
  'export const useRef = (v) => ({ current: v });',
  'export const useSyncExternalStore = () => undefined;',
].join('\n');

register(
  'data:text/javascript,' +
    encodeURIComponent(`
export async function resolve(specifier, context, next) {
  try {
    return await next(specifier, context);
  } catch (e) {
    if (specifier !== 'react') throw e;
    return { url: 'data:text/javascript,' + encodeURIComponent(${JSON.stringify(REACT_STUB)}), shortCircuit: true, format: 'module' };
  }
}`),
);

// ── T-9025 F1: a `*` in an id is literal; a non-string id names nothing ──
test('a stale check matches a ** id literally instead of throwing', () => {
  const stale = staleBy({ event: 'plan.changed', data: { subject: { kind: 'plan', id: 'a**' } } });
  assert.equal(stale('/v1/plans/a**'), true);
});

test('a stale check with a non-string subject id names no read path', () => {
  const stale = staleBy({ event: 'plan.changed', data: { subject: { kind: 'plan', id: 5 } } });
  assert.equal(stale('/v1/plans/5'), false);
});

// ── T-9025 F2: a 200 body without missions must not throw in the effect ──
test('keptData keeps nothing for a missions body without the list, so the last good snapshot stays (T-9501 F6)', () => {
  assert.equal(keptData(paths.listMissions(), {}), undefined);
});

test('keptData keeps the missions that have not ended', () => {
  const kept = keptData(paths.listMissions(), { missions: [{ id: 'a', state: 'RUNNING' }, { id: 'b', state: 'COMPLETED' }] });
  assert.deepEqual(kept, { missions: [{ id: 'a', state: 'RUNNING' }] });
});

// ── T-9025 F4: without randomUUID the key still comes from a CSPRNG ──
test('newKey falls back to getRandomValues when randomUUID is missing', () => {
  const saved = Object.getOwnPropertyDescriptor(globalThis, 'crypto');
  Object.defineProperty(globalThis, 'crypto', {
    configurable: true,
    value: { getRandomValues: (a: Uint8Array) => (a.fill(0xab), a) },
  });
  try {
    assert.equal(newKey(), 'ab'.repeat(16));
  } finally {
    if (saved) Object.defineProperty(globalThis, 'crypto', saved);
    else delete (globalThis as { crypto?: unknown }).crypto;
  }
});

// ── T-9025 F8: a search path's seq goes with its entry ──
test('the read cache forgets a search path seq when its entry is dropped', async () => {
  const cacheUrl = '../src/data/cache.ts?r53=1';
  const { store } = (await import(cacheUrl)) as typeof import('../src/data/cache.ts');
  const path = paths.searchTitles() + '?q=x';
  const off = store.subscribe(path, () => undefined);
  store.seqs.set(path, 4);
  off();
  assert.equal(store.seqs.has(path), false);
});

// ── T-9025 F7: the graph hash encodes the kind as it encodes the id ──
test('graphHref encodes the focus kind', () => {
  assert.match(src('graph/GraphView.tsx'), /#\/world\/graph\/\$\{encodeURIComponent\(focus\.kind\)\}\//);
});

// ── T-9025 F9: the keyboard trail is capped ──
test('the keyboard trail stops growing on a long one-way walk', () => {
  const drawn = [{ id: 'e1', a: 'A', b: 'B' }] as never;
  let w = start('A');
  for (let i = 0; i < 1000; i++) w = step(w, 'ArrowRight', drawn, 'A').walk;
  assert.ok(w.trail.length <= 200, `trail has ${w.trail.length} entries`);
});

// ── T-9026 F1: an unknown control section falls back; the route round-trips encoded ──
test('a control section outside the table falls back to autonomy', () => {
  assert.deepEqual(parse('#/control/%2F..%2Fx'), { view: 'control', section: 'autonomy' });
  assert.equal(href({ view: 'control', section: 'devices' }), '#/control/devices');
});

// ── pv20-fyq470 (T-9289 F1): a dot-only project or graph id names nothing ──
test('a dot-only project or graph id in a world or work route is no id', () => {
  assert.deepEqual(parse('#/work/..'), { view: 'work' });
  assert.deepEqual(parse('#/world/..'), { view: 'world' });
  assert.deepEqual(parse('#/world/graph/../x'), { view: 'world', graph: 'world' });
  assert.deepEqual(parse('#/world/graph/x/..'), { view: 'world', graph: 'world' });
});

// ── T-9026 F2: a non-string subject id gives no pulse ──
test('pulseFor ignores a frame whose subject id is not a string', () => {
  const drawn = [{ id: 'e1', a: 'M', b: 'X', edges: [{ field: 'executions.task_id', from: { kind: 'execution', id: 5 } }] }] as never;
  const f = { event: 'execution.started', data: { subject: { kind: 'execution', id: 5 } } };
  assert.equal(pulseFor(f, drawn, new Set(['e1']), new Map(), 0, false), null);
});

// ── T-9026 F3: a malformed marker target is skipped, not thrown (travelOf keeps its
// pinned throw; the caller in render.ts is the guard) ──
test('drawMarkers skips a marker target that travelOf cannot read', () => {
  const body = src('graph/render.ts');
  assert.match(body, /try \{\s*t = travelOf\(target\);\s*\} catch \{\s*continue;/);
});

// ── T-9026 F7: a hidden entry with a bad kind is dropped, the graph still builds ──
test('build drops a hidden entry whose kind is not a string', () => {
  const data = { nodes: [], edges: [], hidden: [{ parent: { kind: 'project', id: 'p' }, kind: null, count: 3 }] } as never;
  assert.doesNotThrow(() => build(data));
  assert.equal(build(data).nodes.length, 0);
});

// ── T-9027 F2: a decision named like an Object member is not a refusal ──
test('a chip whose decision is an inherited name is not announced', async () => {
  const said: string[] = [];
  const host = {
    now: () => 0,
    reduced: () => false,
    read: async () => ({ mission_id: 'm1', state: 'RUNNING', current_action: { action_class: 'read', label: 'x', decision: 'constructor', seq: 1 } }),
    announce: (t: string) => said.push(t),
  };
  const chips = new Chips(new Timeline(), host);
  chips.show('m1');
  await chips.frame({ id: '1', event: 'execution.hook', data: { subject: { kind: 'execution', id: 'x' } } });
  assert.deepEqual(said, []);
  assert.equal(chips.chips('m1')[0]?.announce, false);
});

// ── T-9027 F3(a): an attention item without a ref does not stop the notices ──
test('Notifier notes an item with no ref and still notes the others', () => {
  const shown: string[] = [];
  const n = new Notifier({ enabled: () => true, hidden: () => true, show: (x) => shown.push(x.key) });
  n.read([] as never, 1);
  n.read(
    [
      { kind: 'approval', state: 'PENDING', reason_code: 'needed', reason: 'a', mission_id: null, project_id: null, since: '' },
      { kind: 'approval', ref: { kind: 'approval', id: 'a2' }, state: 'PENDING', reason_code: 'needed', reason: 'b', mission_id: null, project_id: null, since: '' },
    ] as never,
    2,
  );
  assert.deepEqual(shown, ['approval:', 'approval:a2']);
});

// ── T-9028 F5: a channel frame whose id is not a seq never reaches the listeners ──
test('subscribe drops a channel frame whose id is not Core seq digits', async () => {
  const g = globalThis as Record<string, unknown>;
  const savedNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  const savedChannel = g.BroadcastChannel;
  let chan: { onmessage?: (m: { data: unknown }) => void } | undefined;
  Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { locks: { request: () => Promise.resolve() } } });
  g.BroadcastChannel = class {
    onmessage?: (m: { data: unknown }) => void;
    constructor() {
      chan = this;
    }
    postMessage() {}
    close() {}
  };
  try {
    const { subscribe } = await import('../src/api/stream.ts');
    const heard: (string | undefined)[] = [];
    const off = subscribe('token', (f) => heard.push(f.id));
    chan!.onmessage!({ data: { id: 'NaN', event: 'execution.ended' } });
    chan!.onmessage!({ data: { id: '7', event: 'execution.ended' } });
    off();
    assert.deepEqual(heard, ['7']);
  } finally {
    if (savedNavigator) Object.defineProperty(globalThis, 'navigator', savedNavigator);
    else delete (globalThis as { navigator?: unknown }).navigator;
    g.BroadcastChannel = savedChannel;
  }
});

test('the timeline refuses a seq that is not a safe integer and keeps its mark', () => {
  const t = new Timeline();
  assert.equal(t.start('toast', 'shell', NaN, 0, false), false);
  assert.equal(t.start('toast', 'shell', 3, 0, false), true);
  assert.equal(t.start('toast', 'shell', 3, 0, false), false);
});

test('row pulses read an execution once per frame seq', async () => {
  const { RowPulses } = await import('../src/state/rowpulse.ts');
  let reads = 0;
  const host = {
    now: () => 0,
    reduced: () => false,
    degraded: () => false,
    read: async () => {
      reads += 1;
      return { mission_id: 'm1', state: 'RUNNING' };
    },
  };
  const pulses = new RowPulses(new Timeline(), host);
  pulses.show('m1');
  const f = { id: '5', event: 'execution.started', data: { subject: { kind: 'execution', id: 'x' } } };
  await pulses.frame(f);
  await pulses.frame(f);
  assert.equal(reads, 1);
});

// ── T-9028 F9: a planning question that is not text is not a question ──
test('explainState does not throw when planning questions are a string', () => {
  const why = explainState({ mission: { state: 'PLANNING', planning_blocked: { kind: 'x', questions: 'abc' } } });
  assert.equal(why.length, 1);
});

test('statusLine does not throw when tasks is not a list', () => {
  assert.equal(statusLine({ state: 'EXECUTING', tasks: 'abc' } as never), '');
});

// ── T-9028 F10: the row inspector reads its kind tables as own entries only ──
test('RowInspector looks its kind up in the tables with own()', () => {
  const inspector = src('surfaces/Inspector.tsx');
  assert.match(inspector, /own\(DETAIL, kind\)/);
  assert.match(inspector, /own\(TITLE, kind\)/);
  assert.doesNotMatch(inspector, /DETAIL\[kind\]/);
});

// ── T-9029 F9: Approve in the chat waits for an unread step-up capability ──
test('the chat approval blocks the press while the step-up capability is unknown', () => {
  assert.match(src('surfaces/Now.tsx'), /stepUpBlocked\(capability, ''\)/);
});

// ── T-9029 F4: row and message selectors take ids as values, not as code ──
test('Now builds its CSS selectors from escaped ids', () => {
  const now = src('surfaces/Now.tsx');
  assert.match(now, /data-message="\$\{CSS\.escape\(from\)\}"/);
  assert.match(now, /data-mission="\$\{CSS\.escape\(r\.id\)\}"/);
  assert.doesNotMatch(now, /data-message="\$\{from\}"/);
});
