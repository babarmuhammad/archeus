"""fyq1532 (P24, Q265 option 1, Q140 b): gaps in the request hold gate of fyq1483. F1: the hold
map is rebuilt every pass, so a reused request number starts a new hold. F4: `due` is per
request, so a later request is not due because an earlier one is. F2: on an unreadable stream a
due request is refused and the execution is halted with a reason naming the stream. F3: a request
denied before its tool line is read closes that call when the line is read.
Reuses the fake clock, node and manager of test_fyq1483_request_hold."""

import os

from archeus.core.execution import manager as M
from test_fyq1483_request_hold import (  # noqa: F401  (autouse fixtures come with the import)
    REQ, _Node, _exe_state, _home, _manager, _pstate, _write_stream, clock)


def _decide(m, decision):
    """Record every Core command; the hook judgement answers *decision*."""
    def do(command, **kw):
        m.calls.append((command, kw))
        return {'decision': decision, 'reason': 'test'} if command is M.X.serve_hook \
            else {'decision': 'allow', 'reason': ''}
    m._do = do
    return m


def _stop_calls(m):
    return [kw for command, kw in m.calls if command is M.X.stop]


def test_a_reused_request_number_after_an_empty_pass_is_held_again(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 30000)   # a backlog that stays unread
    node = _Node(pending=[(5, REQ)])
    m = _decide(_manager(node), 'allow')
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is False                       # pass 1: held, not due
    node.pending = []
    clock[0] += 0.5
    assert m._hooks(e, p, False) is False                       # pass 2: nothing pending
    node.pending = [(5, REQ)]                                   # pass 3: number 5 reused
    clock[0] += 10.0
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is False and node.responses == [], \
        'a reused number was answered before its own hold'
    clock[0] += 2.0
    assert m._hooks(e, p, False) is True and node.responses == [(5, 'allow')]


def test_a_request_that_gets_no_answer_does_not_make_a_later_request_due(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 30000)
    node = _Node(pending=[(1, REQ)])                            # respond writes nothing
    m = _decide(_manager(node), 'allow')
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is False                       # request 1 is stamped, not due
    clock[0] += 2.5
    m._hooks(e, p, False)                                       # request 1 is due and answered
    assert (1, 'allow') in node.responses
    node.pending = [(1, REQ), (2, dict(REQ, nonce='n2'))]       # request 2 arrives now
    m._tail_budget(e, p)
    m._hooks(e, p, False)
    assert 2 not in [seq for seq, _ in node.responses], \
        'request 2 was answered on the hold of request 1'


def test_an_unreadable_stream_refuses_a_due_request_and_halts_the_execution(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 5)
    node = _Node(pending=[(1, REQ)])
    m = _decide(_manager(node), 'allow')
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)

    def unreadable(handle, offset=0):
        raise OSError('disk gone')
    p['adapter'].inspect = unreadable
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is False and node.responses == []   # not due yet
    clock[0] += 2.5
    m._tail_budget(e, p)
    m._hooks(e, p, False)
    assert node.responses == [], 'refused before the 10 s grace (Q317, fyq1584)'
    clock[0] += 8.0
    m._tail_budget(e, p)
    m._hooks(e, p, False)
    assert node.responses == [(1, 'deny')]
    stops = _stop_calls(m)
    assert len(stops) == 1, 'the execution was not halted once'
    assert 'unreadable' in stops[0]['reason'] and 'OSError' in stops[0]['reason']
    assert 'disk gone' not in stops[0]['reason'], 'the OSError text reached the halt reason (F-E)'


def test_a_request_denied_before_its_tool_line_closes_the_call_when_the_line_is_read(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    stream = os.path.join(exec_dir, 'stream.jsonl')
    _write_stream(stream, 3)
    req = dict(REQ, tool_use_id='toolu_1')
    node = _Node(pending=[(1, req)])
    m = _decide(_manager(node), 'deny')
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    m._tail_budget(e, p)
    assert m._hooks(e, p, False) is True and node.responses == [(1, 'deny')]
    with open(stream, 'a', encoding='utf-8', newline='\n') as f:
        f.write('{"type":"tool","id":"toolu_1","name":"Read","input":{"file_path":"notes.txt"}}\n')
    m._tail_budget(e, p)
    assert not p.get('tools_open'), 'the denied call stayed open for OPEN_CALL_HOLD_S'
