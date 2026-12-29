// fyq1623 (Qwen rows T-9500, 9501, 9502, 9540): behavioural red/green for the plain bugs.
// The policy and approval rows that need an owner answer are pinned here, not changed.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { subscribe, type Frame } from '../src/api/stream.ts';
import { paths, type Mission } from '../src/api/generated.ts';
import { keptData } from '../src/data/snapshot.ts';
import { Chips, type ChipFrame, type Current } from '../src/state/chips.ts';
import { Timeline } from '../src/state/timeline.ts';

const g = globalThis as Record<string, unknown>;

test('an SSE block whose data spans two lines is one JSON value, not a dropped frame (T-9500 F1)', async () => {
  const savedNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  const savedChannel = g.BroadcastChannel;
  const savedFetch = g.fetch;
  Object.defineProperty(globalThis, 'navigator', {
    value: { locks: { request: (_n: string, _o: unknown, cb: () => unknown) => Promise.resolve(cb()) } },
    configurable: true,
    writable: true,
  });
  g.BroadcastChannel = class {
    onmessage: unknown = null;
    postMessage() {}
    close() {}
  };
  let streams = 0;
  const block = 'id: 7\nevent: execution.progress\ndata: {"a":\ndata: 1}\n\n';
  g.fetch = (_u: string, init: { headers: Record<string, string> }) => {
    if (init.headers['Last-Event-ID'] === undefined) return Promise.resolve(new Response('{"head_seq":0}', { status: 200 }));
    streams++;
    if (streams > 1) return Promise.resolve(new Response(null, { status: 401 }));
    return Promise.resolve(new Response(block, { status: 200 }));
  };
  const got: Frame[] = [];
  try {
    const stop = subscribe('tok', (f) => got.push(f));
    for (let i = 0; i < 400 && !got.some((f) => f.event === 'unauthenticated'); i++) {
      await new Promise((r) => setTimeout(r, 10));
    }
    stop();
  } finally {
    if (savedNavigator) Object.defineProperty(globalThis, 'navigator', savedNavigator);
    else delete g.navigator;
    g.BroadcastChannel = savedChannel;
    g.fetch = savedFetch;
  }
  const progress = got.filter((f) => f.event === 'execution.progress');
  assert.equal(progress.length, 1, 'the frame is delivered');
  assert.deepEqual(progress[0].data, { a: 1 });
  assert.equal(progress[0].id, '7');
});

test('a Now snapshot keeps FAILED missions: they can be replanned or cancelled (T-9540 F2)', () => {
  const m = (id: string, state: string) => ({ id, state, title: id }) as unknown as Mission;
  const kept = keptData(paths.listMissions(), { missions: [m('f', 'FAILED'), m('b', 'COMPLETED')] }) as { missions: Mission[] };
  assert.deepEqual(kept.missions.map((x) => x.id), ['f']);
});

test('a malformed missions payload is not kept as an empty list that would overwrite the last good one (T-9501 F6)', () => {
  assert.equal(keptData(paths.listMissions(), { missions: 'oops' }), undefined);
  assert.equal(keptData(paths.listMissions(), null), undefined);
});

test('a chip whose read Core did not answer is not marked heard: the same frame chips when it is sent again (T-9502 F1)', async () => {
  const act: Current = { action_class: 'read', label: 'src/a.py', decision: 'allow', seq: 1 };
  let n = 0;
  const c = new Chips(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    read: async () => (n++ === 0 ? null : { mission_id: 'mi_a', state: 'RUNNING', current_action: act }),
  });
  const f: ChipFrame = { id: '5', event: 'execution.hook', data: { subject: { kind: 'execution', id: 'ex_a' } } };
  c.show('mi_a');
  await c.frame(f);
  assert.equal(c.chips('mi_a').length, 0, 'Core silent, no chip');
  await c.frame(f);
  assert.equal(c.chips('mi_a').length, 1, 'the re-sent frame chips');
});

test('Mark failed is held and confirmed as Mark passed is (Q344)', () => {
  const src = readFileSync(new URL('../src/surfaces/Attention.tsx', import.meta.url), 'utf8');
  for (const [label, word] of [['Mark passed', 'accept'], ['Mark failed', 'reject']]) {
    const button = src.slice(src.indexOf(`label="${label}"`)).split('/>')[0]!;
    assert.match(button, /disabled=\{undecidable\}/, label);
    assert.match(button, /confirm="Mark this verification /, label);
    assert.match(button, new RegExp(`decision: '${word}'`), label);
  }
  assert.match(src, /const undecidable = fresh\.data\?\.state === 'AWAITING_HUMAN' \? null : /);
});
