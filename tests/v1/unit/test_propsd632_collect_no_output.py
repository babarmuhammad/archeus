"""T-3499 (PROPSD632): the `no_output` result builder in `_collect` has never run under a
test. fyq1633 F1 (design p11 §15.4, owner Q358) added `p['no_output']` in `_watch` and the
branch in `archeus/core/execution/manager.py` `_collect` (~1156) that builds
`base.ExecutionResult(exit_reason=..., exit_code=st.exit_code,
transcript_path=<exec_dir>/stream.jsonl)` instead of calling `adapter.collect_result(handle)`.
`tests/test_fyq1633_collect_unreadable.py` stubs `_collect`, so that branch is never executed.

These tests reuse the manager rig of `tests/test_fyq1633_collect_unreadable.py` and
`tests/test_fyq1596_manager.py` (manager built with `__new__`, fake node, `_tail`/`_reload`/
`_do` stubs) but let the REAL `_collect` run; the observed exit stands and the adapter is
never asked for a result it cannot produce. The `ExecutionResult` construction is captured
with a spy on `base.ExecutionResult` so the branch's own output (exit_reason, transcript_path)
is asserted, not just the recorded end."""

import os
import sys
from types import SimpleNamespace

# the rig helpers live in tests/ (as in tests/test_fyq1596_manager.py's imports)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from archeus.core.application import executions as X          # noqa: E402
from archeus.harnesses import base                             # noqa: E402
from test_fyq1483_request_hold import _exe_state, _pstate, _home  # noqa: E402, F401


class _BoomAdapter:
    """The no_output end must never ask the adapter for a result: it is exactly the
    unreadable stream that made `_watch` set the flag."""

    def collect_result(self, handle):
        raise AssertionError('collect_result must not run when the exit is kept output-less')


class _RecordingAdapter:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def collect_result(self, handle):
        self.calls.append(handle)
        return self.result


class _Node:
    def __init__(self):
        self.ended_calls = []

    def ended(self, handle, exit_code, seq):
        self.ended_calls.append((handle, exit_code, seq))

    def diff_stat(self, workdir):
        return []

    def end_state(self, workdir):
        return None


def _rig(tmp_path, monkeypatch, adapter, state='RUNNING', exit_code=0):
    """The manager rig of tests/test_fyq1633_collect_unreadable.py and
    tests/test_fyq1483_request_hold.py, with _collect left REAL. Returns the manager,
    the execution row, the process state, the observed ProcStatus and the list the
    spy fills with every ExecutionResult built while the rig runs."""
    built = []
    real_result = base.ExecutionResult

    def spy(**kwargs):                          # records what _collect's branch builds
        result = real_result(**kwargs)
        built.append(result)
        return result

    monkeypatch.setattr(base, 'ExecutionResult', spy)
    m = _make_manager(adapter)
    e = SimpleNamespace(**dict(vars(_exe_state(str(tmp_path / 'work'))), state=state,
                              pressure=None, served_level=None, served_model=None))
    p = _pstate(str(tmp_path / 'exec'))
    p['adapter'] = adapter                      # the rig's adapter, not _pstate's FakeHarness
    p.pop('backlog', None)                      # _watch pops it before the no_output collect
    m._procs[e.id] = p
    return m, e, p, base.ProcStatus('exited', exit_code), built


def _make_manager(adapter):
    from archeus.core.execution.manager import ExecutionManager
    m = ExecutionManager.__new__(ExecutionManager)
    m.node, m._procs, m._noted, m._unconfirmed_since = _Node(), {}, set(), {}
    m.policy = m.missions = m.router = None
    m.calls = []
    m.adapter = adapter

    def do(command, **kw):
        m.calls.append((command, kw))
        return {'decision': 'allow', 'reason': ''}

    m._do = do
    m._tail = lambda e, p: False                # the ticks' reads are not the topic (fyq1633 rig)
    m._isolation_record = lambda execution_id: None
    m._isolated = lambda e, iso: False          # the plain (non-seeded) end path
    m._release_isolation = lambda e: m.calls.append(('release', e.id))
    m._reload = lambda e: e                     # the row stands: no command moved it here
    return m


def _record_end(m):
    ends = [kw for command, kw in m.calls if command is X.record_end]
    assert len(ends) == 1, 'the real _collect must record exactly one end: %r' % (m.calls,)
    return ends[0]


def test_no_output_with_exit_zero_ends_ok(tmp_path, monkeypatch):
    # the observed exit 0 stands: 'ok', output-less, transcript pointed at the unreadable stream
    m, e, p, st, built = _rig(tmp_path, monkeypatch, _BoomAdapter(), exit_code=0)
    p['no_output'] = True
    m._collect(e, p, st, budget_left=False)    # the way _watch calls it past lost_after
    assert len(built) == 1, '_collect built %d results on the no_output branch' % len(built)
    result = built[0]
    assert (result.exit_reason, result.exit_code) == ('ok', 0)
    assert result.transcript_path == os.path.join(p['handle'].exec_dir, 'stream.jsonl')
    kw = _record_end(m)
    assert (kw['exit_code'], kw['killed'], kw['halted'], kw['failure']) == (0, False, False, None)
    assert (kw['usage'], kw['usage_total']) == ({}, False), 'no usage was ever readable'
    assert m.node.ended_calls == [(p['handle'], 0, p['seq'])], 'the node never saw the end'
    assert e.id not in m._procs, 'the process must settle out of _procs'


def test_no_output_with_nonzero_exit_ends_error(tmp_path, monkeypatch):
    # the observed exit is kept, and a non-zero one is an error even with nothing readable
    m, e, p, st, built = _rig(tmp_path, monkeypatch, _BoomAdapter(), exit_code=2)
    p['no_output'] = True
    m._collect(e, p, st, budget_left=False)
    result = built[-1]
    assert (result.exit_reason, result.exit_code) == ('error', 2)
    assert result.transcript_path == os.path.join(p['handle'].exec_dir, 'stream.jsonl')
    kw = _record_end(m)
    assert (kw['exit_code'], kw['killed'], kw['halted']) == (2, False, False)
    assert m.node.ended_calls == [(p['handle'], 2, p['seq'])]


def test_no_output_in_stopping_ends_killed(tmp_path, monkeypatch):
    # a stop already on the row decides the end: killed, whatever the observed exit says
    m, e, p, st, built = _rig(tmp_path, monkeypatch, _BoomAdapter(),
                              state='STOPPING', exit_code=0)
    p['no_output'] = True
    m._collect(e, p, st, budget_left=False)
    result = built[-1]
    assert (result.exit_reason, result.exit_code) == ('killed', 0)
    kw = _record_end(m)
    assert (kw['exit_code'], kw['killed']) == (0, True)
    assert m.node.ended_calls == [(p['handle'], 0, p['seq'])]


def test_without_no_output_the_adapter_result_is_used(tmp_path, monkeypatch):
    # keeper: the ordinary collect still goes through the adapter and its figures win
    adapter_result = base.ExecutionResult(      # built through the spy, before the collect
        exit_reason='ok', exit_code=0, reported_summary='from the adapter',
        usage={'input_tokens': 7}, usage_total=True, adapter_state={'step': 2})
    adapter = _RecordingAdapter(adapter_result)
    m, e, p, st, built = _rig(tmp_path, monkeypatch, adapter, exit_code=0)
    before = len(built)
    m._collect(e, p, st)                        # budget_left True, as the live tick passes it
    assert adapter.calls == [p['handle']], 'the adapter must be asked exactly once'
    assert len(built) == before, '_collect built its own result without no_output'
    kw = _record_end(m)
    assert kw['summary'] == 'from the adapter'
    assert (kw['usage'], kw['usage_total']) == ({'input_tokens': 7}, True)
    assert kw['adapter_state'] == {'step': 2}
    assert m.node.ended_calls == [(p['handle'], 0, p['seq'])]
