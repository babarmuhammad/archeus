"""fyq1658 (group 2 of triage-qwen-T-9646-9686): the execution manager and checkpoint scans.

Rows covered here: T-9646 1 (sed script regex), 3 (tick reads only live missions), 5 (a
tombstone write failure still ends the row), 6 (Engine.run timeout is a total budget),
7 (one Glob entry budget per tick pass, Q383), 10 (denied entries expire on the open-call clock).
Each test is a red test on the code before the fix.
"""

import threading
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.core import engine as engine_mod
from archeus.core.execution import canonical
from archeus.core.execution import manager as M
from archeus.infra.db import rows


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))


# T-9646 1: a sed `s` command with a backslash body must not backtrack exponentially
def test_sed_script_with_many_backslashes_returns_at_once():
    text = 's/' + '\\' * 60                          # never closed: the old regex tried 2^60 tilings
    done = threading.Event()

    def run():
        canonical._SED_CODE.search(text)
        done.set()

    threading.Thread(target=run, daemon=True).start()
    assert done.wait(2.0), 'the sed code check did not return within 2 s'


def test_sed_code_check_keeps_its_matches():
    assert canonical._SED_CODE.search('s/a/b/e')
    assert canonical._SED_CODE.search('s/a\\/b/c/e')
    assert canonical._SED_CODE.search('1e rm')
    assert not canonical._SED_CODE.search('s/a\\/b/c/g')
    assert not canonical._SED_CODE.search('s/a/b/')


# T-9646 6: the run() timeout is a total budget, checked on every step, not only on a quiet one
def test_engine_run_stops_at_its_total_budget_while_steps_keep_changing():
    eng = engine_mod.Engine.__new__(engine_mod.Engine)
    eng.poll = 0.0
    calls = []

    def step(mission_id):
        calls.append(1)
        __import__('time').sleep(0.02)
        return {'changed': True}

    eng.step = step
    eng.manager = SimpleNamespace(tick=lambda: False)
    eng._busy = lambda mission_id: False
    eng._handing_off = lambda mission_id: []
    with pytest.raises(RuntimeError, match='ran past'):
        eng.run('m1', max_steps=10000, timeout=0.2)
    assert len(calls) < 100


# T-9646 3: a tick reads the missions of its live executions only
def test_tick_read_fetches_only_the_missions_of_live_executions(monkeypatch):
    live_rows = [SimpleNamespace(entity=SimpleNamespace(id='x1', mission_id='m1', state='RUNNING'))]
    seen = []

    @contextmanager
    def read():
        yield None

    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.db = SimpleNamespace(read=read)
    monkeypatch.setattr(rows, 'where_not', lambda conn, cls, col, vals: live_rows)
    monkeypatch.setattr(rows, 'where', lambda conn, cls, **eq: seen.append(('where', cls)) or [])
    monkeypatch.setattr(rows, 'get', lambda conn, cls, eid: seen.append(('get', eid)) or
                        SimpleNamespace(entity=SimpleNamespace(id=eid)))
    live, ms = m._read()
    assert [x.id for x in live] == ['x1']
    assert not [s for s in seen if s[0] == 'where'], 'read decoded every mission row'
    assert seen == [('get', 'm1')]
    assert ms['m1'].id == 'm1'


# T-9646 5: a failed tombstone write must not stop the execution from ending
def test_tombstone_write_failure_does_not_raise(tmp_path, monkeypatch):
    spawning = tmp_path / 'spawning'
    spawning.write_text('x')
    paths = SimpleNamespace(spawning=str(spawning), ended=str(tmp_path / 'ended'))
    monkeypatch.setattr(M, 'ExecPaths', lambda eid: paths)
    monkeypatch.setattr(M.base, 'mark_ended', lambda *a, **k: None)

    class Node:
        def _registry(self, line):
            raise OSError('registry disk full')

    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node = Node()
    m._tombstone(SimpleNamespace(id='x1', process_seq=1))


# T-9646 7 (Q383): the Glob entry walk is bounded per tick pass; the rest waits for the next pass
def test_glob_walk_past_the_pass_budget_waits_instead_of_judging(tmp_path):
    for i in range(10):
        (tmp_path / ('f%d.txt' % i)).write_text('x')
    with pytest.raises(canonical.WalkWaits):
        canonical.canonicalise('Glob', {'pattern': '*'}, {'workdir': str(tmp_path), 'walk': [5]})


def test_glob_walk_charges_the_pass_budget(tmp_path):
    for i in range(3):
        (tmp_path / ('f%d.txt' % i)).write_text('x')
    walk = [100]
    canonical.canonicalise('Glob', {'pattern': '*'}, {'workdir': str(tmp_path), 'walk': walk})
    assert walk[0] == 97


# T-9646 10: a denied request expires on the open-call clock even when no tool line closes it
def test_expire_calls_drops_a_denial_that_never_got_its_tool_line():
    now = 1000.0
    req = {'tool': 'Bash', 'input': {'command': 'ls'}, 'parked_at': now - M.OPEN_CALL_HOLD_S - 1}
    p = {'denied': [req]}
    M.ExecutionManager._expire_calls(p, now)
    assert p['denied'] == []



# T-9646 9: a note kept for an execution that has ended is dropped, the live ones keep theirs
def test_notes_of_ended_executions_are_pruned_on_the_pass():
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m._noted = {('x1', 'end'), ('x2', 'end')}
    m._prune_noted([SimpleNamespace(id='x2')])
    assert m._noted == {('x2', 'end')}
