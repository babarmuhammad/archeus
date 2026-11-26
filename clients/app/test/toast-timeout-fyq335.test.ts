// T-9066 #2 (fyq335): one hung Core read must not wedge the completion toast
// queue for the session. Both the attempt read and the mission title read are
// raced against a timer; a title that never answers shows the toast untitled.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Timeline } from '../src/state/timeline.ts';
import { Toasts, type Ended } from '../src/state/toast.ts';

const T0 = '2026-10-03T10:00:00.000Z';
const ended: Ended = { id: 'exe_1', mission_id: 'msn_1', attempt: 1, state: 'ENDED_OK', started_at: T0, ended_at: new Date(Date.parse(T0) + 12_000).toISOString() };
const frame = (seq: number, id: string) => ({ id: String(seq), event: 'execution.ended', data: { subject: { kind: 'execution', id } } });
const hung = <T>() => new Promise<T>(() => {});
/** 'settled' when p settles within a second, 'stalled' when it does not (so a red run fails, not hangs). */
const settles = (p: Promise<unknown>) => Promise.race([
  p.then(() => 'settled'),
  new Promise<string>((r) => { setTimeout(() => r('stalled'), 1000).unref(); }),
]);

test('a read that never answers does not wedge the toast queue behind it', async () => {
  const toasts = new Toasts(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    readMs: 50,
    read: async (id) => (id === 'exe_hung' ? hung<Ended>() : { ...ended, id }),
    title: async () => 'Ship the chart',
    onScreen: () => false,
  });
  void toasts.frame(frame(1, 'exe_hung'));
  assert.equal(await settles(toasts.frame(frame(2, 'exe_1'))), 'settled', 'the second completion waited behind a read that never answered');
  assert.equal(toasts.showing()?.seq, 2);
});

test('a title that never answers still shows the toast, untitled', async () => {
  const toasts = new Toasts(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    readMs: 50,
    read: async () => ended,
    title: () => hung<string | null>(),
    onScreen: () => false,
  });
  assert.equal(await settles(toasts.frame(frame(3, 'exe_1'))), 'settled', 'the toast waited on a title that never came');
  assert.equal(toasts.showing()?.title, null, 'the toast waited on a title that never came');
  assert.equal(toasts.showing()?.seq, 3);
});
