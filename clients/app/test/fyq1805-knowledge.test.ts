// "What Archeus knows" about one project, and the filtered Knowledge list its
// numbers lead to. The screens are checked in a browser by
// tests/v1/e2e/test_spa_fyq1805.py.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { coreQuery, filterFromQuery, filterItems, knowledgeHref, knownNumbers, pastDue } from '../src/state/knowledge.ts';
import { parse } from '../src/nav/destinations.ts';

const now = Date.parse('2026-06-01T00:00:00Z');
const item = (id: string, type: string, state: string, project_id: string | null = 'prj_1', valid_until: string | null = null) => ({ id, type, state, project_id, valid_until });
const items = [
  item('a', 'FACT', 'CONFIRMED'),
  item('b', 'FACT', 'CONFIRMED', 'prj_1', '2026-01-01T00:00:00Z'),
  item('c', 'FACT', 'CANDIDATE'),
  item('d', 'LESSON', 'CONFIRMED', 'prj_1', '2027-01-01T00:00:00Z'),
  item('e', 'DECISION', 'RETRACTED'),
  item('f', 'LESSON', 'CANDIDATE', null),
];
const words = (nums: { words: string }[]) => nums.map((n) => n.words);

test('the numbers: confirmed, waiting, past their date, by type', () => {
  const k = knownNumbers(items.filter((x) => x.project_id === 'prj_1'), now);
  assert.deepEqual(words(k.all), ['3 confirmed', '1 waiting for confirmation', '1 confirmed item is past its valid-until date']);
  assert.deepEqual(k.types.map((t) => [t.type, words(t.nums)]), [
    ['FACT', ['2 confirmed', '1 waiting for confirmation', '1 past its valid-until date']],
    ['LESSON', ['1 confirmed']],
  ]);
});

test('zero is said in words', () => {
  assert.deepEqual(words(knownNumbers([], now).all), ['Nothing confirmed yet.', 'Nothing waits for confirmation.']);
  assert.deepEqual(knownNumbers([], now).types, []);
  assert.deepEqual(words(knownNumbers([item('a', 'FACT', 'CONFIRMED')], now).all), ['1 confirmed', 'Nothing waits for confirmation.', 'None of the confirmed is past its valid-until date.']);
  assert.ok(knownNumbers([], now).all.every((n) => n.n === 0));
});

test('each number leads to the list filtered that way, and the list holds that many', () => {
  const mine = items.filter((x) => x.project_id === 'prj_1');
  const k = knownNumbers(mine, now);
  for (const n of [...k.all, ...k.types.flatMap((t) => t.nums)].filter((n) => n.n)) {
    const at = knowledgeHref({ project: 'prj_1', state: n.state, type: n.type });
    const route = parse(at);
    assert.equal(route.view, 'world');
    assert.ok(route.view === 'world' && route.knowledge);
    const f = filterFromQuery(route.view === 'world' ? route.query : '');
    assert.deepEqual(f, { project: 'prj_1', state: n.state, type: n.type });
    assert.equal(filterItems(items.filter((x) => x.project_id === f.project), f, now).length, n.n, n.words);
  }
  assert.equal(knowledgeHref({ project: 'prj_1', state: 'PAST', type: 'FACT' }), '#/world/knowledge?project=prj_1&state=PAST&type=FACT');
});

test('All projects and No project', () => {
  const ids = (project: string, state = '') => filterItems(items, { project, state, type: '' }, now).map((x) => x.id);
  assert.deepEqual(ids(''), ['a', 'b', 'c', 'd', 'e', 'f']);
  assert.deepEqual(ids('none'), ['f']);
  assert.deepEqual(ids('none', 'CONFIRMED'), []);
  // Core is asked for what it can say; "no project" and "past" are cut from its answer
  assert.deepEqual(coreQuery({ project: 'none', state: 'PAST', type: '' }), { state: 'CONFIRMED' });
  assert.deepEqual(coreQuery({ project: 'prj_1', state: 'CANDIDATE', type: 'FACT' }), { project: 'prj_1', state: 'CANDIDATE', type: 'FACT' });
  assert.deepEqual(coreQuery({ project: '', state: '', type: '' }), {});
});

test('past its date: elapsed or unreadable, never without one', () => {
  assert.equal(pastDue({}, now), false);
  assert.equal(pastDue({ valid_until: null }, now), false);
  assert.equal(pastDue({ valid_until: '2026-05-31T23:59:59Z' }, now), true);
  assert.equal(pastDue({ valid_until: '2026-06-02' }, now), false);
  assert.equal(pastDue({ valid_until: 'soon' }, now), true);
  // no zone is UTC wherever the browser is
  process.env.TZ = 'Europe/Rome';
  for (const end of ['2026-05-31T23:59:59', '2026-05-31 23:59:59']) assert.equal(pastDue({ valid_until: end }, now), true, end);
  for (const end of ['2026-06-01T00:00:01', '2026-06-01T01:00:01+01:00']) assert.equal(pastDue({ valid_until: end }, now), false, end);
});

test('the list without filters, and an address made by hand', () => {
  assert.equal(knowledgeHref({}), '#/world/knowledge');
  assert.deepEqual(parse('#/world/knowledge'), { view: 'world', knowledge: true });
  assert.deepEqual(filterFromQuery(undefined), { project: '', state: '', type: '' });
  assert.deepEqual(filterFromQuery('state=nonsense&type=x&other=1'), { project: '', state: '', type: '' });
});
