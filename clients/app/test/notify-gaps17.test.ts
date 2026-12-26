// T-1570: the notification constants, the browser storage guard, the setting's
// read and write, the grant matrix, noteOf's key, title and body cap, and the
// Notifier's kind filter and baseline rule (state/notify.ts 13-99). The global
// localStorage is replaced by a getter for the guard probe and restored after.
import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import type { AttentionItem } from '../src/api/generated.ts';
import { attentionLabel } from '../src/state/present.ts';
import { BODY_MAX, NOTIFY_KEY, NOTIFY_KINDS, Notifier, browserStorage, mayNotify, noteOf, notifyState, notifyWanted, setNotifyWanted, type Note, type NotifyState } from '../src/state/notify.ts';

const original = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');

afterEach(() => {
  if (original) Object.defineProperty(globalThis, 'localStorage', original);
  else Reflect.deleteProperty(globalThis, 'localStorage');
});

const item = (kind: AttentionItem['kind'], id: string, reason: string | null = null): AttentionItem => ({
  kind,
  ref: { kind, id },
  state: 'PENDING',
  reason_code: 'x',
  reason,
  mission_id: null,
  project_id: null,
  since: '2026-11-09T10:00:00Z',
});

const APR = 'apr_' + '0'.repeat(26);
const ARC = 'arc_' + '0'.repeat(26);

test('test_notify_constants', () => {
  assert.equal(NOTIFY_KEY, 'archeus-notify');
  assert.deepEqual([...NOTIFY_KINDS], ['approval', 'verification', 'mission']);
  assert.equal(BODY_MAX, 140);
});

test('test_browser_storage_guard', () => {
  const stub = { getItem: () => 'on', setItem: () => {} };
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    get() {
      throw new Error('denied');
    },
  });
  assert.equal(browserStorage(), null);
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, get: () => stub });
  assert.equal(browserStorage(), stub);
});

test('test_notify_wanted_reads', () => {
  assert.equal(notifyWanted(null), false);
  assert.equal(notifyWanted({ getItem: () => { throw new Error('denied'); } }), false);
  assert.equal(notifyWanted({ getItem: () => 'on' }), true);
  assert.equal(notifyWanted({ getItem: () => 'off' }), false);
});

test('test_set_notify_wanted_writes', () => {
  assert.doesNotThrow(() => setNotifyWanted(null, true));
  assert.doesNotThrow(() => setNotifyWanted({ setItem: () => { throw new Error('denied'); } }, true));
  const written = new Map<string, string>();
  const store = { setItem: (k: string, v: string) => void written.set(k, v) };
  setNotifyWanted(store, true);
  assert.equal(written.get(NOTIFY_KEY), 'on');
  setNotifyWanted(store, false);
  assert.equal(written.get(NOTIFY_KEY), 'off');
});

test('test_may_notify_needs_grant', () => {
  assert.equal(mayNotify(true, 'granted'), true);
  assert.equal(mayNotify(true, 'prompt'), false);
  assert.equal(mayNotify(true, 'default'), false);
  assert.equal(mayNotify(false, 'granted'), false);
});

test('test_notify_state_matrix', () => {
  const cases: [boolean, string | undefined, NotifyState][] = [
    [true, undefined, 'unsupported'],
    [false, undefined, 'unsupported'],
    [true, 'denied', 'blocked'],
    [false, 'denied', 'blocked'],
    [true, 'granted', 'on'],
    [false, 'granted', 'off'],
    [true, 'default', 'off'],
  ];
  for (const [wanted, permission, state] of cases) assert.equal(notifyState(wanted, permission), state, `${wanted} ${permission}`);
});

test('test_note_of_key_title_body', () => {
  const i = item('approval', APR, `see ${ARC}`);
  const expected: Note = { key: `approval:${APR}`, title: attentionLabel(i), body: 'see artifact record' };
  assert.deepEqual(noteOf(i), expected);
});

test('test_body_cap_exact', () => {
  const over = noteOf(item('approval', APR, 'x'.repeat(200))).body;
  assert.equal(over.length, BODY_MAX);
  assert.equal(over, 'x'.repeat(BODY_MAX - 1) + '…');
  const exact = noteOf(item('approval', APR, 'x'.repeat(BODY_MAX))).body;
  assert.equal(exact, 'x'.repeat(BODY_MAX));
  assert.ok(!exact.endsWith('…'));
});

test('test_non_notify_kinds_ignored', () => {
  const shown: Note[] = [];
  const n = new Notifier({ enabled: () => true, hidden: () => true, show: (x) => shown.push(x) });
  const digest = { ...item('approval', 'dg_1'), kind: 'digest' } as unknown as AttentionItem;
  n.read([], 1);
  n.read([digest, item('approval', APR)], 2);
  assert.deepEqual(shown.map((x) => x.key), [`approval:${APR}`]);
});

test('test_undefined_seq_does_not_set_baseline', () => {
  const shown: Note[] = [];
  const n = new Notifier({ enabled: () => true, hidden: () => true, show: (x) => shown.push(x) });
  const a1 = item('approval', APR);
  const a2 = item('approval', 'apr_' + '1'.repeat(26));
  n.read([a1], undefined);
  n.read([a1], 1);
  assert.equal(shown.length, 0, 'the read at 1 is the baseline');
  n.read([a1, a2], 2);
  assert.deepEqual(shown.map((x) => x.key), [`approval:${a2.ref.id}`]);
});
