"""fyq1584 (Q317, T-2771 F-B/F-C/F-E/F-G).

F-B (Q317): an unreadable stream refuses and halts only after a grace of UNREADABLE_GRACE_S
(10 s) of continuous unreadable passes, not after the request's own TOOL_HOLD_S (2 s). A readable
pass restarts the grace.
F-E: the agent-visible deny text and the halt reason carry the error kind and errno, never the
path an OSError string names.
F-G: `_isolation_record` is not read on a pass where every pending request is still held.
F-C: a parked denial older than OPEN_CALL_HOLD_S no longer swallows a later identical tool line.

Reuses the fake clock, node and manager of test_fyq1483_request_hold."""

import os

from archeus.core.execution import manager as M
from test_fyq1483_request_hold import (  # noqa: F401  (autouse fixtures come with the import)
    REQ, _Node, _exe_state, _home, _manager, _pstate, _write_stream, clock)


def _decide(m, decision):
    def do(command, **kw):
        m.calls.append((command, kw))
        return {'decision': decision, 'reason': 'test'} if command is M.X.serve_hook \
            else {'decision': 'allow', 'reason': ''}
    m._do = do
    return m


def _stop_calls(m):
    return [kw for command, kw in m.calls if command is M.X.stop]


PATH = 'C:/archeus-runtime/exec-secret-path/stream.jsonl'


def test_an_unreadable_stream_holds_a_due_request_for_the_grace(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 5)
    node = _Node(pending=[(1, REQ)])
    m = _decide(_manager(node), 'allow')
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)

    def unreadable(handle, offset=0):
        raise OSError(2, 'No such file', PATH)
    p['adapter'].inspect = unreadable
    m._tail_budget(e, p)                                  # unreadable since t0
    clock[0] += 2.5                                       # the request's own hold has passed
    m._tail_budget(e, p)
    m._hooks(e, p, False)
    assert node.responses == [] and _stop_calls(m) == [], 'refused before the grace'
    clock[0] += 7.4                                       # 9.9 s unreadable
    m._tail_budget(e, p)
    m._hooks(e, p, False)
    assert node.responses == [] and _stop_calls(m) == [], 'refused before 10 s'
    clock[0] += 0.6                                       # 10.5 s unreadable
    m._tail_budget(e, p)
    m._hooks(e, p, False)
    assert node.responses == [(1, 'deny')]
    assert len(_stop_calls(m)) == 1


def test_a_readable_pass_restarts_the_unreadable_grace(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    stream = os.path.join(exec_dir, 'stream.jsonl')
    _write_stream(stream, 5)
    node = _Node(pending=[(1, REQ)])
    m = _decide(_manager(node), 'allow')
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    real = p['adapter'].inspect

    def unreadable(handle, offset=0):
        raise OSError(2, 'No such file', PATH)
    p['adapter'].inspect = unreadable
    m._tail_budget(e, p)
    clock[0] += 8.0
    p['adapter'].inspect = real                           # one readable pass
    m._tail_budget(e, p)
    p['adapter'].inspect = unreadable
    clock[0] += 3.0                                       # 3 s after the readable pass
    m._tail_budget(e, p)
    m._hooks(e, p, False)
    assert node.responses == [] and _stop_calls(m) == [], 'the grace was not restarted'


def test_the_deny_text_and_halt_reason_name_the_error_kind_not_the_path(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 5)
    node = _Node(pending=[(1, REQ)])
    m = _decide(_manager(node), 'allow')
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)

    def unreadable(handle, offset=0):
        raise OSError(2, 'No such file', PATH)
    p['adapter'].inspect = unreadable
    m._tail_budget(e, p)
    responded = []
    node.respond = lambda execution_id, seq, req, decision, reason: responded.append(reason)
    m._hooks(e, p, False)                                 # stamps the request's first-seen time
    clock[0] += 11.0
    m._tail_budget(e, p)
    m._hooks(e, p, False)
    stop = _stop_calls(m)
    assert responded and PATH not in responded[0] and 'errno 2' in responded[0]
    assert stop and PATH not in stop[0]['reason'] and 'errno 2' in stop[0]['reason']


def test_the_isolation_record_is_not_read_when_every_request_is_held(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 30000)   # a backlog that stays unread
    node = _Node(pending=[(1, REQ), (2, dict(REQ, nonce='n2'))])
    m = _decide(_manager(node), 'allow')
    reads = []
    real = m._isolation_record

    def counting(execution_id):
        reads.append(execution_id)
        return real(execution_id)
    m._isolation_record = counting
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is False and node.responses == []
    assert reads == [], 'the isolation record was read with no request due'


def test_a_parked_denial_older_than_the_bound_does_not_swallow_a_later_line():
    p = {'denied': [dict(tool='Read', input={'file_path': 'x'}, parked_at=-3700.0)]}   # > 3600 s
    ExecutionManagerCls = M.ExecutionManager
    ExecutionManagerCls._open_call(p, {'id': 'c2', 'name': 'Read', 'input': {'file_path': 'x'}}, 0.0)
    assert 'c2' in p.get('tools_open', set()), 'a stale parked denial swallowed the open call'


def test_a_fresh_parked_denial_still_closes_its_line():
    p = {'denied': [dict(tool='Read', input={'file_path': 'x'}, parked_at=0.0)]}
    M.ExecutionManager._open_call(p, {'id': 'c2', 'name': 'Read', 'input': {'file_path': 'x'}}, 0.0)
    assert 'c2' not in p.get('tools_open', set()) and p['denied'] == []
