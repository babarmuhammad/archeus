"""Outbox consumers: a cursor and an effects table each (state-machines §14).

`deliver()` hands a consumer the events after its cursor, in seq order. For
each one it runs the handler (the side effect, OUTSIDE any transaction), commits
`(consumer, seq) -> result` to `consumer_effects`, and only then advances the
cursor. So a crash:
- before the effect is recorded re-delivers the event and the handler runs
  again — handlers must be idempotent in what they do outside the database;
- after the effect is recorded but before the cursor moved re-delivers the
  event and the handler is NOT run again: the effects table answers for it.

Delivery is at-least-once to the handler and never skips an event. Cursors only
move forward (`MAX`), so an out-of-date advance cannot rewind one.

A handler that cannot handle an event yet raises `Hold` (P14, p14-design-gate
§11): the batch stops there, nothing is recorded and the cursor stays, so the
event is delivered again on a later pass and nothing after it overtakes it.
"""

from ...core.domain import events as ev
from . import outbox


class Hold(Exception):
    """Stop this batch at this event; deliver it again later."""


def cursor(conn, name):
    r = conn.execute('SELECT last_seq FROM consumer_cursors WHERE name = ?', (name,)).fetchone()
    return r[0] if r else 0


def _record_effect(tx, *, name, seq, result):
    tx.execute('INSERT OR IGNORE INTO consumer_effects (consumer, event_seq, result, at) '
               'VALUES (?, ?, ?, ?)', (name, seq, result, tx.now))


def _advance(tx, *, name, seq):
    tx.execute('INSERT INTO consumer_cursors (name, last_seq, updated_at) VALUES (?, ?, ?) '
               'ON CONFLICT (name) DO UPDATE SET '
               'last_seq = MAX(last_seq, excluded.last_seq), updated_at = excluded.updated_at',
               (name, seq, tx.now))


def deliver(db, name, handler, *, limit=100):
    """Deliver the next batch to *handler(event) -> str*; returns how many
    events the cursor moved past."""
    with db.read() as conn:
        start = cursor(conn, name)
        rows = outbox.rows_after(conn, start, limit=limit)
        done = {r[0] for r in conn.execute(
            'SELECT event_seq FROM consumer_effects WHERE consumer = ? AND event_seq > ?',
            (name, start))}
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
