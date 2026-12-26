"""An event payload is stored in one canonical byte order (writer.py:264 sort_keys)."""

import json

import pytest

from archeus.core.domain import ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from archeus.infra.eventlog import outbox

ACTOR = Ref('user_device', ids.new_id('principal'))

#: entity kind -> a registered event type whose subject kind matches, for the
#: writer's event audit (see `_note`)
_SEED_EVENT = {'mission': 'mission.updated', 'project': 'project.created',
               'account': 'account.registered'}

#: the shape `calls._add` returns (`core/calls.py:166-176`, whose key order
#: comes from a `set`) and that a `call.finished` payload carries to writer.py:264
USAGE = {'tokens_in': 11, 'tokens_out': 7, 'cost_millis': 900, 'harness': 'fake',
         'model': 'm', 'attempt': 1, 'cache_read': 0, 'cache_write': 0,
         'reasoning': 3, 'total': 21}


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def _note(tx, kind, entity_id):
    """The writer's one-law audit (writer.py:441-443): a transaction that mutates
    must record an event. The seed helper records one registered, subject-matching
    event per transaction, exactly as tests/v1/unit/test_gaps_core_application_
    grammar.py appends its `mission.updated` next to its seed rows."""
    tx.append(new_event(_SEED_EVENT[kind], Ref(kind, entity_id),
                        ACTOR, payload={}, workspace=ids.GLOBAL_WORKSPACE))


def _append(db, payload, *, cause_chain=()):
    """Append one event through the real writer as `_note` does — `db.writer.
    execute(fn)` with `tx.append(new_event(…))`, the registered type from
    `_SEED_EVENT` and a subject kind that matches it. Returns the event id."""
    eid = ids.new_ulid()

    def run(tx, **_):
        tx.append(new_event(_SEED_EVENT['mission'], Ref('mission', ids.new_id('mission')),
                            ACTOR, payload=payload, cause_chain=cause_chain,
                            workspace=ids.GLOBAL_WORKSPACE, id=eid))
        return {'id': eid}
    return db.writer.execute(run, {})['id']


def _column(db, name, event_id):
    """One stored column of one event row, read back through a snapshot."""
    with db.read() as r:
        rec = r.execute('SELECT %s FROM events WHERE id = ?' % name, (event_id,)).fetchone()
    return rec[name]



def test_the_same_usage_figure_written_in_two_orders_is_the_same_bytes(db):
    """writer.py:264 (the payload dump): the trigger's shape without depending on
    a seed — one ten-key usage mapping appended twice, the second time built with
    the keys inserted in reverse order. The log is append-only: identical facts
    may not become two byte strings because a caller built its dict differently."""
    reversed_usage = {k: USAGE[k] for k in reversed(list(USAGE))}
    assert reversed_usage == USAGE                      
    first = _append(db, dict(USAGE))
    second = _append(db, reversed_usage)
    a, b = _column(db, 'payload', first), _column(db, 'payload', second)
    assert a == b, 'the same usage stored two byte strings: %r vs %r' % (a, b)


def test_a_payload_is_stored_in_canonical_key_order_whatever_the_caller_did(db):
    """writer.py:264 against rows.py:114: the stored payload equals the canonical
    dump byte for byte, outer keys included — the parity the entity side already
    keeps and the durable record was owed."""
    payload = {'z': 1, 'a': 2, 'm': {'y': 3, 'b': 4}}
    eid = _append(db, payload)
    assert _column(db, 'payload', eid) == json.dumps(payload, sort_keys=True,
                                                     allow_nan=False)




def test_a_cause_chain_keeps_its_order(db):
    """writer.py:263 stays: `cause_chain` is a sequence and its order is load-
    bearing (which came first). The new keyword must not reach the column two
    lines above the payload. Green before and after — this is the probe that
    keeps the fix one keyword wide."""
    id_a, id_b = ids.new_ulid(), ids.new_ulid()
    eid = _append(db, {}, cause_chain=(id_b, id_a))     # deliberately not sorted
    assert _column(db, 'cause_chain', eid) == json.dumps([id_b, id_a])


def test_a_list_inside_a_payload_keeps_its_order(db):
    """writer.py:264: `sort_keys=True` sorts object keys at every depth and never
    touches an array. The outer keys are inserted in already-sorted order (green
    today too), so the exact bytes below are the order the caller gave both lists
    — the proof that canonicalising the keys does not canonicalise the sequences."""
    payload = {'already': 'sorted', 'ids': [2, 1], 'steps': ['b', 'a']}
    eid = _append(db, payload)
    assert _column(db, 'payload', eid) == json.dumps(
        {'already': 'sorted', 'ids': [2, 1], 'steps': ['b', 'a']}, allow_nan=False)


def test_a_nan_is_still_refused(db):
    """writer.py:264 keeps `allow_nan=False`: a non-finite figure in a payload is
    a ValueError at the writer, not a NaN token in the durable log (the rule
    tests/test_r52_nan_writers_1.py holds for the other writers)."""
    for bad in (float('nan'), float('inf')):
        with pytest.raises(ValueError):
            _append(db, {'figure': bad})


def test_the_event_still_decodes_to_the_same_dict(db):
    """the fix is about bytes, not meaning: the dict `outbox.decode` reads back
    (the eventlog's own path) equals the dict written — dict equality ignores
    order, so this stays green on either side of the keyword."""
    payload = {'z': 1, 'a': {'y': 2, 'b': [3, 1]}, 'list': ['b', 'a'], 'n': None}
    eid = _append(db, payload)
    with db.read() as r:
        rec = r.execute('SELECT * FROM events WHERE id = ?', (eid,)).fetchone()
    assert outbox.decode(rec).payload == payload
