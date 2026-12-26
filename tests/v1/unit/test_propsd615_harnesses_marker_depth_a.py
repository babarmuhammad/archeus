"""T-3486: one unreadable lifecycle marker must fail the contract closed, not crash it.

`base.read_json` (base.py:327-332) wraps `json.load` in a bare `except
FileNotFoundError`, so the `RecursionError` a `'[' * 100000` file makes `json.load`
raise is neither `OSError` nor `ValueError` and escapes every `(OSError, ValueError)`
guard downstream: `check_spawnable`'s careful `except (OSError, ValueError)`
(base.py:354 — "a marker we cannot read is not proof the last one is gone") never
fires and the exception escapes the spawn gate. The same file drives
`fake.py status` (:153-156, `except ValueError` only — its comment claims parity
with `claude_code/adapter.py status`, which catches `(OSError, ValueError)` at
:285), so a directory named `ended` also escapes the fake with `IsADirectoryError`
while the adapter returns `('exited', None)`.

The fix is a conversion, not a fourth `except` tuple: `read_json` converts
`RecursionError` to `ValueError`, the unreadable-marker meaning every existing
consumer already treats as fail-closed, and `fake.py status` widens its one
clause to `(OSError, ValueError)`, making the parity comment true. The adapter
file is NOT edited: its existing arm starts covering the case by itself once the
conversion lands — that no-edit is part of the point.

Specs/paths are built with the rig of `test_gaps_harnesses_base.py` (the `world`
home fixture; nothing is ever written outside `tmp_path`), handles with the rig
of the fake/adapter tests (`ProcessHandle` over a `tmp_path` directory, pid and
create time that name no live process). No process is ever started: the autouse
fixture booms at the spawn seam, and every handle carries `create_time=None` so
`status` never asks the OS about a pid. The `'[' * 100000` markers are written by
the tests themselves.
"""
import os

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base
from archeus.harnesses.claude_code import adapter as cc
from archeus.harnesses.fake import FakeHarness

DEEP = '[' * 100000          # json.load raises RecursionError on this, not ValueError


@pytest.fixture(autouse=True)
def _no_real_process(monkeypatch):
    """Nothing here may start a process or ask the OS about one: the spawn seam
    booms, and no create time is ever confirmed (the handles below also carry
    `create_time=None`, so `status` never reaches this seam at all)."""
    def boom(*args, **kwargs):
        raise AssertionError('a real detached process was started')
    monkeypatch.setattr(base.proc, 'spawn_detached', boom)
    monkeypatch.setattr(base.proc, 'process_create_time', lambda pid: None)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The home rig of test_gaps_harnesses_base.py: one machine directory under
    tmp_path, so ExecPaths/run_dir put every contract file there and nothing is
    written outside tmp_path."""
    home = str(tmp_path / 'home')
    work = str(tmp_path / 'work')
    for d in (home, work):
        os.makedirs(d, exist_ok=True)
    monkeypatch.setenv('HOME', home)
    monkeypatch.setenv('USERPROFILE', home)
    for name in ('TEMP', 'TMP'):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    monkeypatch.delenv('ARCHEUS_HOME', raising=False)
    return {'home': home, 'work': work}


def _spec(world, **kw):
    kw.setdefault('prompt', 'go')
    return base.ExecutionSpec(execution_id=ids.new_id('execution'),
                              workdir=world['work'], **kw)


def _write(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(data)


def _handle(exec_dir, pid=2 ** 22 + 7):
    """A handle for a process this Core did not start and cannot see: pid is
    free, create_time is None, so `status` goes straight to the `ended`
    tombstone (the rig of test_fix_harnesses_fake.py / the adapter's _handle)."""
    return base.ProcessHandle(ids.new_id('execution'), pid, None, str(exec_dir))


# ─────────────────────────── the spawn gate (RED today: RecursionError escapes)

def test_an_unparseably_deep_spawning_marker_refuses_the_spawn(world):
    """base.py:350-359: `check_spawnable` is the guard that keeps a second
    process off a live execution's files, and it says a marker we cannot read is
    NOT proof the last one is gone — but a `'[' * 100000` marker made `json.load`
    raise `RecursionError`, which is neither `OSError` nor `ValueError`, so the
    careful arm never fired and the exception escaped the spawn gate instead of
    the fail-closed `AlreadySpawned` every caller handles."""
    spec = _spec(world, process_seq=2)
    paths = base.ExecPaths(spec.execution_id)
    os.makedirs(paths.dir, exist_ok=True)
    _write(paths.spawning, DEEP)
    assert not os.path.exists(paths.ended)                   # no proof of an end
    with pytest.raises(base.AlreadySpawned):
        base.check_spawnable(spec)


# ─────────────────────────── the fake's status (RED today: the escape twins)

def test_a_directory_named_ended_is_no_readable_exit_for_the_fake(tmp_path):
    """fake.py:153-156: the comment claims parity with `claude_code/adapter.py
    status`, but the fake caught only `ValueError` while the adapter catches
    `(OSError, ValueError)` (:285). A directory named `ended` is exactly the
    case where the lie shows: the adapter answers `('exited', None)` and the
    fake escaped with `IsADirectoryError`."""
    d = tmp_path / 'exec-ended-dir'
    os.makedirs(os.path.join(str(d), 'ended'))
    assert FakeHarness().status(_handle(d)) == base.ProcStatus('exited', None)


def test_a_deeply_nested_ended_is_no_readable_exit_for_the_fake(tmp_path):
    """The same file as probe 4, on the fake: an `ended` tombstone no parser
    can finish is no readable exit — `('exited', None)`, whose manager's grace
    then charges the execution LOST. Today the `RecursionError` escapes the
    fake's `except ValueError` with the parity comment still claiming
    otherwise."""
    d = tmp_path / 'exec-ended-deep-fake'
    os.makedirs(str(d))
    _write(os.path.join(str(d), 'ended'), DEEP)
    assert FakeHarness().status(_handle(d)) == base.ProcStatus('exited', None)


def test_the_real_adapter_survives_the_same_marker(tmp_path):
    """claude_code/adapter.py:284-287 already catches `(OSError, ValueError)`
    around `base.read_json` (the corrupt-record probe of
    test_gaps_harnesses_claude_code_adapter.py:695-705), so the adapter needs
    NO edit: it starts answering `('exited', None)` for the deep file the moment
    `read_json` converts `RecursionError` to `ValueError`. Today it raises
    `RecursionError`; green after the base.py fix with the adapter file
    untouched — that no-edit is part of the point."""
    d = tmp_path / 'exec-ended-deep-adapter'
    os.makedirs(str(d))
    _write(os.path.join(str(d), 'ended'), DEEP)
    assert cc.ClaudeCodeAdapter(exe='claude').status(
        _handle(d)) == base.ProcStatus('exited', None)


# ─────────────────────────── GREEN controls (green both sides of the fix)

def test_read_json_reads_missing_as_none_and_a_good_marker_as_its_dict(world):
    """The two states the callers branch on must not move: a MISSING file is
    `None` (absent), a readable one is its dict. The conversion adds only the
    third state — unreadable is `ValueError`, never a crash."""
    paths = base.ExecPaths(ids.new_id('execution'))
    assert base.read_json(paths.spawning) is None            # missing: absent
    os.makedirs(paths.dir, exist_ok=True)
    _write(paths.spawning, '{"process_seq": 1}')
    assert base.read_json(paths.spawning) == {'process_seq': 1}


def test_a_well_formed_marker_with_an_end_lets_the_resume_pass(world):
    """base.py:353-359 happy path: the marker names process `seq - 1` and its
    `ended` tombstone exists — proof the last process is gone — so
    `check_spawnable` must NOT raise. The fix must not turn fail-closed into
    refuse-everything."""
    spec = _spec(world, process_seq=2)
    paths = base.ExecPaths(spec.execution_id)
    os.makedirs(paths.dir, exist_ok=True)
    _write(paths.spawning, '{"execution_id": "%s", "process_seq": 1}'
           % spec.execution_id)
    _write(paths.ended, '{"exit_code": 0}')
    base.check_spawnable(spec)                                # no raise


@pytest.mark.parametrize('flavour', ['ended-absent', 'marker-is-directory',
                                     'ended-dir-stale-marker'])
def test_check_spawnable_still_refuses_every_unreadable_or_short_marker(world,
                                                                         flavour):
    """base.py:354-359, the fail-closed side, already true today and it must
    stay true: a marker that cannot be read at all (a directory: the `OSError`
    arm), a marker naming the wrong generation (its `ended` being a directory
    changes nothing — `os.path.exists` is the contract's test), and a good
    marker with no tombstone are all "a process may still exist", i.e.
    `AlreadySpawned`, never a pass and never another exception. (A MISSING
    marker with a tombstone is the legal resume case above — `read_json`
    answers None, `{}` claims process 1 as the predecessor — so it is not a
    flavour here.)"""
    spec = _spec(world, process_seq=2)
    paths = base.ExecPaths(spec.execution_id)
    os.makedirs(paths.dir, exist_ok=True)
    if flavour == 'ended-absent':
        _write(paths.spawning, '{"process_seq": 1}')         # good marker...
    elif flavour == 'marker-is-directory':
        os.makedirs(paths.spawning)                          # open() -> OSError
        _write(paths.ended, '{"exit_code": 0}')
    elif flavour == 'ended-dir-stale-marker':
        _write(paths.spawning, '{"process_seq": 5}')         # not seq - 1 == 1
        os.makedirs(paths.ended)
    with pytest.raises(base.AlreadySpawned):
        base.check_spawnable(spec)
