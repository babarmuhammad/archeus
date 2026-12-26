// A mission may start from a session: which ones are offered, and what the choice sends.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sessionChoice, sessionWord, startChoices } from '../src/state/sessions.ts';
import type { Mission, Session } from '../src/api/generated.ts';

const mission = { workspace_id: 'ws_global', project_id: 'prj_1' } as unknown as Mission;
const s = (id: string, over: Record<string, unknown> = {}) => ({ id, workspace_id: 'ws_global', project_id: 'prj_1', mode: 'manual', ...over }) as unknown as Session;

test('only the mission’s own project is offered, and no agent run', () => {
  const list = [s('ses_1'), s('ses_2', { project_id: 'prj_2' }), s('ses_3', { mode: 'headless' }), s('ses_4', { workspace_id: 'ws_other' })];
  assert.deepEqual(startChoices(list, mission).map((x) => x.id), ['ses_1']);
});

test('a chosen session is sent with its policy', () => {
  assert.deepEqual(sessionChoice('ses_1'), { session_policy: 'from_session', from_session: 'ses_1' });
  assert.deepEqual(sessionChoice('new'), { session_policy: 'new', from_session: null });
  assert.deepEqual(sessionChoice(''), { session_policy: null, from_session: null });
});

test('a setting that came from the project says so', () => {
  assert.equal(sessionWord({ session_policy: 'new', from_project: [{ key: 'session_policy', id: 'new' }] }), 'always a new one (from the project)');
  assert.equal(sessionWord({ session_policy: 'new' }), 'always a new one');
  assert.equal(sessionWord({}), 'Archeus decides');
});
