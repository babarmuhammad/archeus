"""The READ slash commands over a real Core (P28 S2, T-153 spec sections 3.1, 5 and
the P3 rule): each implemented command answers from an existing query, writes no
domain row, and never reaches the intent worker. Unimplemented READ rows stay
refused with their reason."""

import sqlite3
import time

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.application import slash, slash_read
from archeus.core.domain import ids
from archeus.harnesses.fake import FakeHarness
from archeus.infra.db import connection
from archeus.node.local import LocalNode
from v1.judge.http import TempCore

IMPLEMENTED = ('projects', 'ideas', 'digest', 'plan')


@pytest.fixture
def core(archeus_home):
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()])).start()
    yield tc
    tc.stop(kill=True)
    LocalNode.clear_estop()


def _post(tc, text):
    return tc.http('POST', '/v1/conversations/primary/messages',
                   body={'text': text, 'idempotency_key': ids.new_ulid()})


def _rows(tc):
    """Every table's row count, read straight from the database file."""
    db = sqlite3.connect(connection.db_path(tc.home))
    try:
        names = [r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {n: db.execute('SELECT COUNT(*) FROM "%s"' % n).fetchone()[0] for n in names}
    finally:
        db.close()


def _settled(tc, quiet=3, timeout=30):
    """Rows once the mission's own planning has stopped writing (it runs in the
    background after the create), so a snapshot counts only what the READ wrote."""
    deadline, last, stable = time.monotonic() + timeout, None, 0
    while stable < quiet:
        assert time.monotonic() < deadline, 'background work never settled'
        time.sleep(0.5)
        now = _rows(tc)
        stable = stable + 1 if now == last else 0
        last = now
    return last


def _messages(tc):
    return tc.http('GET', '/v1/conversations/primary/messages').json()['messages']


def _mission(tc):
    r = tc.http('POST', '/v1/missions', body={
        'title': 'Read me', 'objective': 'a mission for the plan command',
        'idempotency_key': ids.new_ulid()})
    assert r.status == 200, r.body
    return r.json()['id']


def test_no_implemented_read_command_writes_a_row(core):
    # mutant 4: a READ command that records anything (a message, an idea, an event,
    # a conversation) changes a row count. The idempotency key table is written by the
    # route for every keyed POST, READ included; that is the route's bookkeeping, and
    # it is pinned as an owner item below, not hidden here.
    mission = _mission(core)
    before = _settled(core)
    for text in ('/projects', '/ideas', '/digest', '/plan %s' % mission):
        assert _post(core, text).status == 200, text
    after = _settled(core)
    changed = {t: (before[t], after[t]) for t in before
               if t != 'idempotency_keys' and before[t] != after[t]}
    assert changed == {}


@pytest.mark.xfail(strict=True, reason='OWNER: every keyed POST writes an idempotency_keys '
                   'row, READ included; a READ-only route with no key row needs routes.py')
def test_a_read_command_writes_no_idempotency_row(core):
    mission = _mission(core)
    before = _rows(core)['idempotency_keys']
    _post(core, '/plan %s' % mission)
    assert _rows(core)['idempotency_keys'] == before


def test_each_implemented_read_command_answers_with_a_read_result(core):
    mission = _mission(core)
    for text, name in (('/projects', 'projects'), ('/ideas', 'ideas'), ('/digest', 'digest'),
                       ('/plan %s' % mission, 'plan')):
        r = _post(core, text)
        assert r.status == 200, r.body
        assert r.json()['kind'] == 'read' and r.json()['command'] == name


def test_a_read_command_is_not_stored_and_never_reaches_the_intent_worker(core):
    assert _post(core, '/projects').status == 200
    assert _messages(core) == []


def test_a_read_command_with_a_missing_argument_is_refused_and_nothing_is_sent(core):
    r = _post(core, '/plan')
    assert r.status == 400 and r.json()['detail']['why'] == '/plan needs a mission id. Nothing sent.'
    assert _messages(core) == []


def test_an_unimplemented_read_row_is_still_refused_with_its_reason(core):
    r = _post(core, '/status')
    assert r.status == 400
    assert r.json()['detail']['why'] == '/status waits for P28-S2. Nothing sent.'
    assert _messages(core) == []


def test_the_catalogue_class_is_the_handler_class_and_the_handlers_are_the_available_rows(core):
    # mutant 14
    available = {r.name: r for r in slash.ROWS if r.available}
    assert set(available) == set(IMPLEMENTED) == set(slash_read.HANDLERS)
    for name, row in available.items():
        assert slash_read.HANDLERS[name][0] == row.cls == 'READ', name


def test_plain_text_and_double_slash_behave_as_before(core):
    r = _post(core, '//projects')
    assert r.status == 200 and r.json()['message_id']
    assert [m['text'] for m in _messages(core) if m['author'] == 'user'] == ['/projects']
    r = _post(core, 'projects')
    assert r.status == 200 and r.json()['message_id']
