// fyq363: a seq is marked seen only once its end was read (a read that fails
// leaves the end unheard, so Core's replay of it still toasts), and a seq
// above 2^53 is refused rather than rounded to a neighbour's number.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Timeline } from '../src/state/timeline.ts';
import { Toasts, type Ended } from '../src/state/toast.ts';

const T0 = '2026-10-03T10:00:00.000Z';
const ended: Ended = { id: 'exe_1', mission_id: 'msn_1', attempt: 1, state: 'ENDED_OK', started_at: T0, ended_at: new Date(Date.parse(T0) + 12_000).toISOString() };
const frame = (id: string) => ({ id, event: 'execution.ended', data: { subject: { kind: 'execution', id: 'exe_1' } } });

const host = (read: () => Promise<Ended>) => ({
  now: () => 0,
  reduced: () => false,
  readMs: 1000,
  read,
  title: async () => 'Ship the chart',
  onScreen: () => false,
});

test('an end whose read failed is toasted when Core replays it', async () => {
  let calls = 0;
  const toasts = new Toasts(new Timeline(), host(async () => {
    calls += 1;
    if (calls === 1) throw new Error('core busy');
    return ended;
  }));
  await toasts.frame(frame('5'));
  assert.equal(toasts.showing(), null, 'the failed read showed a toast');
  await toasts.frame(frame('5'));
  assert.equal(toasts.showing()?.seq, 5, 'the replay of the unheard end was refused as already seen');
});

test('a seq above 2^53 is not rounded into a neighbour and toasted', async () => {
  const toasts = new Toasts(new Timeline(), host(async () => ended));
  await toasts.frame(frame('9007199254740993'));
  assert.equal(toasts.showing(), null, 'an inexact seq was toasted with its rounded value');
});
