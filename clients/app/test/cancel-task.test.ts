// Owner Q444: the plan tab offers "Cancel task" through the shared ActionButton: Core's one
// route, the task's version, the step-up PIN of a paired client, the shared words.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { taskCancel } from '../src/state/present.ts';

const mission = readFileSync(new URL('../src/surfaces/Mission.tsx', import.meta.url), 'utf8');
const planTab = mission.slice(mission.indexOf('function PlanTab'), mission.indexOf('/** The task fields a plan edit'));

test('each task of the plan tab offers Cancel task, confirmed, disabled with the reason', () => {
  assert.match(planTab, /label="Cancel task"\s+scope="control"\s+kind="danger"\s+confirm=\{said\.confirm\}/);
  assert.match(planTab, /disabled=\{said\.why \?\? stepUpBlocked\(capability, pin\)\}/);
  assert.match(planTab, /api\.cancelTask\(send\(\), t\.id, \{ idempotency_key: key, expected_version: t\.version, step_up: needsPin \? pin : undefined \}\)/);
});

test('the confirmation names the task and every task that follows it', () => {
  const { why, confirm } = taskCancel('EXECUTING', true, [
    { key: 't1', title: 'Read', state: 'READY' },
    { key: 't2', title: 'Test', state: 'PENDING', depends_on: ['t1'] },
    { key: 't3', title: 'Docs', state: 'PENDING', depends_on: ['t2'] },
    { key: 't4', title: 'Apart', state: 'PENDING' },
  ], 't1');
  assert.equal(why, null);
  assert.match(confirm, /^Cancel task t1 · Read\./);
  assert.match(confirm, /t2 · Test, t3 · Docs\./);
  assert.doesNotMatch(confirm, /Apart/);
});
