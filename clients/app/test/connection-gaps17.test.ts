// T-1567: the connection walk's edges, the signed-out absorbing states, the banner
// text and the freshness matrix (data/connection.ts 33-93). Pure; every call gets
// its 'now' explicitly, so no clock is read.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { BANNER, freshness, initial, next, type Conn, type ConnState, type Signal } from '../src/data/connection.ts';

const run = (...sigs: Signal[]) => sigs.reduce((s, sig) => next(s, sig, 0), initial(0));
const at = (conn: Conn, gen = 0): ConnState => ({ conn, gen, since: 0 });

test('a new client starts connecting at generation 0', () => {
  assert.deepEqual(initial(5), { conn: 'connecting', gen: 0, since: 5 });
});

test('the first frame takes connecting to live at the given time, and live ignores frames', () => {
  const live = next(initial(0), 'frame', 7);
  assert.deepEqual(live, { conn: 'live', gen: 0, since: 7 });
  assert.equal(next(live, 'frame', 9), live);
});

test('stream_open from connecting is live at generation 0; from live it is the same object', () => {
  const live = next(initial(0), 'stream_open', 3);
  assert.deepEqual(live, { conn: 'live', gen: 0, since: 3 });
  assert.equal(next(live, 'stream_open', 4), live);
});

test('a resync before anything was shown is a fresh start: connecting, generation 1, no banner text', () => {
  const s = next(initial(0), 'resync', 1);
  assert.deepEqual(s, { conn: 'connecting', gen: 1, since: 1 });
});

test('a resync from live is resynced one generation on, and settled returns to live', () => {
  const live = run('stream_open');
  const resynced = next(live, 'resync', 1);
  assert.deepEqual(resynced, { conn: 'resynced', gen: 1, since: 1 });
  assert.deepEqual(next(resynced, 'settled', 2), { conn: 'live', gen: 1, since: 2 });
});

test('offline, online, then stream_open is a resync; a lost stream while offline changes nothing', () => {
  const live = run('stream_open');
  const off = next(live, 'offline', 1);
  assert.equal(off.conn, 'offline');
  const back = next(off, 'online', 2);
  assert.equal(back.conn, 'reconnecting');
  const resynced = next(back, 'stream_open', 3);
  assert.deepEqual(resynced, { conn: 'resynced', gen: 1, since: 3 });
  assert.equal(next(off, 'stream_lost', 4), off);
});

test('offline before the first frame, then stream_open, is live at generation 0', { todo: 'connection.ts:57 (and 53-54): a cold start that is offline first gives resynced gen 1, so the "Back" banner shows with nothing on screen' }, () => {
  const s = next(next(initial(0), 'offline', 1), 'stream_open', 2);
  assert.equal(s.conn, 'live');
  assert.equal(s.gen, 0);
});

test('unauthenticated and revoked return the same object for every later signal', () => {
  const signals: Signal[] = ['unauthorized', 'self_revoked', 'resync', 'online', 'frame', 'settled'];
  for (const dead of [run('stream_open', 'unauthorized'), run('self_revoked')]) {
    for (const sig of signals) assert.equal(next(dead, sig, 1), dead, `${dead.conn} ${sig}`);
  }
});

test('the banner has exactly the seven states; only live has none; resynced says it was read again', () => {
  assert.deepEqual(Object.keys(BANNER).sort(), ['connecting', 'live', 'offline', 'reconnecting', 'resynced', 'revoked', 'unauthenticated']);
  assert.equal(BANNER.live, null);
  for (const [conn, text] of Object.entries(BANNER)) {
    if (conn !== 'live') assert.ok(typeof text === 'string' && text.length > 0, conn);
  }
  assert.equal(BANNER.resynced, 'Back — everything on screen was read again.');
});

test('freshness: an error with no data is unavailable in every state', () => {
  const states: Conn[] = ['connecting', 'live', 'reconnecting', 'resynced', 'offline', 'unauthenticated', 'revoked'];
  for (const conn of states) assert.equal(freshness(at(conn), { gen: 0, error: 'x', hasData: false }), 'unavailable', conn);
});

test('freshness: the state and the generation decide between current, stale, reconnecting and unavailable', () => {
  const data = { gen: 0, hasData: true };
  assert.equal(freshness(at('reconnecting'), data), 'reconnecting');
  assert.equal(freshness(at('offline'), data), 'stale');
  assert.equal(freshness(at('live', 1), data), 'stale');
  assert.equal(freshness(at('live'), { ...data, pending: true }), 'stale');
  assert.equal(freshness(at('resynced', 1), { gen: 1, hasData: true }), 'current');
  assert.equal(freshness(at('connecting'), { gen: 0, hasData: false }), 'unavailable');
});

test('fyq510: a live entry that was never read is stale, not current', () => {
  assert.equal(freshness(at('live'), { gen: 0, hasData: false }), 'stale');
});
