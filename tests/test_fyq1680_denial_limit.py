"""fyq1680: an execution policy keeps denying is paused for its owner, instead of spending its
budget looking for a way around the rules. 3 denials in a row (an allow ends the run) or 20 in
one execution: the mission pauses, the execution halts, Attention says why."""

import pytest

from archeus.core.application import attention, executions as X
from archeus.core.domain import entities
from archeus.infra.db import Database
from archeus.node.local import LocalNode
from v1.conftest import archeus_home  # noqa: F401  (the fixtures of the V1 rig)
from v1.integration.conftest import db  # noqa: F401
from v1.integration.test_execution import DONE, TOOL, Rig, _running, _serve, task

FETCH = ('WebFetch', {'url': 'https://example.org/x'})
READ = ('Read', {'file_path': 'a.txt'})
TOKEN = 'hook_' + 'x' * 43


@pytest.fixture
def x(db):  # noqa: F811
    rig = Rig(db)
    yield rig
    rig.cleanup()
    LocalNode.clear_estop()


def _live(x):
    """A running execution of a mission that may not use the web."""
    x.scenarios['t1'] = [{'emit': {'type': 'working'}}, {'sleep': 30}]
    x.rule('USER', 'web', 'DENY')
    mid = x.ready(task('t1', 'write_repo', 'read'))
    e = _running(x, mid)
    _token(x, e.id)
    return mid, e.id


def _token(x, eid):
    def known(tx, actor):
        tx.update(entities.Execution, eid, {'hook_token_hash': X.token_hash(TOKEN)}, actor=actor)
        X._event(tx, 'execution.hook', X.lifecycle.load(tx, entities.Execution, eid).entity,
                 actor, {'seq': 0, 'decision': 'test', 'reason': ''})
    x.do(known)


def _ask(x, eid, call):
    e = x.state(eid)
    return _serve(x, e, {'token': TOKEN, 'tool': call[0], 'input': call[1],
                         'seq': e.hook_seq + 1})


def _asks(x, eid, calls):
    return [_ask(x, eid, c)['decision'] for c in calls]


def _items(x):
    with x.db.read() as r:
        return [i for i in attention.attention(r)['items'] if i['reason_code'] == 'denial_limit']


def test_the_third_denial_in_a_row_pauses_the_mission_and_reaches_attention(x):
    mid, eid = _live(x)
    assert _asks(x, eid, [FETCH, FETCH]) == ['deny', 'deny']
    assert _items(x) == []
    out = _ask(x, eid, FETCH)
    assert out['decision'] == 'halt'
    assert (x.state(eid).state, x.m(mid).state) == ('PAUSING', 'PAUSED')
    (item,) = _items(x)
    assert (item['kind'], item['ref']) == ('mission', {'kind': 'mission', 'id': mid})
    for said in (out['reason'], item['reason']):
        assert '3 tool calls refused' in said and '(web)' in said and 'DENY' in said
    assert 'example.org/x' not in item['reason']          # the chip's label, never raw input


def test_an_allowed_call_ends_the_run(x):
    mid, eid = _live(x)
    assert _asks(x, eid, [FETCH, FETCH, READ, FETCH, FETCH]) == [
        'deny', 'deny', 'allow', 'deny', 'deny']
    assert x.m(mid).state == 'EXECUTING'
    assert _asks(x, eid, [FETCH]) == ['halt']


def test_the_twentieth_denial_of_an_execution_stops_it(x):
    mid, eid = _live(x)
    for _ in range(9):
        assert _asks(x, eid, [FETCH, FETCH, READ]) == ['deny', 'deny', 'allow']
    assert _asks(x, eid, [FETCH]) == ['deny']
    out = _ask(x, eid, FETCH)
    assert out['decision'] == 'halt' and '20 tool calls refused' in out['reason']
    assert x.m(mid).state == 'PAUSED'


def test_a_denial_that_delivers_an_owner_message_is_not_counted(x):
    mid, eid = _live(x)
    _asks(x, eid, [FETCH, FETCH])
    x.do(X.hold_text, execution_id=eid, text='look at the other file')
    out = _ask(x, eid, FETCH)
    assert out['decision'] == 'deny' and 'owner sent a message' in out['reason']
    assert x.m(mid).state == 'EXECUTING'
    assert _asks(x, eid, [FETCH]) == ['halt']             # nor does it end the run


def test_a_restarted_core_keeps_the_count(x):
    mid, eid = _live(x)
    _asks(x, eid, [FETCH, FETCH])
    old = x.db
    old.close()                         # nothing of the count is left in this process
    x.db = x.manager.db = Database.open()
    try:
        assert _asks(x, eid, [FETCH]) == ['halt']
    finally:
        x.cleanup()
        x.db.close()


def test_after_a_resume_the_count_starts_again(x):
    mid, eid = _live(x)
    _asks(x, eid, [FETCH, FETCH, FETCH])
    x.do(X.record_end, execution_id=eid, exit_code=0, halted=True)
    assert x.state(eid).state == 'PAUSED' and len(_items(x)) == 1
    x.do(x.missions.resume, who=x.user, mission_id=mid)
    assert _items(x) == []
    x.do(x.missions.pause, who=x.user, mission_id=mid)     # the owner's own pause is not ours
    assert _items(x) == []
    x.do(x.missions.resume, who=x.user, mission_id=mid)

    def again(tx, actor):
        X._fire(tx, eid, 'resume', actor, 'test')
    x.do(again)
    _token(x, eid)
    assert _asks(x, eid, [FETCH, FETCH]) == ['deny', 'deny']
    assert _asks(x, eid, [FETCH]) == ['halt']


def test_the_agents_own_hook_is_halted_and_a_resume_continues_it(x, monkeypatch):
    # the whole path: the agent, its hook, the mailbox, the manager. A scripted agent cannot
    # adapt to a `deny`, so the limit is lowered to the first one
    monkeypatch.setattr(X, 'DENIALS_IN_A_ROW', 1, raising=False)
    x.scenarios['t1'] = [TOOL(*FETCH), DONE]
    rule = x.rule('USER', 'web', 'DENY')
    mid = x.ready(task('t1', 'write_repo', 'read'))
    # not _running: the first call halts it, which can happen between two looks at RUNNING
    eid = x.drive(mid, lambda: x.exe(mission_id=mid)).id
    x.drive(mid, lambda: x.state(eid).state == 'PAUSED')
    assert x.m(mid).state == 'PAUSED' and len(_items(x)) == 1
    x.do(x.authz.retire_rule, who=x.user, rule_id=rule['id'])   # the owner changes the rule
    x.do(x.missions.resume, who=x.user, mission_id=mid)
    # the retried call is judged afresh: outside the task's contract, so it now asks
    x.drive(mid, lambda: x.state(eid).state == 'AWAITING_APPROVAL')
    assert x.state(eid).process_seq == 2 and _items(x) == []
