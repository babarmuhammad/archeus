// fyq874: the mirror says "live now" only on an edge the canvas draws as live. An
// execution whose task edge is not drawn (its task is folded away) is still active
// in the halo, but the canvas pulses nothing, so the mirror must not say live now.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mirrorRows } from '../src/graph/mirror.ts';
import { allExpanded, build, haloed, keyOf, lifted, liveExecutions, pulseEdge, visible, type GraphData } from '../src/graph/model.ts';
import { present } from '../src/state/present.ts';

const isActive = (m: string, s: string) => present(m, s).cls === 'active';
const X1 = { kind: 'execution', id: 'exe_1' };
const T1 = { kind: 'task', id: 'tsk_1' };

const DATA: GraphData = {
  nodes: [
    { ...X1, label: 'first', machine: 'execution', state: 'RUNNING' },
    { ...T1, label: 'task one', machine: 'task', state: 'RUNNING' },
  ],
  edges: [{ id: 'a', field: 'executions.task_id', from: X1, to: T1 }],
};

test('the mirror says live now only on the edge the canvas draws as live', { todo: 'OWNER: mirrorRows takes the halo, not the drawn edges. Fix: 5th param drawnLive, GraphView passes its live set; blocked by graph.test.ts:636, which pins the exact Mirror useMemo line. Recommend: owner allows that line to change' }, () => {
  const model = build(DATA);
  const drawn = lifted(model, visible(model, allExpanded(model)));
  const liveDrawn = new Set<string>();
  for (const x of liveExecutions(model, isActive)) {
    const e = pulseEdge(drawn, x);
    if (e) liveDrawn.add(e.id);
  }
  const halo = haloed(model, isActive);
  const liveOf = (rows: ReturnType<typeof mirrorRows>) => rows.flatMap((r) => r.edges).filter((e) => e.live).map((e) => e.id);

  assert.deepEqual(liveOf(mirrorRows(model, new Set(), halo, undefined, liveDrawn)), ['a', 'a'], 'both ends of the drawn live edge');
  assert.deepEqual(liveOf(mirrorRows(model, new Set(), halo, undefined, new Set())), [], 'an edge the canvas does not draw as live was said live');
});
