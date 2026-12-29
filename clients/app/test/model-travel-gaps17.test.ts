// T-1568: the execution pulse, the travelling marker and its timeline target in
// graph/model.ts (326-416). Pure: a Model from build(), hand-made Drawn edges,
// a spy for isActive. No DOM, no clock, no random.
import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { PULSE_EVERY_MS, build, haloed, keyOf, liveExecutions, markerFor, markerTarget, pulseEdge, pulseFor, travelOf, type Drawn, type GEdge, type GraphData, type Ref, type Travel } from '../src/graph/model.ts';

const X1: Ref = { kind: 'execution', id: 'x1' };
const X2: Ref = { kind: 'execution', id: 'x2' };
const T1: Ref = { kind: 'task', id: 't1' };
const F: Ref = { kind: 'file', id: 'f1' };
const K: Ref = { kind: 'knowledge_item', id: 'k1' };

const DATA: GraphData = {
  nodes: [
    { ...X1, label: 'first', machine: 'execution', state: 'RUNNING' },
    { ...X2, label: 'second', machine: 'execution', state: 'QUEUED' },
    { ...T1, label: 'task', machine: 'task', state: 'RUNNING' },
    { ...K, label: 'note', machine: 'execution', state: 'RUNNING' },
    { ...F, label: 'file' },
  ],
  edges: [
    { id: 'e1', field: 'executions.task_id', from: X1, to: T1 },
    { id: 'e2', field: 'executions.task_id', from: X2, to: T1 },
    { id: 'e3', field: 'tasks.files', from: T1, to: F },
  ],
};

const kX1 = keyOf(X1);
const kX2 = keyOf(X2);
const kT1 = keyOf(T1);
const kF = keyOf(F);
const kK = keyOf(K);
const E1: GEdge = DATA.edges[0];

const isRunning = (_machine: string, state: string) => state === 'RUNNING';

const dr = (id: string, a: string, b: string, edges: GEdge[] = []): Drawn => ({
  id,
  a,
  b,
  count: edges.length || 1,
  edges,
  inactive: false,
  structural: false,
});

const frame = (subject: Ref, event = 'execution.updated') => ({ event, data: { subject } });

test('test_live_executions_only_executions', () => {
  assert.deepEqual([...liveExecutions(build(DATA), isRunning)], [kX1]);
});

test('test_live_executions_isactive_args', () => {
  const spy = mock.fn(isRunning);
  liveExecutions(build(DATA), spy);
  assert.deepEqual(
    spy.mock.calls.map((c) => c.arguments),
    [
      ['execution', 'RUNNING'],
      ['execution', 'QUEUED'],
    ],
  );
});

test('test_haloed_any_kind_with_state', () => {
  const halo = haloed(build(DATA), isRunning);
  assert.deepEqual([...halo].sort(), [kK, kT1, kX1].sort());
  assert.ok(!halo.has(kX2));
});

test('test_pulse_edge_first_match_or_null', () => {
  const pick = [dr('q', kX1, kT1, [{ id: 'q', field: 'executions.task_id', from: X1, to: T1 }]), dr('p', kX1, kF, [{ id: 'p', field: 'executions.task_id', from: X1, to: F }])];
  assert.equal(pulseEdge(pick, kX1), pick[0]);
  assert.equal(pulseEdge([dr('e3', kT1, kF, [DATA.edges[2]]), dr('e1', kX1, kT1, [E1])], kX1)?.id, 'e1');
  assert.equal(pulseEdge([dr('e3', kT1, kF, [DATA.edges[2]])], kX1), null);
  assert.equal(pulseEdge([dr('r', kT1, kX1, [{ id: 'r', field: 'executions.task_id', from: T1, to: X1 }])], kX1), null, 'the edge leaves the task, not the execution');
});

test('test_pulse_for_refusals', () => {
  const drawn = [dr('e1', kX1, kT1, [E1])];
  const live = new Set(['e1']);
  const none = new Map<string, number>();
  assert.equal(pulseFor(frame(X1), drawn, live, none, 1000, false), drawn[0], 'control: the same frame pulses');
  assert.equal(pulseFor(frame(X1), drawn, live, none, 1000, true), null, 'reduced motion');
  assert.equal(pulseFor(frame(X1, 'task.updated'), drawn, live, none, 1000, false), null, 'not an execution event');
  assert.equal(pulseFor(frame(T1), drawn, live, none, 1000, false), null, 'subject is not an execution');
});

test('test_pulse_rate_boundary', () => {
  const drawn = [dr('e1', kX1, kT1, [E1])];
  const live = new Set(['e1']);
  const now = 10_000;
  assert.equal(pulseFor(frame(X1), drawn, live, new Map([['e1', now - PULSE_EVERY_MS + 1]]), now, false), null);
  assert.equal(pulseFor(frame(X1), drawn, live, new Map([['e1', now - PULSE_EVERY_MS]]), now, false), drawn[0]);
});

test('test_marker_direction_from_subject_end', () => {
  const m = build(DATA);
  const vis = new Set(m.nodes.map((n) => keyOf(n)));
  const live = new Set(['e1']);
  const atA = [dr('e1', kX1, kT1, [E1])];
  const atB = [dr('e1', kT1, kX1, [E1])];
  assert.deepEqual(markerFor(frame(X1), m, vis, atA, live), { edge: 'e1', from: kX1, to: kT1 });
  assert.deepEqual(markerFor(frame(X1), m, vis, atB, live), { edge: 'e1', from: kX1, to: kT1 });
});

test('test_marker_needs_live_edge_and_execution', () => {
  const m = build(DATA);
  const vis = new Set(m.nodes.map((n) => keyOf(n)));
  const drawn = [dr('e1', kX1, kT1, [E1])];
  assert.notEqual(markerFor(frame(X1), m, vis, drawn, new Set(['e1'])), null, 'control');
  assert.equal(markerFor(frame(X1), m, vis, drawn, new Set()), null, 'edge not live');
  assert.equal(markerFor(frame(T1), m, vis, drawn, new Set(['e1'])), null, 'subject not an execution');
});

test('test_marker_target_round_trip', () => {
  const t: Travel = { edge: 'e1', from: kX1, to: kT1 };
  assert.deepEqual(JSON.parse(markerTarget(t, undefined)), ['e1', kX1, kT1, null]);
  assert.deepEqual(JSON.parse(markerTarget(t, 5)), ['e1', kX1, kT1, 5]);
  assert.deepEqual(travelOf(markerTarget(t, 5)), t);
});

test('test_travel_of_rejects_non_json', () => {
  assert.throws(() => travelOf('not json'), SyntaxError);
  assert.deepEqual(travelOf('["e1"]'), { edge: 'e1', from: undefined, to: undefined }, 'the shape is not checked');
});
