// T-9065 F1 (fyq335): a Core read that never answers must not stall the row
// pulses queued behind it. The read is raced against a timer, as chips.ts does.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Timeline } from '../src/state/timeline.ts';
import { RowPulses, type PulseFrame } from '../src/state/rowpulse.ts';

const frame = (id: number, ex: string): PulseFrame => ({
  id: String(id),
  event: 'execution.progress',
  data: { subject: { kind: 'execution', id: ex } },
});

test('a read that never answers does not stall the row pulses queued behind it', async () => {
  let now = 0;
  const p = new RowPulses(new Timeline(), {
    now: () => now,
    reduced: () => false,
    degraded: () => false,
    readMs: 50,
    read: async (id) => (id === 'ex_hung' ? new Promise<never>(() => {}) : { mission_id: 'mi_a', state: 'RUNNING' }),
  });
  p.show('mi_a');
  void p.frame(frame(1, 'ex_hung'));
  let timer: ReturnType<typeof setTimeout> | undefined;
  const stalled = new Promise<'stalled'>((r) => { timer = setTimeout(() => r('stalled'), 1000); });
  const outcome = await Promise.race([p.frame(frame(2, 'ex_a')).then(() => 'handled' as const), stalled]);
  clearTimeout(timer);
  now += 1;
  assert.equal(outcome, 'handled', 'the second frame waited behind a read that never answered');
  assert.equal(p.seq('mi_a'), 2, 'the pulse behind the hung read was not shown');
});
