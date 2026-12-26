"""fyq371: path and platform rules from the T-9072..9084 audit (triage r55), one probe per row.

Each probe names its row. POSIX behaviour is reached by patching os.name (or sys.platform)
on the Windows review host; nothing here touches a real device or a second OS.
"""

import contextlib
import ctypes
import os
import shlex
import sys
from types import SimpleNamespace

import pytest

from archeus.core import homes as H
from archeus.core import memory_export as M
from archeus.core.execution import canonical as C
from archeus.core.execution import manager as MG
from archeus.core.execution.manager import ExecutionManager
from archeus.core.policy import rules as R
from archeus.core.sessions.service import SessionService
from archeus.core.verification import evidence as E
from archeus.core.application import executions as X


@contextlib.contextmanager
def _posix():
    saved, os.name = os.name, 'posix'
    try:
        yield
    finally:
        os.name = saved


# 9083-1: a trailing dot is a different name on POSIX, not the same directory
def test_9083_1_posix_trailing_dot_is_not_stripped_for_containment():
    with _posix():
        assert R.inside('docs./secret', 'docs/**') is False


# 9083-2: a device name is an ordinary file name on POSIX
def test_9083_2_posix_device_name_is_an_ordinary_file_inside_a_base():
    with _posix():
        assert R.inside('ws/aux.cfg', 'ws/**') is True


# 9083-4: an NTFS stream colon is part of a POSIX file name
def test_9083_4_posix_colon_is_not_a_stream_separator():
    with _posix():
        assert R._without_streams('data:backup') == 'data:backup'


# 9081-5: a backslash is an ordinary character in a POSIX workspace label
def test_9081_5_posix_backslash_is_not_folded_to_a_separator():
    with _posix():
        assert C._fold('a\\b') == 'a\\b'
    assert C._fold('a\\b') == ('a/b' if os.name == 'nt' else 'a\\b')


# 9081-4: an isolated spawn is refused at the decision, with the platform as the reason
def test_9081_4_isolated_spawn_off_windows_is_refused_at_the_decision(monkeypatch):
    node = SimpleNamespace(isolation=SimpleNamespace(requested=lambda *a, **k: True),
                           disarmed=lambda: False, spawned=[])
    m = _rig(monkeypatch, node)
    m._workspace = _boom
    saved, MG.sys.platform = MG.sys.platform, 'linux'
    try:
        assert m._spawn(_exe(), _mission(), None) is True
    finally:
        MG.sys.platform = saved
    assert [c for c, _ in m.events] == [X.refuse]
    kw = m.events[0][1]
    assert kw['stop_reason'] == 'spawn'
    assert 'linux' in kw['reason']


# 9082-1: an MSYS spelling of a Windows home is scrubbed on a non-Windows Core
def test_9082_1_msys_spelling_of_a_windows_home_is_scrubbed_on_linux():
    homes = H.Homes(['C:\\Users\\tester'], platform='linux')
    assert H.public_value({'path': '/c/Users/tester'}, homes, path_keys=('path',)) == {'path': None}


# 9082-4: the kernel32 binding and a short-name lookup are done once per path
@pytest.mark.skipif(sys.platform != 'win32', reason='kernel32 short-name probe is Windows only')
def test_9082_4_short_name_lookup_is_cached_per_path(monkeypatch):
    calls = []

    class Fn:
        argtypes = restype = None

        def __call__(self, *a):
            return 0

    class Dll:
        def __init__(self, name):
            calls.append(name)
            self.GetShortPathNameW = Fn()

    monkeypatch.setattr(ctypes, 'WinDLL', Dll)
    path = 'C:/fyq371-probe-9082-4'
    try:
        H._win_short(path)
        H._win_short(path)
        assert len(calls) <= 1
    finally:
        H._win_api.cache_clear()
        H._win_names.clear()


# 9082-5: the POSIX file: alternative is case-insensitive, as RFC 3986 makes the scheme
def test_9082_5_upper_case_file_scheme_is_scrubbed_like_the_lower_case_one():
    homes = H.Homes(['/home/tester/.claude-work'], platform='linux')
    upper = H.scrub_text('FILE:///home/tester/.claude-work/x.log', homes)
    lower = H.scrub_text('file:///home/tester/.claude-work/x.log', homes)
    assert upper.lower() == lower.lower()


# 9082-7: two exports to one target do not share a temp file
def test_9082_7_export_write_uses_its_own_temp_file(monkeypatch, tmp_path):
    seen = []
    real = os.replace
    monkeypatch.setattr(os, 'replace', lambda src, dst: (seen.append(src), real(src, dst)))
    target = str(tmp_path / 'memory.md')
    M._write(target, 'one\n')
    M._write(target, 'two\n')
    assert seen and all(src != target + '.tmp' for src in seen)
    assert open(target, encoding='utf-8').read() == 'two\n'


# 9084-1: one command line gets one argv on POSIX, whatever characters it holds
def test_9084_1_posix_split_is_the_posix_shell_split():
    cmd = 'pytest "a\\[p\\]" x\\ y'
    with _posix():
        assert E._split(cmd) == shlex.split(cmd, posix=True)


# 9084-2: a session cwd is stored in one spelling, without a trailing separator
def test_9084_2_session_cwd_is_stored_without_a_trailing_separator(tmp_path):
    svc = SessionService.__new__(SessionService)
    assert svc._checked_cwd(str(tmp_path) + os.sep, None) == str(tmp_path)


# ── the manager rig, as tests/v1/unit/test_gaps25_manager_a.py builds it ──

class _FakeDB:
    def read(self):
        from contextlib import nullcontext
        return nullcontext(None)


def _boom(*a, **k):
    raise AssertionError('must not be reached')


def _rig(monkeypatch, node):
    m = ExecutionManager.__new__(ExecutionManager)
    m.db, m.actor, m.node = _FakeDB(), 'test', node
    m.registry = SimpleNamespace(get=lambda harness_id: SimpleNamespace(id='fake'))
    m.switches, m.scenarios, m.missions = None, {}, None
    m.usage, m.broker = None, None
    m._procs, m._noted, m._isolation_fault = {}, set(), None
    m._clock = {'accounts': 0.0, 'usage': 0.0, 'isolation': 0.0}
    m.events = []
    m._do = lambda command, **kw: (m.events.append((command, kw)) or {'refused': False, 'paused': True})
    task = SimpleNamespace(key='t1', kind='k', estimate=None, action_classes=(), title='T')
    monkeypatch.setattr(MG.resources, 'terms_permit', lambda r, adapter: True)
    monkeypatch.setattr(MG.rows, 'get', lambda r, kind, key: SimpleNamespace(entity=task))
    monkeypatch.setattr(MG.optins, 'effective', lambda r, **kw: frozenset())
    monkeypatch.setattr(MG.optins, 'pins', lambda r, **kw: {})
    return m


def _mission(state='EXECUTING'):
    return SimpleNamespace(id='msn', project_id=None, objective='obj',
                           context_package_id=None, state=state)


def _exe():
    fields = dict(id='exe_1', state='INTENT', process_seq=0, task_id='tsk', harness_id='fake',
                  account_id=None, route_decision_id=None, isolated=None, attempt=1,
                  model='m', effort=None, handoff_from=None, mission_id='msn', workdir=None,
                  branch=None, stream_offset=0, adapter_state=None, usage=None,
                  seed_revision=None)
    return SimpleNamespace(**fields)
