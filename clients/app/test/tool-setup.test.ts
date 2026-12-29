// fyq1802: one answer per tool. Every branch of the shared rule; the terminal's copy is
// held to the same outputs by the parity cases.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { toolSetup } from '../src/state/toolsetup.ts';

const claude = (over = {}) => ({ id: 'claude_code', installed: true, execution: true, calls: true, unprobed: false, breaker: null, capabilities: ['headless', 'interactive'], ...over });
const row = (over = {}) => ({ id: 'claude_code', name: 'Claude Code', programs: ['claude'], state: 'up_to_date', status: 'up to date', installed: '2.0.0', newest: '2.0.0', command: 'claude update', ...over });
const account = (over = {}) => ({ id: 'acc_1', label: 'Work', harness_id: 'claude_code', health: 'AVAILABLE', auth_kind: 'subscription_oauth', resource_policy: { priority: 1 }, ...over });
const ok = [{ id: 'claude_code', headless: 'permitted', rotation: 'unknown' }];

type Args = Parameters<typeof toolSetup>;
const one = (h: unknown, u: unknown, a: unknown, t: unknown) => toolSetup(h as Args[0], u as Args[1], a as Args[2], t as Args[3])[0]!;
const said = (o: { h?: object; u?: object; a?: object[]; t?: object[] } = {}) => one([claude(o.h)], [row(o.u)], o.a ?? [account()], o.t ?? ok);

test('all well', () => {
  const x = said();
  assert.equal(x.state, 'ready');
  assert.equal(x.why, 'Archeus can run missions, open sessions, answer its own calls.');
  assert.equal(x.next, 'Nothing to do.');
  assert.deepEqual(x.accounts, ['Work: Available']);
});

test('tool missing names the programs looked for', () => {
  const x = said({ h: { installed: false, capabilities: [] }, u: { state: 'not_installed', installed: null } });
  assert.equal(x.state, 'not');
  assert.match(x.why, /was not found .*looked for: claude\)/);
  assert.match(x.next, /^Install Claude Code/);
});

test('switched off, and the two readings of "found" disagreeing', () => {
  assert.match(one([claude({ installed: false })], [], [], ok).why, /switched off/);
  assert.match(said({ h: { installed: false } }).why, /version check finds/);
  assert.equal(said({ u: { state: 'not_installed' } }).state, 'limited');
});

test('a tool that could not be looked at is not "not found"', () => {
  const x = said({ h: { installed: false, unprobed: true } });
  assert.equal(x.state, 'unknown');
  assert.match(x.why, /could not look/);
});

test('a tool Archeus cannot run work with', () => {
  const codex = row({ id: 'codex', name: 'Codex' });
  assert.equal(one([], [codex], [], ok).state, 'not');
  assert.match(one([], [codex], [], ok).why, /cannot run work with Codex yet/);
  assert.match(one([], [{ ...codex, state: 'not_installed' }], [], ok).why, /not found/);
  assert.equal(said({ h: { capabilities: [], execution: false } }).state, 'not');
});

test('the Archeus row is not a tool', () => {
  assert.deepEqual(toolSetup([], [row({ id: 'archeus' })] as Args[1], [], ok as Args[3]), []);
});

test('no account', () => {
  const x = said({ a: [] });
  assert.equal(x.state, 'limited');
  assert.match(x.why, /No account is added/);
  assert.match(x.next, /Add an account/);
});

test('account not usable', () => {
  const x = said({ a: [account({ health: 'UNAUTHENTICATED' })] });
  assert.equal(x.state, 'limited');
  assert.match(x.why, /Work is Unauthenticated/);
  assert.match(x.why, /still open sessions/);
  assert.match(x.next, /Check login again/);
  assert.equal(said({ h: { capabilities: ['headless'] }, a: [account({ health: 'DISABLED' })] }).state, 'not');
  assert.match(said({ a: [account({ health: 'LIMITED' })] }).next, /reset/);
  assert.match(said({ a: [account({ resource_policy: null })] }).why, /no resource rules/);
  assert.match(said({ a: [account({ health: 'DEGRADED' })] }).why, /only as a fallback/);
  // near its ceiling still gets work
  assert.equal(said({ a: [account({ health: 'CONSTRAINED' })] }).state, 'ready');
});

test('without rotation only the first subscription counts', () => {
  const two = [account({ id: 'acc_1', health: 'UNAUTHENTICATED' }), account({ id: 'acc_2', label: 'Home', resource_policy: { priority: 2 } })];
  assert.equal(said({ a: two }).state, 'limited');
  assert.match(said({ a: two }).accounts[1]!, /until you allow rotation/);
  assert.equal(said({ a: two, t: [{ ...ok[0], rotation: 'permitted' }] }).state, 'ready');
});

test('automated calls not allowed', () => {
  const x = said({ t: [] });
  assert.equal(x.state, 'limited');
  assert.match(x.why, /have not said/);
  assert.match(x.next, /archeus terms claude_code permit/);
  assert.match(said({ t: [{ id: 'claude_code', headless: 'refused' }] }).why, /You refused/);
});

test('a tool that only opens sessions', () => {
  assert.equal(said({ h: { execution: false, calls: false } }).state, 'limited');
});

test('a tool that failed to start', () => {
  const open = said({ h: { breaker: { state: 'open', until: '2026-12-24T10:00:00Z', error: 'spawn failed' } } });
  assert.equal(open.state, 'limited');
  assert.match(open.why, /spawn failed/);
  assert.match(open.next, /2026-12-24T10:00:00Z/);
  assert.match(said({ h: { breaker: { state: 'half_open', until: null, error: null } } }).why, /one task may try/);
});

test('update waiting keeps it usable and gives the command', () => {
  const x = said({ u: { state: 'update_available', newest: '2.1.0' } });
  assert.equal(x.state, 'ready');
  assert.match(x.next, /claude update/);
});

test('never checked is said, never "current"', () => {
  const x = said({ u: { state: 'not_checked', status: 'not checked yet', newest: null } });
  assert.match(x.next, /Check for updates/);
  assert.equal(x.update!.status, 'not checked yet');
  assert.match(said({ u: { state: 'check_failed' } }).next, /last update check failed/);
});

test('a read that failed is never ready', () => {
  for (const x of [one(null, [row()], [account()], ok), one([claude()], null, [account()], ok), one([claude()], [row()], null, ok), one([claude()], [row()], [account()], null)])
    assert.equal(x.state, 'unknown', x.why);
});
