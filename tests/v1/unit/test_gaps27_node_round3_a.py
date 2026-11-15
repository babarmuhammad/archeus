"""T-2017 (P20 probe round 3): edges of three archeus/node modules that no gaps27 node probe
reaches before this file.

  linkscan.check_grants (linkscan.py:31-38)  a scan that fails midway, a reparse-point root,
                                             and a grant root of the wrong type
  mxc_boundary.launch_confined (226)         a non-finite, boolean or negative deadline
                                             reaching the launch
  mxc_context.MxcChild._write (42-43)        a short write from the raw stream file

Fakes only: every launcher, ConfinedChild and stream file is a recorder; nothing starts a
process, opens a native handle or leaves tmp_path. Strict xfails name the source line.
"""

import os
import stat
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.node import isolation as iso
from archeus.node import linkscan, mxc_boundary, mxc_context, mxc_ledger
from archeus.node.mxc_boundary import MxcBoundary


class Refused(Exception):
    pass


_REAL_LSTAT = os.lstat


def test_a_scan_that_cannot_list_a_directory_is_a_refusal(tmp_path, monkeypatch):
    (tmp_path / 'sub').mkdir()
    root = os.path.abspath(str(tmp_path))
    real_scandir = os.scandir

    def scandir(path):
        if os.path.abspath(path) == root:
            raise PermissionError(13, 'denied', path)
        return real_scandir(path)
    monkeypatch.setattr(linkscan.os, 'scandir', scandir)
    with pytest.raises(Refused, match='hardlink scan failed'):
        linkscan.check_grants((str(tmp_path),), Refused)


def test_an_entry_that_vanishes_during_the_scan_is_a_refusal_not_a_clean_grant(
        tmp_path, monkeypatch):
    (tmp_path / 'gone.txt').write_bytes(b'x')
    root = os.path.abspath(str(tmp_path))

    def lstat(path):
        if os.path.abspath(path) != root:
            raise FileNotFoundError(2, 'vanished', path)
        return _REAL_LSTAT(path)
    monkeypatch.setattr(linkscan.os, 'lstat', lstat)
    with pytest.raises(Refused, match='hardlink scan failed'):
        linkscan.check_grants((str(tmp_path),), Refused)


def test_a_reparse_point_root_is_refused_before_it_is_listed(tmp_path, monkeypatch):
    root = os.path.abspath(str(tmp_path))
    real_scandir = os.scandir
    listed = []

    def lstat(path):
        if os.path.abspath(path) == root:
            return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_file_attributes=0x400,
                                   st_nlink=1)
        return _REAL_LSTAT(path)

    def scandir(path):
        listed.append(path)
        return real_scandir(path)
    monkeypatch.setattr(linkscan.os, 'lstat', lstat)
    monkeypatch.setattr(linkscan.os, 'scandir', scandir)
    with pytest.raises(Refused, match='hardlink scan failed'):
        linkscan.check_grants((str(tmp_path),), Refused)
    assert listed == []


def test_a_grant_root_holding_a_second_name_names_the_first_linked_file(tmp_path):
    (tmp_path / 'one.txt').write_bytes(b'x')
    try:
        os.link(tmp_path / 'one.txt', tmp_path / 'two.txt')
    except OSError:
        pytest.skip('this file system has no hard links')
    with pytest.raises(Refused, match='multiple links in grant') as caught:
        linkscan.check_grants((str(tmp_path),), Refused)
    assert 'one.txt' in str(caught.value) or 'two.txt' in str(caught.value)


@pytest.mark.xfail(strict=True, reason=(
    'linkscan.py:34-36 catches only OSError and ValueError, so a grant root that is not a '
    'path (abspath raises TypeError at linkscan.py:6) escapes as TypeError, not a refusal'))
@pytest.mark.parametrize('root', [None, 7])
def test_a_grant_root_that_is_not_a_path_is_a_refusal(root):
    with pytest.raises(Refused):
        linkscan.check_grants((root,), Refused)


# ── mxc_boundary.launch_confined: the deadline ──

class _FakeProcess:
    def attach(self, sink, stdin_reader):
        pass


class _Launch:
    made = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.pid = 4321
        self.process = _FakeProcess()
        _Launch.made.append(self)

    def start(self, *, job):
        pass

    def cancel(self, *, reason='cancelled'):
        pass


@pytest.fixture
def confined(tmp_path, monkeypatch):
    _Launch.made = []
    monkeypatch.setattr(mxc_boundary.local, 'MxcLaunch', _Launch)
    monkeypatch.setattr(mxc_boundary.mxc_verifier, 'ConfinedChild',
                        lambda launch, timeout, stdin_path, out_path: object())
    cwd = tmp_path / 'work'
    cwd.mkdir()
    boundary = MxcBoundary(ledger=mxc_ledger.Ledger(tmp_path / 'ledger'), jobs=None,
                           win32=None, sdk_root=None, pins=None, schema_validator=None,
                           process_reader=None, timeout_ms=30000)
    key = iso.principal(ids.new_id('execution')).key
    boundary._reserved[key] = [(os.path.normpath(str(cwd)), 'rw')]

    def check(timeout):
        return boundary.launch_confined(['check.exe'], cwd=str(cwd), env={},
                                        profile=iso.profile_name(key), job=None,
                                        timeout=timeout, stdin_path=str(tmp_path / 'in'),
                                        out_path=str(tmp_path / 'out'))
    return check


@pytest.mark.parametrize('timeout', [float('nan'), float('inf')])
def test_a_non_finite_deadline_never_reaches_a_launcher(confined, timeout):
    with pytest.raises((ValueError, OverflowError)):
        confined(timeout)
    assert _Launch.made == []


@pytest.mark.xfail(strict=True, reason=(
    'mxc_boundary.py:226 math.ceil(nan * 1000) raises ValueError, a Python error and not the '
    'IsolationUnavailable refusal that _launch raises for every other bad launch input'))
def test_a_non_finite_deadline_is_a_clean_refusal(confined):
    with pytest.raises(mxc_boundary.IsolationUnavailable):
        confined(float('nan'))
    assert _Launch.made == []


@pytest.mark.xfail(strict=True, reason=(
    'mxc_boundary.py:226 takes a bool deadline as 1 s (math.ceil(True * 1000) == 1000); '
    'attest._finite and mxc_context._limits refuse bool'))
def test_a_boolean_deadline_is_refused(confined):
    with pytest.raises(mxc_boundary.IsolationUnavailable):
        confined(True)
    assert _Launch.made == []


@pytest.mark.xfail(strict=True, reason=(
    'mxc_boundary.py:226 has no positivity check: a negative deadline becomes timeout_ms=-1000 '
    'and reaches local.MxcLaunch; mxc_context._limits refuses timeout_s <= 0'))
def test_a_negative_deadline_is_refused(confined):
    with pytest.raises(mxc_boundary.IsolationUnavailable):
        confined(-1)
    assert _Launch.made == []


# ── mxc_context.MxcChild: the stream write ──

class _Process:
    def __init__(self):
        self.sinks = []

    def attach(self, sink, reader):
        self.sinks.append(sink)


class _RawStream:
    """A raw file that takes at most *step* bytes per write: io.RawIOBase.write may return
    fewer bytes than it was given, and its caller must write the rest."""

    def __init__(self, step):
        self.step, self.kept = step, b''

    def write(self, data):
        n = min(len(data), self.step)
        self.kept += bytes(data[:n])
        return n


def _child(tmp_path):
    process = _Process()
    launch = SimpleNamespace(pid=1, process=process)
    paths = SimpleNamespace(prompt=str(tmp_path / 'prompt'), stream=str(tmp_path / 'stream'))
    return mxc_context.MxcChild(launch, paths), process


def test_a_whole_write_reaches_the_stream_unchanged(tmp_path):
    child, process = _child(tmp_path)
    child._out = _RawStream(step=1 << 20)
    process.sinks[0]('stdout', b'hello world')
    assert child._out.kept == b'hello world'


@pytest.mark.xfail(strict=True, reason=(
    'mxc_context.py:43 ignores the count RawIOBase.write returns; a short write drops the '
    'rest of the output and the launch still reports success'))
def test_a_short_write_keeps_the_rest_of_the_output(tmp_path):
    child, process = _child(tmp_path)
    child._out = _RawStream(step=2)
    process.sinks[0]('stdout', b'hello')
    assert child._out.kept == b'hello'
