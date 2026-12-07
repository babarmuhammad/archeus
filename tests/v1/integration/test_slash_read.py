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

IMPLEMENTED = ('status', 'projects', 'missions', 'needs', 'ideas', 'digest', 'plan', 'why',
               'search', 'usage')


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
    for text in ('/projects', '/ideas', '/digest', '/plan %s' % mission, '/status',
                 '/missions', '/needs', '/search Read'):
        assert _post(core, text).status == 200, text
    after = _settled(core)
    changed = {t: (before[t], after[t]) for t in before
               if t != 'idempotency_keys' and before[t] != after[t]}
    assert changed == {}


def test_a_read_command_changes_no_table_but_the_idempotency_key_table(core):
    # the keyed POST records its key (request bookkeeping, not a domain write); nothing else
    mission = _mission(core)
    before = _settled(core)
    _post(core, '/plan %s' % mission)
    after = _settled(core)
    assert {t for t in before if t != 'idempotency_keys' and before[t] != after[t]} == set()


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
    before = _settled(core)
    for text, why in (('/plan', '/plan needs a mission id. Nothing sent.'),
                      ('/why', '/why needs a decision id. Nothing sent.'),
                      ('/search   ', '/search needs 1 to 200 characters. Nothing sent.'),
                      ('/search ' + 'x' * 201, '/search needs 1 to 200 characters. Nothing sent.')):
        r = _post(core, text)
        assert r.status == 400 and r.json()['detail']['why'] == why, text
    assert _messages(core) == []
    assert _settled(core) == before


def test_usage_answers_as_a_read_and_stores_no_message(core):
    r = _post(core, '/usage')
    assert r.status == 200
    assert r.json()['kind'] == 'read' and r.json()['command'] == 'usage'
    assert _messages(core) == []


def _get(tc, path):
    r = tc.http('GET', path)
    return r.status, r.json()


def test_each_read_command_answers_the_body_its_get_route_answers(core):
    mission, decision = _mission(core), ids.new_ulid()
    _settled(core)
    pairs = (('/status', '/v1/status'), ('/projects', '/v1/projects'),
             ('/missions', '/v1/missions'), ('/needs', '/v1/approvals'),
             ('/ideas', '/v1/ideas'), ('/digest', '/v1/digest'),
             ('/plan %s' % mission, '/v1/missions/%s/plan' % mission),
             ('/search Read', '/v1/search?q=Read'),
             ('/why %s' % decision, '/v1/route-decisions/%s' % decision))
    for text, path in pairs:
        chat = _post(core, text)
        got = _get(core, path)
        if got[0] == 200:
            assert chat.status == 200, (text, chat.body)
            assert chat.json()['result'] == got[1], text
            assert chat.json()['command'] == text.split()[0][1:]
        else:
            assert (chat.status, chat.json()['detail']) == (got[0], got[1]['detail']), text


def test_a_read_command_scrubs_its_answer_under_the_registry_homes(core, monkeypatch):
    # mutant "chat path passes no homes": the answer must carry the scrubbed title, as the GET does
    import json
    from archeus.core.application import resources
    from archeus.core.homes import Homes
    secret = 'C:/fixture/secret-home'
    monkeypatch.setattr(resources, 'homes', lambda conn, registry, callers: (
        Homes(registered_homes=[secret]) if registry is not None else Homes()))
    r = core.http('POST', '/v1/missions', body={
        'title': 'Notes in %s/notes' % secret, 'objective': 'a mission for the search',
        'idempotency_key': ids.new_ulid()})
    assert r.status == 200, r.body
    _settled(core)
    chat, got = _post(core, '/search notes'), _get(core, '/v1/search?q=notes')
    assert chat.status == 200 and got[0] == 200
    assert chat.json()['result'] == got[1]
    assert secret not in json.dumps(chat.json()) and got[1]['missions']


def test_a_read_answer_validates_against_the_read_answer_schema(core):
    from archeus.api import schemas
    mission = _mission(core)
    for text in ('/projects', '/plan %s' % mission, '/status', '/search Read'):
        schemas.validate(_post(core, text).json(), {'ref': 'ReadAnswer'})


def test_the_catalogue_class_is_the_handler_class_and_the_handlers_are_the_available_rows(core):
    # mutant 14
    available = {r.name: r for r in slash.ROWS if r.available and r.cls == 'READ'}
    assert set(available) == set(IMPLEMENTED) == set(slash_read.HANDLERS)
    for name, row in available.items():
        assert slash_read.HANDLERS[name][0] == row.cls == 'READ', name
    assert {r.name for r in slash.ROWS if r.available and r.cls != 'READ'} == {
        'stop', 'pause', 'resume', 'cancel', 'idea', 'mission', 'remember', 'start'}


def test_plain_text_and_double_slash_behave_as_before(core):
    r = _post(core, '//projects')
    assert r.status == 200 and r.json()['message_id']
    assert [m['text'] for m in _messages(core) if m['author'] == 'user'] == ['/projects']
    r = _post(core, 'projects')
    assert r.status == 200 and r.json()['message_id']


def test_fyq1078_a_read_command_checks_its_conversation_and_reply_like_a_plain_turn(core):
    r = core.http('POST', '/v1/conversations/conversation_nope/messages',
                  body={'text': '/status', 'idempotency_key': ids.new_ulid()})
    assert r.status == 404, r.status


@pytest.mark.xfail(strict=True, reason='OWNER: fyq1096 F1 - a READ command no longer checks in_reply_to, '
                   'so a bogus reply id is answered (no existence oracle). Recommend: keep it so; '
                   'restore the refusal only with a read-only conversation lookup')
def test_fyq1096_f1_a_read_command_still_refuses_a_bogus_reply_id(core):
    r = core.http('POST', '/v1/conversations/primary/messages',
                  body={'text': '/status', 'in_reply_to': 'message_bogus',
                        'idempotency_key': ids.new_ulid()})
    assert r.status == 400, r.status
