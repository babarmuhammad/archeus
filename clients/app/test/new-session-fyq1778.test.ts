// Starting a session from the app: the launch body, what is offered, and why a
// press is not possible.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { accountsFor, defaultsProblem, effortsFor, launchBody, launchProblem, startable, whyNot } from '../src/state/newsession.ts';
import type { Account, Harness } from '../src/api/generated.ts';

const project = { id: 'prj_1', root_paths: ['/work/one', '/work/two'] };
const tool = (id: string, installed = true, capabilities = ['interactive']) =>
  ({ id, installed, capabilities, models: [{ id: 'big' }, { id: 'small', efforts: ['low'] }], efforts: ['low', 'high'] }) as unknown as Harness;

test('the chosen tool, account, model and effort are the body, for the project', () => {
  assert.deepEqual(launchBody(project, { harness: 'claude_code', account: 'acc_1', model: 'big', effort: 'high', mode: '', folder: '/work/two' }, 'k1'), {
    harness_id: 'claude_code', cwd: '/work/two', launch: true, project_id: 'prj_1',
    account_id: 'acc_1', model: 'big', effort: 'high', permission_mode: null, idempotency_key: 'k1',
  });
});

test('a default is sent as not chosen, in the project’s first folder', () => {
  assert.deepEqual(launchBody(project, { harness: 'claude_code', account: '', model: '', effort: '', mode: '', folder: '' }, 'k2'), {
    harness_id: 'claude_code', cwd: '/work/one', launch: true, project_id: 'prj_1',
    account_id: null, model: null, effort: null, permission_mode: null, idempotency_key: 'k2',
  });
});

test('only an installed tool that runs interactively is offered, with its own accounts and efforts', () => {
  assert.deepEqual(startable([tool('a'), tool('gone', false), tool('headless', true, ['headless'])]).map((h) => h.id), ['a']);
  const account = (id: string, harness_id: string, health = 'AVAILABLE') => ({ id, harness_id, health }) as unknown as Account;
  assert.deepEqual(accountsFor([account('1', 'a'), account('2', 'b'), account('3', 'a', 'DISABLED')], 'a').map((a) => a.id), ['1']);
  assert.deepEqual(effortsFor(tool('a'), ''), ['low', 'high']);
  assert.deepEqual(effortsFor(tool('a'), 'small'), ['low']);
  assert.deepEqual(effortsFor(undefined, ''), []);
});

test('a project without a folder, and no tool, say why nothing can start', () => {
  assert.match(whyNot(undefined, tool('a'))!, /Choose a project/);
  assert.match(whyNot({ id: 'p', root_paths: [] }, tool('a'))!, /no folder/);
  assert.match(whyNot(project, undefined)!, /No coding tool/);
  assert.equal(whyNot(project, tool('a')), null);
});

test('nothing starts before the project’s defaults are read, nor when they cannot be', () => {
  assert.match(defaultsProblem(project, {})!, /Reading/);
  assert.match(defaultsProblem(project, { error: new Error('gone') })!, /could not be read/);
  assert.equal(defaultsProblem(project, { data: {}, error: new Error('a later read') }), null);
  assert.equal(defaultsProblem(undefined, {}), null);
});

test('a failed launch is said with its reason', () => {
  assert.equal(launchProblem(null), null);
  assert.equal(launchProblem(undefined), null);
  assert.equal(launchProblem('OSError: no terminal'), 'Launch failed: OSError: no terminal');
  assert.match(launchProblem('launch_expired')!, /Core restarted/);
});

test('the form is not offered without the control scope, and both pages hold it', () => {
  const read = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8');
  assert.match(read('../src/surfaces/NewSession.tsx'), /can\('control'\) \? <Form/);
  assert.match(read('../src/surfaces/World.tsx'), /<NewSession key=\{x\.id\} project=\{x\}/);
  assert.match(read('../src/surfaces/Control.tsx'), /<NewSession \/>/);
});
