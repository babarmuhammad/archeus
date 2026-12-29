"""fyq1536 (P24, Qwen T-2758 F3): the idle clock holds while the stream cannot be read, and
fyq1532 halts only when a request is due. A live process whose stream stays unreadable with no
request pending was watched forever. Once the stream has been unreadable for IDLE_OUTPUT_S the
execution is stopped as stream_unreadable; a readable pass in between starts the bound again."""

import os
from types import SimpleNamespace

from archeus.core.execution import manager as M
from test_fyq1483_request_hold import (  # noqa: F401  (autouse fixtures come with the import)
    _Node, _exe_state, _home, _manager, _pstate, _write_stream, clock)


def _setup(tmp_path):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 5)
    node = _Node(pending=[])
    node.precompacted = lambda execution_id: False
    m = _manager(node)
    m._do = lambda command, **kw: m.calls.append((command, kw)) or {}
    m._control = lambda e, mm, p, disarmed: False
    m._reload = lambda e: e
    e, p = _exe_state(str(tmp_path / 'work')), _pstate(exec_dir)
    p['tools_ready'] = True
    p['adapter'].status = lambda handle: SimpleNamespace(state='running', exit_code=None)
    readable = p['adapter'].inspect
    state = {'readable': False}

    def inspect(handle, offset=0):
        if not state['readable']:
            raise OSError('disk gone')
        return readable(handle, offset)
    p['adapter'].inspect = inspect
    m._procs[e.id] = p
    return m, e, state


def _stops(m):
    return [kw for command, kw in m.calls if command is M.X.stop]


def test_a_stream_unreadable_for_the_idle_limit_stops_the_execution(tmp_path, clock):
    m, e, _ = _setup(tmp_path)
    m._watch(e, None, False)
    clock[0] += M.IDLE_OUTPUT_S + 1
    m._watch(e, None, False)
    stops = _stops(m)
    assert len(stops) == 1, 'an unreadable stream with nothing pending was watched forever'
    assert stops[0]['stop_reason'] == 'stream_unreadable'
    assert 'OSError' in stops[0]['reason'] and 'disk gone' not in stops[0]['reason'], \
        'the OSError text reached the stop reason (fyq1584 F-E)'


def test_a_readable_pass_starts_the_bound_again(tmp_path, clock):
    m, e, state = _setup(tmp_path)
    m._watch(e, None, False)
    clock[0] += M.IDLE_OUTPUT_S - 100
    state['readable'] = True
    m._watch(e, None, False)
    state['readable'] = False
    clock[0] += 200
    m._watch(e, None, False)
    assert _stops(m) == []


def test_the_bound_stops_once_over_many_passes(tmp_path, clock):
    m, e, _ = _setup(tmp_path)
    for _ in range(4):
        m._watch(e, None, False)
        clock[0] += M.IDLE_OUTPUT_S
    assert [kw['stop_reason'] for kw in _stops(m)] == ['stream_unreadable']


def test_a_halt_whose_stop_failed_is_sent_again_on_the_next_pass(tmp_path, clock):
    # Codex delta51 #1: the latch was set before the stop, so a failed stop was never retried
    m, e, _ = _setup(tmp_path)
    tries = []

    def do(command, **kw):
        if command is M.X.stop:
            tries.append(kw['stop_reason'])
            if len(tries) == 1:
                raise RuntimeError('writer busy')
        return {}
    m._do = do
    m._watch(e, None, False)
    clock[0] += M.IDLE_OUTPUT_S + 1
    try:
        m._watch(e, None, False)
    except RuntimeError:
        pass
    clock[0] += 1
    m._watch(e, None, False)
    clock[0] += 1
    m._watch(e, None, False)
    assert tries == ['stream_unreadable', 'stream_unreadable']


def test_a_pass_that_only_stops_reports_work_done(tmp_path, clock):
    # Qwen T-2749 #8: the idle stop is work done, so the loop does not sleep as if idle
    m, e, _ = _setup(tmp_path)
    m._watch(e, None, False)
    clock[0] += M.IDLE_OUTPUT_S + 1
    assert m._watch(e, None, False)
