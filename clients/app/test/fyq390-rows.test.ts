// Audit rows F3 (triage r55 T-2319, fyq390): one red test per path that read a frame id as Number().
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Timeline } from '../src/state/timeline.ts';
import { RowPulses } from '../src/state/rowpulse.ts';
import { Chips, type ChipFrame, type Current } from '../src/state/chips.ts';
import { seqOf } from '../src/api/stream.ts';

test('seqOf: only a canonical decimal safe integer is a seq', () => {
  for (const id of ['', ' 12 ', '0x10', '1e5', '007', '-1', '1.5']) {
    assert.equal(seqOf(id), null, `seqOf(${JSON.stringify(id)}) must refuse it`);
  }
  assert.equal(seqOf('0'), 0);
  assert.equal(seqOf('12'), 12);
  assert.equal(seqOf(undefined), null);
});

test('seqOf: two 17-digit ids above 2^53 are both refused, not rounded onto one seq', () => {
  assert.equal(seqOf('9007199254740993'), null);
  assert.equal(seqOf('9007199254740995'), null);
});

// above 2^53 - 1: Number() rounds it onto ...992, so it must not be heard as a real seq
const UNSAFE = '9007199254740993';

test('rowpulse: a frame id above 2^53 is not read, its rounded seq is never stored', async () => {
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
  await p.frame({ id: UNSAFE, event: 'execution.progress', data: { subject: { kind: 'execution', id: 'ex_a' } } });
  assert.equal(reads, 0, 'the rounded id was read and heard as a real seq');
});

test('chips: a hook id above 2^53 is not read, its rounded seq is never stored', async () => {
  let reads = 0;
  const act: Current = { action_class: 'read', label: 'src/a.py', decision: 'allow', seq: 1 };
  const c = new Chips(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    read: async () => {
      reads += 1;
      return { mission_id: 'mi_a', state: 'RUNNING', current_action: act };
    },
  });
  c.show('mi_a');
  const frame: ChipFrame = { id: UNSAFE, event: 'execution.hook', data: { subject: { kind: 'execution', id: 'ex_a' } } };
  await c.frame(frame);
  assert.equal(reads, 0, 'the rounded id was read and heard as a real seq');
});
