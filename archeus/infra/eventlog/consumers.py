"""Outbox consumers: a cursor and an effects table each (state-machines §14).

`deliver()` hands a consumer the events after its cursor, in seq order. For
each one it runs the handler (the side effect, OUTSIDE any transaction), commits
`(consumer, seq) -> result` to `consumer_effects`, and only then advances the
cursor. So a crash:
- before the effect is recorded re-delivers the event and the handler runs
  again — handlers must be idempotent in what they do outside the database;
- after the effect is recorded but before the cursor moved re-delivers the
  event and the handler is NOT run again: the effects table answers for it.

Delivery is at-least-once to the handler and never skips an event it still holds.
Cursors only move forward (`MAX`), so an out-of-date advance cannot rewind one. A
cursor that retention has passed (a consumer retired for RETIRED_DAYS) resumes at
the floor.

A handler that cannot handle an event yet raises `Hold` (P14, p14-design-gate
§11): the batch stops there, nothing is recorded and the cursor stays, so the
event is delivered again on a later pass and nothing after it overtakes it.
"""

import logging

from ...core.domain import events as ev
from . import outbox

log = logging.getLogger(__name__)


class Hold(Exception):
    """Stop this batch at this event; deliver it again later."""


def cursor(conn, name):
    r = conn.execute('SELECT last_seq FROM consumer_cursors WHERE name = ?', (name,)).fetchone()
    return r[0] if r else 0


def _record_effect(tx, *, name, seq, result):
    tx.execute('INSERT OR IGNORE INTO consumer_effects (consumer, event_seq, result, at) '
               'VALUES (?, ?, ?, ?)', (name, seq, result, tx.now))


def _register(tx, *, name):
    tx.execute('INSERT OR IGNORE INTO consumer_cursors (name, last_seq, updated_at) '
               'VALUES (?, ?, ?)', (name, outbox.floor(tx.conn), tx.now))


def _advance(tx, *, name, seq):
    tx.execute('INSERT INTO consumer_cursors (name, last_seq, updated_at) VALUES (?, ?, ?) '
               'ON CONFLICT (name) DO UPDATE SET '
               'last_seq = MAX(last_seq, excluded.last_seq), updated_at = excluded.updated_at',
               (name, seq, tx.now))


def deliver(db, name, handler, *, limit=100):
    """Deliver the next batch to *handler(event) -> str*; returns how many
    events the cursor moved past."""
    with db.read() as conn:
        known = conn.execute('SELECT 1 FROM consumer_cursors WHERE name = ?', (name,)).fetchone()
    if known is None:
        # the first call registers the consumer: its row holds retention at the floor it
        # starts from, before any event is read, so a consumer with no read yet keeps its events
        db.writer.execute(_register, {'name': name})
    with db.read() as conn:
        held = cursor(conn, name)
        if isinstance(held, bool) or not isinstance(held, int):
            raise ValueError('a cursor is an integer >= 0, got %r' % (held,))
        low = outbox.floor(conn)
        start = max(held, low)
        rows = outbox.rows_after(conn, start, limit=limit)
        done = {r[0] for r in conn.execute(
            'SELECT event_seq FROM consumer_effects WHERE consumer = ? AND event_seq > ?',
            (name, start))}
    if held < low:
        # a consumer with no cursor yet (held 0) was never pruned past: only a retired one is
        if held:
            log.warning('consumer %s: retention pruned past its cursor %d, resuming at %d',
                        name, held, low)
        db.writer.execute(_advance, {'name': name, 'seq': low})
    # the readable rows before one this reader cannot decode are delivered first; that
    # row then raises, and the cursor stays in front of it
    batch, poison = [], None
    for r in rows:
        try:
            batch.append(outbox.decode(r))
        except ValueError as err:
            poison = err
            break
    for n, event in enumerate(batch):
        if event.seq not in done:
            cause = ev.CAUSE.set(ev.caused_by(event))      # what the handler writes, it caused
            try:
                result = handler(event)
            except Hold:
                return n
            finally:
                ev.CAUSE.reset(cause)
            db.writer.execute(_record_effect, {'name': name, 'seq': event.seq,
                                               'result': str(result or '')})
        db.writer.execute(_advance, {'name': name, 'seq': event.seq})
    if poison is not None:
        raise poison
    return len(batch)
