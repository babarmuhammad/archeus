// A mission started from a session's page: when it is offered and what is sent.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { missionFrom, startsMission } from '../src/state/sessions.ts';
import { blockedReason } from '../src/state/present.ts';
import type { Session } from '../src/api/generated.ts';

const s = (over: Record<string, unknown> = {}) => ({ id: 'ses_1', project_id: 'prj_1', mode: 'manual', ...over }) as unknown as Session;

test('offered for a conversation, not for an agent run or a deleted one', () => {
  assert.equal(startsMission(s()), true);
  assert.equal(startsMission(s({ mode: 'interactive_attached' })), true);
  for (const over of [{ mode: 'headless' }, { deleted_at: 'x' }, { deleting_at: 'x' }])
    assert.equal(startsMission(s(over)), false, JSON.stringify(over));
});

test('the goal is sent whole, named by its first line, for the session and its project', () => {
  assert.deepEqual(missionFrom(s(), '\n  Keep   the old cookie name \nand say why\n', 'k1'), {
    title: 'Keep the old cookie name',
    objective: 'Keep   the old cookie name \nand say why',
    from_session: 'ses_1',
    project_id: 'prj_1',
    idempotency_key: 'k1',
  });
  assert.equal(missionFrom(s(), 'a'.repeat(300), 'k').title.length, 120);
});

test('a session with no project names none', () => {
  assert.equal('project_id' in missionFrom(s({ project_id: null }), 'go', 'k'), false);
});

test('a blocked mission’s reason is its newest move to blocked', () => {
  const e = (to: string, reason?: string, type = 'mission.state_changed') => ({ type, payload: { to, reason } });
  assert.equal(blockedReason([e('BLOCKED', 'task', 'task.state_changed'), e('BLOCKED', 'new'), e('BLOCKED', 'old')]), 'new');
  assert.equal(blockedReason([e('BLOCKED'), e('READY', 'other')]), '');
  assert.equal(blockedReason([]), '');
});
