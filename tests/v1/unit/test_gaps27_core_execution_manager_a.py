"""T-1980 probes on core/execution: manager.py, origin.py and output.py.

Passing probes pin edge behaviour that is right today. Strict xfails name a source
defect, by file:line, that a fixture cannot explain. Every node, broker, adapter and
writer seam is a fake; the stream files live under tmp_path; no process starts.
"""

import contextlib
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import states
from archeus.core.execution import manager as M
from archeus.core.execution import origin, output
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base
from v1.unit.test_execution_units import _spawn_rig

_ENDED_STATE = sorted(states.terminal('execution'))[0]


class Tail:
    """An adapter whose inspect is the real stream reader, so the cut and the partial
    line rules are the ones a live process sees."""

    def __init__(self, path):
        self.path = path

    def inspect(self, handle, offset=0):
        events, new = base.read_stream(str(self.path), offset)
        return base.Snapshot(tuple(events), new)


@pytest.fixture
def stream(tmp_path, monkeypatch):
    path = tmp_path / 'stream.jsonl'
    monkeypatch.setattr(output, 'ExecPaths', lambda eid: SimpleNamespace(
        stream=str(path), dir=str(tmp_path)))
    return path


def _line(text):
    return ('{"type": "assistant", "text": "%s"}\n' % text).encode('utf-8')


def _exec():
    return SimpleNamespace(id='ex-1', pid=123, create_time=1.0)


def _paths(monkeypatch, tmp_path):
    monkeypatch.setattr(M, 'ExecPaths', lambda eid: SimpleNamespace(
        work=str(tmp_path / 'work'), stream=str(tmp_path / 'stream.jsonl'),
        dir=str(tmp_path), spawning=str(tmp_path / 'spawning'), ended=str(tmp_path / 'ended')))


def _bare(**attrs):
    """A manager with no engine: `_do` records each command and answers refused=False."""
    m = ExecutionManager.__new__(ExecutionManager)
    m._procs, m._noted, m._clock = {}, set(), {}
    m._isolation_fault = None
    m.writes = []

    def do(command, **kw):
        m.writes.append((command.__name__, kw))
        return {'refused': False}
    m._do = do
    m._reload = lambda e: e
    m.node = SimpleNamespace()
    m.db = SimpleNamespace(read=contextlib.nullcontext)
    for k, v in attrs.items():
        setattr(m, k, v)
    return m


def _names(m):
    return [name for name, _ in m.writes]


# ── output.py ────────────────────────────────────────────────────────────────

def test_a_cut_at_the_byte_cap_yields_whole_events_only(stream, monkeypatch):
    monkeypatch.setattr(output, 'MAX_BYTES', 60)
    data = b''.join(_line('line %d' % i) for i in range(10))
    stream.write_bytes(data)
    got = output.read(_exec(), SimpleNamespace(inspect=Tail(stream).inspect), 0)
    texts = [e['text'] for e in got['events']]
    assert texts and all(t.startswith('line ') and t[5:].isdigit() for t in texts)
    assert texts[-1] == 'line 9'
    assert got['next_offset'] == len(data)


def test_a_missing_stream_answers_available_and_empty_at_the_offset(stream):
    got = output.read(_exec(), SimpleNamespace(inspect=Tail(stream).inspect), 0)
    assert got == {'execution_id': 'ex-1', 'offset': 0, 'next_offset': 0, 'events': [],
                   'truncated': False, 'available': True}


@pytest.mark.xfail(strict=True, reason=(
    'archeus/core/execution/output.py:31-33 start = offset past EOF makes size - start '
    'negative, so f.read raises ValueError; a client offset beyond the stream (route allows '
    'up to 18 digits) fails instead of answering empty at that offset, as read_stream does'))
def test_an_offset_past_the_end_answers_empty_and_keeps_the_offset(stream):
    stream.write_bytes(_line('a') + _line('b'))
    got = output.read(_exec(), SimpleNamespace(inspect=Tail(stream).inspect), 10 ** 15)
    assert got['events'] == [] and got['next_offset'] == 10 ** 15
    assert got['truncated'] is False and got['available'] is True


def test_control_characters_pass_through_events_unchanged_today(stream):
    # the redactor's scope is secrets; an ESC or BEL in agent text is not one. Pinned as
    # the current behaviour, not as a verdict on what a client should receive.
    stream.write_bytes(
        b'{"type": "assistant", "text": "\\u001b[2Jcleared\\u0007"}\n')
    got = output.read(_exec(), SimpleNamespace(inspect=Tail(stream).inspect), 0)
    assert got['events'][0]['text'] == '\x1b[2Jcleared\x07'


# ── origin.py ────────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    'archeus/core/execution/origin.py:10-12 and :18 the .envrc and .git/hooks entries are '
    'root-anchored, so a nested .envrc (direnv runs it on cd) or a nested repo hook (run on '
    'commit) is not counted as automation, though the module says these run on the host'))
@pytest.mark.parametrize('path', ['packages/app/.envrc', 'vendor/lib/.git/hooks/pre-commit'])
def test_nested_envrc_and_nested_git_hooks_are_automation(path):
    assert origin.automation(path) is True


def test_a_secret_in_an_automation_path_is_redacted_in_the_touched_list():
    secret = 'ghp_' + 'A' * 36
    got = origin.classify(['M .claude/settings-%s.json' % secret], seeded=1)
    assert got['automation_touched'] == ['.claude/settings-[redacted].json']
    assert secret not in repr(got)


# ── manager.py: pure helpers ────────────────────────────────────────────────

def test_billed_names_the_served_model_or_the_only_billed_one():
    assert M._billed({'model': 'a'}, ['a', 'b']) == {'level': 'BILLED', 'model': 'a'}
    assert M._billed(None, ['only']) == {'level': 'BILLED', 'model': 'only'}
    assert M._billed({'model': 'c'}, ['a', 'b']) is None
    assert M._billed({'model': 'a'}, []) is None


def test_decision_lines_are_redacted_and_capped_at_the_fact_cap():
    p = ExecutionManager._fresh(None, None, 1, 0, None)
    text = 'DECISION: key ghp_%s\nnot one\nDECISION: %s' % ('A' * 36, 'x' * 5000)
    M._facts_from({'type': 'assistant', 'text': text}, p)
    assert len(p['decisions']) == 2
    assert 'ghp_' not in p['decisions'][0] and p['decisions'][0].endswith('[redacted]')
    assert all(len(d) <= M.FACT_CAP for d in p['decisions'])
    assert len(p['decisions'][1]) == M.FACT_CAP


def test_a_line_of_a_tool_event_keeps_the_command_and_caps_the_line():
    got = M.line_of({'type': 'tool', 'name': 'Bash', 'input': {'command': 'ls', 'x': 'y'}})
    assert got == 'tool Bash: ls'
    assert len(M.line_of({'type': 'stderr', 'text': 'e' * 9000})) == M.FACT_CAP


# ── manager.py: ceilings ────────────────────────────────────────────────────

def _ceilings(monkeypatch, windows, allocation=80):
    acct = SimpleNamespace(id='acc', harness_id='fake', home_ref=None)
    monkeypatch.setattr(M.rows, 'get', lambda r, kind, id_: SimpleNamespace(entity=acct))
    monkeypatch.setattr(M.rows, 'where', lambda r, kind, **kw: [
        SimpleNamespace(entity=SimpleNamespace(allocation_pct=allocation))])
    stops = []
    m = _bare(usage=SimpleNamespace(read=lambda a: {'windows': windows}))
    m._stop_account = lambda aid, reason, why: stops.append((aid, reason))
    m._ceilings([SimpleNamespace(account_id='acc', state='RUNNING')])
    return stops


@pytest.mark.parametrize('windows, stopped', [
    ({'5h': 80.0}, True), ({'5h': 79.9}, False), ({'5h': float('inf')}, True),
    ({'5h': 10.0, 'week': 85.0}, True)])
def test_a_window_at_or_over_the_allocation_stops_its_account(monkeypatch, windows, stopped):
    assert bool(_ceilings(monkeypatch, windows)) is stopped


@pytest.mark.xfail(strict=True, reason=(
    'archeus/core/execution/manager.py:922-923 max() over the usage windows keeps a NaN '
    'reading that sits first, and NaN >= allocation is False, so a 90% window is not seen'))
def test_a_nan_window_does_not_mask_a_breached_window(monkeypatch):
    assert _ceilings(monkeypatch, {'5h': float('nan'), 'week': 90.0}) == [('acc', 'ceiling')]


# ── manager.py: limits given to the constructor ─────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    'archeus/core/execution/manager.py:114-122 and :733-735 grace_s and pause_timeout are '
    'taken as given: NaN or inf never reaches the timeout (waited >= nan is False), and '
    'True passes as 1; the house check is node/attest.py _finite'))
@pytest.mark.parametrize('bad', [float('nan'), float('inf'), True])
def test_a_non_finite_or_bool_timeout_is_refused_at_construction(bad):
    work = SimpleNamespace(policy=None, missions=None, router=None)
    with pytest.raises((TypeError, ValueError)):
        ExecutionManager(None, actor=None, registry=None, work=work, node=object(),
                         grace_s=bad)


# ── manager.py: state and id handling ───────────────────────────────────────

def test_an_end_recorded_for_an_already_ended_execution_writes_nothing_and_releases_once():
    released, ended = [], []
    node = SimpleNamespace(end_isolation=lambda eid, reason=None: released.append(eid),
                           ended=lambda h, code, seq: ended.append(seq))
    m = _bare(node=node)
    adapter = SimpleNamespace(inspect=lambda h, off=0: base.Snapshot((), off),
                              collect_result=lambda h: base.ExecutionResult('ok', 0))
    e = SimpleNamespace(id='ex-1', state=_ENDED_STATE, process_seq=1, stream_offset=0,
                        usage=None, isolated=True)
    p = ExecutionManager._fresh(adapter, 'h', 1, 0, None)
    m._collect(e, p, base.ProcStatus('exited', 0))
    assert m.writes == [] and released == ['ex-1'] and ended == [1]


def test_a_state_no_pass_acts_on_is_left_alone():
    m = _bare()
    e = SimpleNamespace(id='ex-1', state='COMPLETED', process_seq=1)
    assert m._step(e, None, False) is False and m.writes == []


def test_paused_work_under_the_estop_is_refused_as_disarmed():
    m = _bare()
    e = SimpleNamespace(id='ex-1', state='PAUSED', process_seq=1)
    assert m._paused(e, SimpleNamespace(state='EXECUTING'), True) is True
    assert _names(m) == ['refuse'] and m.writes[0][1]['stop_reason'] == 'disarmed'


def test_awaiting_approval_waits_while_pending_and_ends_when_answered(monkeypatch):
    m = _bare()
    e = SimpleNamespace(id='ex-1', state='AWAITING_APPROVAL', process_seq=1)
    mission = SimpleNamespace(state='EXECUTING')
    monkeypatch.setattr(X, 'waiting_approval', lambda r, e: SimpleNamespace(state='PENDING'))
    assert m._awaiting(e, mission, False) is False and m.writes == []
    monkeypatch.setattr(X, 'waiting_approval', lambda r, e: SimpleNamespace(state='REJECTED'))
    assert m._awaiting(e, mission, False) is True
    assert _names(m) == ['approval_answered']


def test_an_unknown_harness_refuses_a_fresh_intent_and_loses_a_started_one(monkeypatch,
                                                                             tmp_path):
    _paths(monkeypatch, tmp_path)

    def unknown(hid):
        raise KeyError(hid)
    m = _bare(registry=SimpleNamespace(get=unknown), node=SimpleNamespace(alive=lambda h: False))
    fresh = SimpleNamespace(id='ex-1', harness_id='gone', state='INTENT', process_seq=0)
    assert m._adapter(fresh) is None and _names(m) == ['refuse']
    assert m.writes[0][1]['stop_reason'] == 'spawn'
    m.writes.clear()
    started = SimpleNamespace(id='ex-2', harness_id='gone', state='STARTING', process_seq=1)
    assert m._adapter(started) is None and _names(m) == ['lost']


# ── manager.py: seams that raise ────────────────────────────────────────────

def test_a_failed_fence_records_why_and_imports_nothing():
    calls = []
    node = SimpleNamespace(
        fence_isolation=lambda eid: (_ for _ in ()).throw(RuntimeError('fence broke')),
        import_workspace=lambda *a, **k: calls.append(a))
    m = _bare(node=node, _store_inputs=lambda e: ('proj', ['w']))
    got = m._import(SimpleNamespace(id='ex-1'), object())
    assert got['revision'] is None and got['why'] == 'RuntimeError: fence broke'
    assert calls == []


def test_a_busy_fence_and_a_missing_record_are_both_no_import():
    calls = []
    node = SimpleNamespace(fence_isolation=lambda eid: 'busy',
                           import_workspace=lambda *a, **k: calls.append(a))
    m = _bare(node=node, _store_inputs=lambda e: ('proj', []))
    assert m._import(SimpleNamespace(id='ex-1'), object())['why'] == 'not quiescent: busy'
    assert m._import(SimpleNamespace(id='ex-1'), None)['why'] == 'its isolation record is gone'
    assert calls == []


def test_release_forgives_an_os_error_and_nothing_else(monkeypatch):
    def os_fault(eid, reason=None):
        raise OSError('disk full')
    m = _bare(node=SimpleNamespace(end_isolation=os_fault))
    m._release_isolation(SimpleNamespace(id='ex-1'))
    m.node = SimpleNamespace(end_isolation=lambda eid, reason=None: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        m._release_isolation(SimpleNamespace(id='ex-1'))


def test_a_sweep_fault_is_kept_once_and_clears_on_success():
    script = [OSError('quarantine busy'), OSError('quarantine busy'), ['ex-9']]

    def sweep(live):
        got = script.pop(0)
        if isinstance(got, OSError):
            raise got
        return got
    m = _bare(node=SimpleNamespace(reclaim_isolation=sweep))
    assert m._sweep_isolation([]) == [] and m._isolation_fault == 'quarantine busy'
    assert m._sweep_isolation([]) == [] and m._isolation_fault == 'quarantine busy'
    assert m._sweep_isolation([]) == ['ex-9'] and m._isolation_fault is None


def test_a_registry_note_that_cannot_be_written_does_not_stop_the_end():
    def refused(line):
        raise OSError('registry locked')
    m = _bare(node=SimpleNamespace(_registry=refused))
    m._registry_note('ex-1', 'isolation_record_missing')


def test_an_orphan_line_that_does_not_parse_is_skipped_without_a_probe(monkeypatch, tmp_path):
    _paths(monkeypatch, tmp_path)

    def no_probe(handle):
        raise AssertionError('a line that names no process is never probed')
    m = _bare(node=SimpleNamespace(alive=no_probe))
    assert m._adopt_orphan({'execution_id': 'ex-1', 'pid': 7}) is False


def test_an_inventory_error_refuses_before_any_process_starts(monkeypatch, tmp_path):
    m, e, mission, _adapter, log = _spawn_rig(monkeypatch, tmp_path)
    _paths(monkeypatch, tmp_path)

    class Broken:
        def discover(self):
            return SimpleNamespace(installed=True)

        def capabilities(self, _):
            return SimpleNamespace(capabilities=('resume',))

        def inventory(self, spec, **kw):
            raise RuntimeError('settings unreadable')
    m.registry = SimpleNamespace(get=lambda hid: Broken())
    assert m._spawn(e, mission) is True
    names = [entry[0] for entry in log]
    assert 'prepare_process' not in names and 'spawn' not in names
    refuse = [entry[-1] for entry in log if entry[0] == 'refuse']
    assert len(refuse) == 1 and 'RuntimeError' in refuse[0]['reason']
    assert refuse[0]['stop_reason'] == 'workspace'


@pytest.mark.xfail(strict=True, reason=(
    'archeus/core/execution/manager.py:385-408 only SpawnWriteFailed, SpawnFailed and '
    'AlreadySpawned are refused; any other error from node.spawn escapes after '
    'prepare_process, leaving the row STARTING with its process_seq and no refusal'))
def test_an_unexpected_spawn_error_is_refused_not_left_half_started(monkeypatch, tmp_path):
    m, e, mission, _adapter, log = _spawn_rig(monkeypatch, tmp_path)
    _paths(monkeypatch, tmp_path)

    def boom(*a, **k):
        raise RuntimeError('node spawn broke')
    m.node.spawn = boom
    try:
        m._spawn(e, mission)
    except RuntimeError:
        pass
    names = [entry[0] for entry in log]
    assert 'prepare_process' in names and names[-1] == 'refuse'
