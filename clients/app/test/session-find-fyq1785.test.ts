// Finding a session and saying which mission it continues (fyq1785).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { atFilters, FILTERS, filtering, findSessions, missionChoices, PAGE, readFilters, stateOf, writeFilters, type Filters } from '../src/state/sessions.ts';
import { href, parse } from '../src/nav/destinations.ts';
import type { Mission, Session } from '../src/api/generated.ts';

const s = (id: string, more: Partial<Session> = {}): Session => ({ id, harness_id: 'claude_code', mode: 'manual', state: 'CLOSED', workspace_id: 'ws', cwd: '/w', last_seen_seq: 0, ...more });
const names = { project: (id: string) => ({ p1: 'Lighthouse', p2: 'Harbour' })[id], mission: (id: string) => ({ m1: 'Repair the lamp' })[id] };
const list = [
  s('a', { title: 'Tidal tables', project_id: 'p1', account_id: 'acc', state: 'OPEN' }),
  s('b', { project_id: 'p2', mission_id: 'm1', harness_id: 'pi', state: 'LOST' }),
  s('c', { state: 'OPEN', launch_error: 'no terminal' }),
  s('d', { project_id: 'p1', archived_at: '2026-12-01T00:00:00Z' }),
];
const found = (f: Partial<Filters>) => findSessions(list, { ...FILTERS, ...f }, names).map((x) => x.id);

test('search finds by title, project name and mission name, ignoring case', () => {
  assert.deepEqual(found({ q: 'tidal' }), ['a']);
  assert.deepEqual(found({ q: 'HARBOUR' }), ['b']);
  assert.deepEqual(found({ q: ' lamp ' }), ['b']);
  assert.deepEqual(found({ q: 'lighthouse' }), ['a', 'd']);
  assert.deepEqual(found({ q: 'nothing' }), []);
});

test('each filter alone, and two together', () => {
  assert.deepEqual(found({ project: 'p1' }), ['a', 'd']);
  assert.deepEqual(found({ project: 'none' }), ['c']);
  assert.deepEqual(found({ tool: 'pi' }), ['b']);
  assert.deepEqual(found({ account: 'acc' }), ['a']);
  assert.deepEqual(found({ account: 'none' }), ['b', 'c', 'd']);
  assert.deepEqual(found({ state: 'open' }), ['a']);
  assert.deepEqual(found({ state: 'lost' }), ['b']);
  assert.deepEqual(found({ project: 'p1', state: 'archived' }), ['d']);
  assert.deepEqual(found({ q: 'tables', tool: 'pi' }), []);
});

test('a launch that failed and an archived session are states of their own', () => {
  assert.deepEqual(list.map(stateOf), ['open', 'lost', 'launch_failed', 'archived']);
  assert.deepEqual(found({ state: 'launch_failed' }), ['c']);
  assert.deepEqual(found({ state: 'closed' }), []);
});

test('the address keeps the filters', () => {
  const f: Filters = { q: 'lamp & co/?#%', project: 'p2', tool: 'pi', account: 'none', state: 'launch_failed' };
  const h = href({ view: 'control', section: 'sessions', query: writeFilters(f) });
  const r = parse(h);
  assert.equal(r.view === 'control' && r.section, 'sessions');
  assert.deepEqual(readFilters(r.view === 'control' ? r.query : ''), f);
  assert.equal(href(r), h);
  assert.equal(href({ view: 'control', section: 'sessions', query: writeFilters(FILTERS) }), '#/control/sessions');
  assert.deepEqual(parse('#/control/sessions'), { view: 'control', section: 'sessions' });
  assert.equal(filtering(FILTERS), false);
  assert.equal(filtering({ ...FILTERS, state: 'open' }), true);
  assert.equal(filtering({ ...FILTERS, q: '  ' }), false);
});

test('an address typed by hand is the same address', () => {
  assert.equal(atFilters('#/control/sessions?q=hello%20world', 'q=hello%20world'), true);
  assert.equal(atFilters('#/control/sessions?q=hello+world', 'q=hello%20world'), true);
  // an older change still in the queue, and another page
  assert.equal(atFilters('#/control/sessions?q=hello+world', 'q=hello'), false);
  assert.equal(atFilters('#/control/accounts', ''), false);
});

test('a page is 100 sessions', () => assert.equal(PAGE, 100));

test('the missions offered are those of the session’s workspace and project that are not finished', () => {
  const m = (id: string, project_id: string | null, state: Mission['state'] = 'EXECUTING', workspace_id = 'ws') => ({ id, project_id, state, workspace_id, title: id }) as Mission;
  const all = [m('ok', 'p1'), m('other', 'p2'), m('none', null), m('done', 'p1', 'COMPLETED'), m('failed', 'p1', 'FAILED'), m('off', 'p1', 'CANCELLED'), m('far', 'p1', 'PAUSED', 'ws2')];
  assert.deepEqual(missionChoices(all, list[0]!).map((x) => x.id), ['ok']);
  assert.deepEqual(missionChoices(all, list[2]!).map((x) => x.id), ['none']);
});
