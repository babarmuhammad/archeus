"""T-9478 F1 (CRITICAL): `attention._no_resource` parsed the route row's
`body` with a bare `json.loads` (slice archeus/core/application/attention.py:26-40),
so ONE unreadable `route_decisions` body killed the whole "Needs you" read
instead of showing nothing. The read is shared: the approval, account and card
items of the same strip are lost with it.

The handler has no guard: `attention_items` (archeus/api/routes.py:686-690)
calls `attention.attention(conn, now=..., homes=...)` and lets the
`JSONDecodeError` (a `ValueError`) travel out of the route. The repo already
decided this case: the sibling pin
tests/v1/unit/test_gaps_core_application_attention.py:415 corrupts the column
with a parseable `'null'` body and asserts the mission shows nothing; an
unreadable body must get the same fail-closed answer, per the convention of
archeus/infra/db/migrate.py:31 (an unreadable `body` is skipped, never fatal).

Rig copied from that sibling file (never imported): the real SQLite database
on the test's own ARCHEUS_HOME (autouse `archeus_home` from tests/v1/conftest.py),
rows written through the real writer, every instant fixed, homes faked through
the `Homes` seam, no process, no network, no sleep, nothing outside `tmp_path`.

Red before the fix (the three probes):
  * test_a_route_body_that_is_not_json_shows_nothing_and_keeps_the_read_alive
    — `json.decoder.JSONDecodeError` out of `attention.attention`
  * test_one_unreadable_route_body_does_not_hide_the_items_that_are_readable
    — same raise: the readable mission's item is lost with the read
  * test_a_route_body_that_parses_to_a_list_or_a_string_shows_nothing
    — `AttributeError: 'str' object has no attribute 'get'` at attention.py:38
      (the `'[]'` mission is falsy and already green; the `'"blocked"'` one is
      the live crash the `isinstance(value, dict)` guard closes)
Green both sides (the controls):
  * test_a_body_of_null_or_an_empty_object_shows_nothing_as_it_already_does
  * test_the_good_route_still_reaches_the_strip_after_the_fix
"""

import pytest

from archeus.core.application import attention
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.infra.db import Database

WS = ids.GLOBAL_WORKSPACE
ACTOR = Ref('user_device', ids.new_id('principal'))
#: every `since` and every `now` comes from here: the answers are the same on
#: any machine at any time
NOW = '2026-11-01T10:00:00.000Z'
#: an account home, screened through the fixture below rather than the OS, so
#: the same string behaves the same on the Linux container and on Windows
HOME = 'C:/T736/Work-Claude'


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def homes():
    """The registered-home set the screens use, built the way the sibling
    builds it: one home, no probing (`shorts` finds nothing)."""
    return Homes([HOME], [('fake', 'fake:' + HOME.lower(), HOME)], shorts=lambda _: None,
                 path_flavour='windows')


# ── the rows a phase would have written (the sibling's rig, copied) ─────────

def _tx(db, fn):
    """Run *fn* as one writer command. The writer refuses a mutation with no
    event, so each carries one about a row no test reads."""
    def run(tx, **_):
        fn(tx)
        tx.append(new_event('mission.updated', Ref('mission', ids.new_id('mission')),
                            ACTOR, payload={}, workspace=WS))
    return db.writer.execute(run, {})


def _insert(db, *new):
    return _tx(db, lambda tx: [tx.insert(r, actor=ACTOR) for r in new])


def _blocked_mission(db, *, held='EXECUTING'):
    """A BLOCKED mission with one BLOCKED task (the P10 shape: routing blocks
    the task and its mission)."""
    mid, pid, tid = ids.new_id('mission'), ids.new_id('plan'), ids.new_id('task')
    _insert(db, entities.Mission(id=mid, workspace_id=WS, title='M', objective='o',
                                 state='BLOCKED', held_from=held),
            entities.Plan(id=pid, mission_id=mid, plan_version=1, state='APPROVED'),
            entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t1', title='T',
                          kind='code_change', state='BLOCKED'))
    return mid, pid, tid


def _route(db, mid, tid, result, *, explanation='x', unblock_at=None):
    _insert(db, entities.RouteDecision(
        id=ids.new_id('route_decision'), subject=Ref('task', tid), result=result,
        task_id=tid, mission_id=mid, explanation=explanation, unblock_at=unblock_at,
        selected='fake' if result != 'blocked' else None))


def _corrupt(db, tid, body):
    """Put *body* (any text, JSON or not) into the task's route row, the way a
    half-finished write or a hand repair on the operations database would —
    the sibling's `'null'` corruption (:415) with the parseability removed."""
    _tx(db, lambda tx: tx.conn.execute(
        'UPDATE route_decisions SET body = ? WHERE task_id = ?', (body, tid)))


def _items(db, *, now=NOW, homes=None, **only):
    with db.read() as conn:
        out = attention.attention(conn, now=now, homes=homes)
    assert out['count'] == len(out['items'])
    return [i for i in out['items'] if all(i[k] == v for k, v in only.items())]


# ── the probes ───────────────────────────────────────────────────────────────

def test_a_route_body_that_is_not_json_shows_nothing_and_keeps_the_read_alive(db, homes):
    """THE probe (attention.py:36): a `body` that is not JSON must answer the
    same fail-closed nothing the `'null'` body already answers (the sibling pin
    at tests/v1/unit/test_gaps_core_application_attention.py:415), not raise.
    RED before the fix: JSONDecodeError travels out of `attention.attention`
    (and out of the handler, routes.py:686-690), so this assertion never runs.
    """
    mid, _, tid = _blocked_mission(db)
    _route(db, mid, tid, 'blocked', explanation='no eligible resource: acct LIMITED')
    _corrupt(db, tid, '{')
    assert _items(db, homes=homes, kind='mission') == []


def test_one_unreadable_route_body_does_not_hide_the_items_that_are_readable(db, homes):
    """The blast-radius probe that makes F1 CRITICAL: two blocked missions in
    one database, one with a good blocked route and one with a truncated body.
    The good item must survive; RED before the fix, where the raise from the
    bad row kills the whole read — "the read is shared: the approval, account
    and card items of the same strip are lost with it".
    """
    a, _, at = _blocked_mission(db)
    _route(db, a, at, 'blocked', explanation='no eligible resource',
           unblock_at='2999-01-01T15:00:00.000Z')
    b, _, bt = _blocked_mission(db)
    _route(db, b, bt, 'blocked')
    _corrupt(db, bt, '{"result": "blocked')
    assert [(i['ref']['id'], i['reason_code']) for i in _items(db, homes=homes,
                                                                kind='mission')] \
        == [(a, 'no_resource')]


def test_a_route_body_that_parses_to_a_list_or_a_string_shows_nothing(db, homes):
    """The second crash on the same line (attention.py:38): a body that parses
    but is not an object died at `route.get` with `AttributeError` — the `'[]'`
    half is falsy and already showed nothing; the `'"blocked"'` half is RED
    before the fix (`'str' object has no attribute 'get'`). A body that is not
    an object is not a route: both must show nothing.
    """
    m1, _, t1 = _blocked_mission(db)
    _route(db, m1, t1, 'blocked')
    _corrupt(db, t1, '[]')
    m2, _, t2 = _blocked_mission(db)
    _route(db, m2, t2, 'blocked')
    _corrupt(db, t2, '"blocked"')
    assert _items(db, homes=homes, kind='mission') == []


# ── the controls ─────────────────────────────────────────────────────────────

def test_a_body_of_null_or_an_empty_object_shows_nothing_as_it_already_does(db, homes):
    """GREEN control both sides (quote it green before the fix too): the exact
    `'null'` corruption of the sibling pin :415, an empty object, and a parsed
    body that is not a blocked route each answer `[]` — the fix does not start
    showing anything the old branch hid.
    """
    m1, _, t1 = _blocked_mission(db)
    _route(db, m1, t1, 'blocked')
    _corrupt(db, t1, 'null')
    m2, _, t2 = _blocked_mission(db)
    _route(db, m2, t2, 'blocked')
    _corrupt(db, t2, '{}')
    m3, _, t3 = _blocked_mission(db)
    _route(db, m3, t3, 'blocked')
    _corrupt(db, t3, '{"result": "selected"}')
    assert _items(db, homes=homes, kind='mission') == []


def test_the_good_route_still_reaches_the_strip_after_the_fix(db, homes):
    """GREEN control for the no-over-corruption worry: a poisoned OLDER row
    must not veto the NEWER readable one. After a `'{'` body exists for the
    task, a fresh blocked route (newer by `created_at, rowid`) is what the
    read answers — the older row is never even read — with the reason and
    instant test_H02 of tests/v1/integration/test_p21_health.py:68-77 pins.
    GREEN before the fix too: the unreadable older row plays no part here.
    """
    mid, _, tid = _blocked_mission(db)
    _route(db, mid, tid, 'blocked', explanation='no eligible resource: acct LIMITED')
    _corrupt(db, tid, '{')
    _route(db, mid, tid, 'blocked', explanation='no eligible resource: acct LIMITED until 15:00',
           unblock_at='2999-01-01T15:00:00.000Z')
    [m] = _items(db, homes=homes, kind='mission')
    assert (m['ref']['id'], m['state'], m['reason_code']) == (mid, 'BLOCKED', 'no_resource')
    assert m['reason'] == 'no eligible resource: acct LIMITED until 15:00'
    assert m['unblock_at'] == '2999-01-01T15:00:00.000Z'
