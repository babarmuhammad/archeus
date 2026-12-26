import { test } from 'node:test';
import assert from 'node:assert/strict';
import { automationForm, simulationText } from '../src/state/present.ts';

const draft = { name: ' Nightly ', project: '', count: '2', unit: 'h', title: 'Run', objective: 'Run the tests', criteria: 'All pass\n\n  Report read ' };

test('the form sends only what Core accepts', () => {
  const { why, body } = automationForm(draft);
  assert.equal(why, null);
  assert.deepEqual(body, {
    name: 'Nightly', project_id: null, trigger: { kind: 'schedule', every: '2h' },
    template: { title: 'Run', objective: 'Run the tests', success_criteria: [{ text: 'All pass', check: 'human' }, { text: 'Report read', check: 'human' }] },
  });
  for (const bad of [{ count: '8', unit: 'd' }, { count: '0' }, { count: '1.5' }, { count: '' }, { name: ' ' }, { title: '' }, { objective: '' }])
    assert.ok(automationForm({ ...draft, ...bad }).why, JSON.stringify(bad));
});

test('what a try says', () => {
  assert.deepEqual(simulationText({ days: 30, scheduled: 1, matched: [] }), [
    'If it had been on for the last 30 days it would have come due 1 time.',
    'Nothing was started. The depth and hourly limits are not tried.',
  ]);
  assert.match(simulationText({ days: 30, examined: 0, matched: [], refused: 'no such type' })[0], /no such type/);
  const many = Array.from({ length: 1000 }, (_, i) => ({ seq: i, at: '2026-12-20T10:00:00Z', subject: { kind: 'mission', id: 'msn_1' } }));
  const said = simulationText({ days: 30, examined: 1500, matched: many });
  assert.match(said[0], /at least 1000 of/);
  assert.ok(said.includes('…and 980 more.'));
});
