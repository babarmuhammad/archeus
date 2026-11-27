// Audit rows T-2296-F1, T-2296-F12, T-2299-11, T-2300-7 (triage r55): one red test each.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { usageText } from '../src/state/present.ts';
import { runningUnits } from '../src/state/orbit.ts';
import { Timeline } from '../src/state/timeline.ts';
import { RowPulses, type PulseFrame } from '../src/state/rowpulse.ts';
import { Chips, type ChipFrame, type Current } from '../src/state/chips.ts';

test('usageText: a finite observed_at too large for a Date is left out, not thrown on', () => {
  assert.doesNotThrow(() => usageText({ windows: { five_hour: 42 }, observed_at: 1e15 }));
});

const pulse = (id: string, ex = 'ex_a'): PulseFrame => ({
  id,
  event: 'execution.progress',
  data: { subject: { kind: 'execution', id: ex } },
});

test('rowpulse: a zero read budget still lets a pulse read Core', async () => {
  let now = 0;
  const p = new RowPulses(new Timeline(), {
    now: () => now,
    reduced: () => false,
    degraded: () => false,
    readMs: 0,
    read: () => new Promise((r) => setTimeout(() => r({ mission_id: 'mi_a', state: 'RUNNING' }), 5)),
  });
  p.show('mi_a');
  await p.frame(pulse('1'));
  now += 1;
  assert.equal(p.seq('mi_a'), 1, 'a readMs of 0 timed out every read and disabled pulses');
});

test('rowpulse: a non-numeric frame id is ignored, not read and not recorded as heard', async () => {
  let reads = 0;
  const p = new RowPulses(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    degraded: () => false,
    read: async () => {
      reads += 1;
      return { mission_id: 'mi_a', state: 'RUNNING' };
    },
  });
  p.show('mi_a');
  await p.frame(pulse('x'));
  assert.equal(reads, 0, 'a frame with no numeric seq was read');
  await p.frame(pulse('2'));
  assert.equal(p.seq('mi_a'), 2, 'a bad id poisoned the heard seq and blocked the next pulse');
});

test('rowpulse: a read that timed out does not mark its frame as heard', async () => {
  let calls = 0;
  const p = new RowPulses(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    degraded: () => false,
    readMs: 5,
    read: () => {
      calls += 1;
      if (calls === 1) return new Promise(() => {});
      return Promise.resolve({ mission_id: 'mi_a', state: 'RUNNING' });
    },
  });
  p.show('mi_a');
  await p.frame(pulse('1'));
  await p.frame(pulse('1'));
  assert.equal(p.seq('mi_a'), 1, 'a timed-out pulse was lost for good: its repeat was never read');
});

test('runningUnits: a running attempt with no mission still counts on the strip', () => {
  assert.equal(runningUnits([{ kind: 'execution', state: 'RUNNING', mission_id: null }]), 1);
  assert.equal(runningUnits([{ kind: 'execution', state: 'RUNNING', mission_id: 'mi_a' }]), 1);
});

test('chips: a current action whose seq is null does not chip', async () => {
  const current: Record<string, Current | null> = {
    ex_a: { action_class: 'read', label: 'src/a.py', decision: 'allow', seq: null as unknown as number },
  };
  const c = new Chips(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    read: async (id) => ({ mission_id: 'mi_a', state: 'RUNNING', current_action: current[id] }),
  });
  c.show('mi_a');
  const f: ChipFrame = { id: '10', event: 'execution.hook', data: { subject: { kind: 'execution', id: 'ex_a' } } };
  await c.frame(f);
  assert.deepEqual(c.chips('mi_a'), [], 'a null seq chipped the action');
});
