// T-9064 F2, T-9066 #9, T-9065 F2, T-9066 #5, T-9065 F10 (fyq335): a non-numeric
// or non-finite value must not poison a seq guard, a date formatter, a replay
// pace or a count. Mission.tsx is a JSX surface, so its guard is pinned by source.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Timeline } from '../src/state/timeline.ts';
import { Chips, type ChipFrame, type Current } from '../src/state/chips.ts';
import { Toasts, type Ended } from '../src/state/toast.ts';
import { usageText } from '../src/state/present.ts';
import { runningMissions } from '../src/state/orbit.ts';

const T0 = '2026-10-03T10:00:00.000Z';
const hook = (id: string): ChipFrame => ({ id, event: 'execution.hook', data: { subject: { kind: 'execution', id: 'ex_a' } } });
const act: Current = { action_class: 'read', label: 'src/a.py', decision: 'allow', seq: 1 };

test('chips: a frame with a non-numeric id is not heard, so it cannot let a replay through', async () => {
  const reads: string[] = [];
  const c = new Chips(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    read: async (id) => {
      reads.push(id);
      return { mission_id: 'mi_a', state: 'RUNNING', current_action: act };
    },
  });
  c.show('mi_a');
  await c.frame(hook('5'));
  const before = reads.length;
  await c.frame(hook('a-12'));
  await c.frame(hook('5'));
  assert.equal(reads.length, before, 'a replayed frame was read again after a non-numeric id');
});

test('toast: a frame with a non-numeric id is not heard, so it cannot let a replay through', async () => {
  const reads: string[] = [];
  const toast = (id: string) => ({ id, event: 'execution.ended', data: { subject: { kind: 'execution', id: 'exe_1' } } });
  const ended: Ended = { id: 'exe_1', mission_id: 'msn_1', attempt: 1, state: 'ENDED_OK', started_at: T0, ended_at: new Date(Date.parse(T0) + 12_000).toISOString() };
  const t = new Toasts(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    read: async (id) => {
      reads.push(id);
      return ended;
    },
    title: async () => 'Ship',
    onScreen: () => false,
  });
  await t.frame(toast('5'));
  const before = reads.length;
  await t.frame(toast('a-1'));
  await t.frame(toast('5'));
  assert.equal(reads.length, before, 'a replayed end was read again after a non-numeric id');
});

test('usageText: a non-finite observed_at is left out, not thrown on in render', () => {
  assert.doesNotThrow(() => usageText({ windows: { five_hour: 42 }, observed_at: Infinity }));
  assert.doesNotThrow(() => usageText({ windows: { five_hour: 42 }, observed_at: NaN }));
  assert.equal(usageText({ windows: { five_hour: 42 }, observed_at: NaN }).includes('observed'), false);
});

test('runningMissions: a live attempt with no mission is not counted as a mission', () => {
  assert.equal(runningMissions([{ kind: 'execution', state: 'RUNNING', mission_id: null }]), 0);
  assert.equal(runningMissions([{ kind: 'execution', state: 'RUNNING', mission_id: 'mi_a' }]), 1);
});

test('Mission replay: a gap that is not a finite number is paced at the 1500 ms cap', () => {
  const mission = readFileSync(new URL('../src/surfaces/Mission.tsx', import.meta.url), 'utf8');
  assert.match(mission, /Number\.isFinite\(raw\) \? Math\.min\(1500, Math\.max\(50, raw\)\) : 1500/, 'a NaN gap would fire the next event at once');
});
