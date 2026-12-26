// fyq847 triage of the Qwen pass-9 reviews (T-9328..T-9332): one red test per fix.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { AttentionItem } from '../src/api/generated.ts';
import { Timeline } from '../src/state/timeline.ts';
import { Toasts, type Ended } from '../src/state/toast.ts';
import { Chips, type ChipFrame, type Current } from '../src/state/chips.ts';
import { Arrival, needsYou } from '../src/state/arrival.ts';
import { Notifier, type Note } from '../src/state/notify.ts';
import { estopSaid, presenceLabel } from '../src/state/present.ts';
import { staticSig, type Scene } from '../src/graph/render.ts';

const later = <T>(v: T, ms = 5) => new Promise<T>((r) => setTimeout(() => r(v), ms));

const T0 = '2026-10-03T10:00:00.000Z';
const ended: Ended = { id: 'exe_1', mission_id: 'msn_1', attempt: 1, state: 'ENDED_OK', started_at: T0, ended_at: new Date(Date.parse(T0) + 12_000).toISOString() };
const toastFrame = (seq: number, id: string) => ({ id: String(seq), event: 'execution.ended', data: { subject: { kind: 'execution', id } } });

test('a readMs of 0 does not time out every toast read (toast.ts Toasts.timed)', async () => {
  const toasts = new Toasts(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    readMs: 0,
    read: (id) => later({ ...ended, id }),
    title: async () => 'Ship the chart',
    onScreen: () => false,
  });
  await toasts.frame(toastFrame(4, 'exe_1'));
  assert.equal(toasts.showing()?.seq, 4);
});

const chipFrame = (seq: number): ChipFrame => ({ id: String(seq), event: 'execution.hook', data: { subject: { kind: 'execution', id: 'ex_a' } } });
const act = (seq: number): Current => ({ action_class: 'read', label: 'src/a.py', decision: 'allow', seq });

test('a readMs of 0 does not drop every chip (chips.ts Chips.read)', async () => {
  const c = new Chips(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    readMs: 0,
    read: () => later({ mission_id: 'mi_a', state: 'RUNNING', current_action: act(1) }),
  });
  c.show('mi_a');
  await c.frame(chipFrame(10));
  assert.deepEqual(c.chips('mi_a').map((x) => x.seq), [10]);
});

test('a non-integer or unsafe seq does not poison the arrival watermark (arrival.ts)', () => {
  const said: string[] = [];
  const a = new Arrival(new Timeline(), { now: () => 0, reduced: () => false, announce: (t) => said.push(t) });
  a.read(1, 1);
  a.read(2, 1e21);
  assert.deepEqual(said, [], 'an unsafe seq was accepted as the watermark');
  a.read(3, 2);
  assert.deepEqual(said, [needsYou(3)]);
});

const item = (kind: AttentionItem['kind'], id: string): AttentionItem => ({
  kind, ref: { kind, id }, state: 'PENDING', reason_code: 'x', reason: null, mission_id: null, project_id: null, since: '2026-11-09T10:00:00Z',
});

test('a non-integer or unsafe seq does not poison the notification watermark (notify.ts)', () => {
  const shown: Note[] = [];
  const n = new Notifier({ enabled: () => true, hidden: () => true, show: (x) => shown.push(x) });
  n.read([], 1);
  n.read([item('approval', 'apr_1')], 1e21);
  assert.equal(shown.length, 0, 'an unsafe seq was accepted as the watermark');
  n.read([item('approval', 'apr_1')], 2);
  assert.equal(shown.length, 1);
});

test('an emergency stop whose answer omits what stopped says so, not "0 stopped" (present.ts estopSaid)', () => {
  const s = estopSaid('estop', { ok: true, out: { armed: false } });
  assert.equal(s.alert, true);
  assert.doesNotMatch(s.text, /0 execution\(s\) stopped/);
});

test('an unknown presence state is shown as unknown, not as nothing (present.ts presenceLabel)', () => {
  const label = presenceLabel({ state: 'dormant' as never, connections: 0 });
  assert.equal(typeof label, 'string');
  assert.notEqual(label.trim(), '');
});

const model = {}, keys: string[] = [], drawn: never[] = [], pos = new Map(), cam = { x: 0, y: 0, k: 1 };
const scene = (world: boolean) => ({ model, keys, drawn, pos, cam, world, colour: () => '#000' }) as unknown as Scene;

test('the static layer key changes when the cage/circle mode changes (render.ts staticSig)', () => {
  const flat = staticSig(scene(false));
  const world = staticSig(scene(true));
  assert.ok(world.some((x, i) => x !== flat[i]), 'world is not in the static layer key');
});
