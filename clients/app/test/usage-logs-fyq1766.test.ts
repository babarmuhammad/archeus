// fyq1766: the Usage and Logs pages. The words and the paging are pure; the
// surfaces have no DOM harness, so they are probed by source shape.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CONTROL_SECTIONS } from '../src/nav/table.ts';
import { newestFirst, usageFigures } from '../src/state/usage.ts';
import { PAGE, eventWords, logWindow, ofKind, pageEvents } from '../src/state/logs.ts';

const figures = (r: Record<string, unknown>) => Object.fromEntries(usageFigures({ calls: 2, tokens_in: null, tokens_out: null, cache_read: null, cache_write: null, cost_usd: null, complete: true, ...r }));

test('a figure nobody reported is unknown, never 0', () => {
  const f = figures({ tokens_out: 0 });
  assert.equal(f['Tokens in'], 'unknown');
  assert.equal(f['Cost'], 'unknown');
  assert.equal(f['Tokens out'], '0');
  assert.equal(f['Calls'], '2');
});

test('a partial sum is a lower bound, and a small cost is not rounded to nothing', () => {
  assert.equal(figures({ tokens_in: 1200, complete: false })['Tokens in'], 'at least 1,200');
  assert.equal(figures({ cost_usd: 0.0042 })['Cost'], '$0.0042');
  assert.equal(figures({ cost_usd: 12.5 })['Cost'], '$12.50');
});

test('days read newest first and the unattributed row stays last', () => {
  const rows = [{ day: '2026-01-01' }, { day: '2026-01-02' }, { day: null }];
  assert.deepEqual(newestFirst(rows, 'day').map((r) => r.day), ['2026-01-02', '2026-01-01', null]);
  assert.deepEqual(newestFirst(rows, 'account'), rows);
});

test('the log pages walk back from the head without overlap and stop at the floor', () => {
  assert.deepEqual(logWindow(120, 1, 0), { after: 70, upper: 120 });
  assert.deepEqual(logWindow(120, 1, 1), { after: 20, upper: 70 });
  assert.deepEqual(logWindow(120, 1, 2), { after: 0, upper: 20 });
  assert.equal(logWindow(120, 1, 3), null);
  assert.deepEqual(logWindow(120, 100, 0), { after: 99, upper: 120 });
  assert.equal(logWindow(0, 0, 0), null);
  assert.equal(PAGE, 50);
});

const ev = (seq: number, kind = 'mission', type = 'mission.updated', payload = {}) => ({ seq, type, subject: { kind, id: `x_${seq}` }, payload }) as never;

test('a page is newest first and never runs past its window', () => {
  assert.deepEqual(pageEvents([ev(1), ev(2), ev(3)], 2).map((e: { seq: number }) => e.seq), [2, 1]);
});

test("a running attempt's progress ticks are not entries: they come up to once a second", () => {
  assert.deepEqual(pageEvents([ev(1), ev(2, 'execution', 'execution.progress')], 2).map((e: { seq: number }) => e.seq), [1]);
});

test('a state change is said in the state words the app has; anything else is its raw type', () => {
  assert.equal(eventWords(ev(1, 'mission', 'mission.state_changed', { to: 'EXECUTING' })), 'Mission: Executing');
  assert.equal(eventWords(ev(1, 'mission', 'mission.updated', { to: 'EXECUTING' })), 'mission.updated');
  assert.equal(eventWords(ev(1, 'account', 'account.registered')), 'account.registered');
});

test('the kind filter narrows what is loaded', () => {
  const all = [ev(1), ev(2, 'account')];
  assert.equal(ofKind(all, '').length, 2);
  assert.equal(ofKind(all, 'account').length, 1);
});

test('both pages are Control sections', () => {
  const ids = CONTROL_SECTIONS.map((s) => s.id as string);
  assert.ok(ids.includes('usage') && ids.includes('logs'));
});

test('the log never prints a payload, and reads its head afresh', () => {
  const src = readFileSync(new URL('../src/surfaces/Logs.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(src, /payload|JSON\.stringify/);
  assert.match(src, /api\.sync\(send\(\)\)/);
});
