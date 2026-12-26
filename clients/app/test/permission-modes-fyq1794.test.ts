// How a new session asks for permission, in the app: what is sent, what is
// refused before the press, and that no screen names a mode of its own.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chosen, launchBody, modeName, modeProblem, pickableModes } from '../src/state/newsession.ts';
import type { Harness } from '../src/api/generated.ts';

const tool = {
  id: 'claude_code',
  permission_modes: [
    { id: 'account', name: 'the account’s own', meaning: 'as set', not_for: [] },
    { id: 'plan', name: 'plan', meaning: 'read-only', not_for: [] },
    { id: 'auto', name: 'auto', meaning: 'a classifier', not_for: ['haiku'] },
  ],
} as unknown as Harness;
const bare = { id: 'pi' } as unknown as Harness;
const project = { id: 'prj_1', root_paths: ['/work/one'] };
const pick = { harness: 'claude_code', account: '', model: '', effort: '', mode: '', folder: '' };

test('the picked mode is sent, and nothing picked is sent as not chosen', () => {
  assert.equal(launchBody(project, { ...pick, mode: 'plan' }, 'k').permission_mode, 'plan');
  assert.equal(launchBody(project, pick, 'k').permission_mode, null);
});

test('the project’s mode is taken for its tool only, and the person may clear it', () => {
  const now = { harness_id: 'claude_code', permission_mode: 'plan' };
  assert.equal(chosen({}, now, 'x').mode, 'plan');
  assert.equal(chosen({ mode: '' }, now, 'x').mode, '');
  assert.equal(chosen({ harness: 'pi' }, now, 'x').mode, '');
});

test('the offered modes and their words are Core’s; a tool without modes shows none', () => {
  assert.deepEqual(pickableModes(tool).map((m) => m.id), ['plan', 'auto']);
  assert.deepEqual(pickableModes(bare), []);
  assert.deepEqual(pickableModes(undefined), []);
  assert.equal(modeName(tool, null), 'the account’s own');
  assert.equal(modeName(tool, 'plan'), 'plan');
  assert.equal(modeName(bare, null), null);
});

test('auto with a model it does not work with is said before the press', () => {
  assert.match(modeProblem(tool, 'auto', 'haiku')!, /auto.*haiku/);
  assert.equal(modeProblem(tool, 'auto', 'sonnet'), null);
  assert.equal(modeProblem(tool, 'plan', 'haiku'), null);
  assert.equal(modeProblem(bare, '', 'haiku'), null);
});

test('no screen names a mode of its own', () => {
  for (const file of ['../src/surfaces/NewSession.tsx', '../src/surfaces/Control.tsx', '../src/state/newsession.ts', '../src/surfaces/ProjectDefaults.tsx'])
    assert.doesNotMatch(readFileSync(new URL(file, import.meta.url), 'utf8'), /acceptEdits|bypassPermissions|dontAsk/);
});
