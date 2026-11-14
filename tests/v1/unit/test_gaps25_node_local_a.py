"""T-1754 — round-28 gap probes for `archeus/node/local.py` (LocalNode), the branches no
test in `tests/v1` pins after a grep of the symbols and the existing gaps files
(`test_gaps2_node_local_d.py`, `test_gaps19_node_local_checkout_a.py`,
`test_gaps_node_local_a.py`, `test_gaps14_node_local_a.py`, `test_long_paths.py`).

Probes, highest risk first (each test's docstring names the mutation it catches):

1  local.py:901-905    `kill` — an adapter stop that fails with something other than
                       StopRefused propagates; it is never read as 'gone' or 'killed'.
2  local.py:894-898    `kill` — a child Core holds whose process already exited is not
                       cancelled; the kill falls through to the recorded-identity path.
3  local.py:795-797    `spawn` — a spec that already carries an isolation plan is not
                       asked for a second one, and its facts reach the registry line.
4  local.py:795-800    `spawn` — the isolation request is made on a resume as well as a
                       first start, before the adapter's `resume` is called.
5  local.py:1705-1708  `seed_workspace` — a seed target that already exists is refused
                       before the store is opened or any Git runs (never adopted).
6  local.py:72-76      `check_worktree_path` — a `.git` path exactly at GIT_DIR_MAX is
                       accepted; one character more is the PathTooLong refusal.
7  local.py:1190-1191  `add_worktree` — an existing directory is returned as this
                       execution's own without running Git or the length check.
8  local.py:1212-1218  `remove_worktree` — when Git gives no listing (None), nothing is
                       removed and the answer is False.

No strict xfail: every probe asserts behaviour the source already has, and the premise
in each docstring matches the code read end to end. Fixtures: `archeus_home` (autouse,
conftest.py:34) points ARCHEUS_HOME at tmp_path, so the registry and the execution
directories land in the test's own temp tree. The OS process layer is faked at
`claude_sessions.proc` (create time read, tree kill trapped), the harness adapter is a
fake with start/resume/stop, and the isolation authority is a fake child table. Git is
faked at `local._project_git` / `local._project_git_text`. Nothing starts a process, no
network, no real home directory.
"""

import dataclasses
import os
from types import SimpleNamespace

import pytest

from claude_sessions import proc

from archeus.core.domain import ids
from archeus.harnesses import base
from archeus.infra.paths import ExecPaths
from archeus.node import local as L
from archeus.node.local import LocalNode

PID = 424242
CREATION = 'ct-recorded-1'


def new_id():
    return ids.new_id('execution')


class FakeLaunch:
    """An isolated child Core holds: pid, poll, cancel, reason."""

    def __init__(self, pid, log, exit_code=None):
        self.pid = pid
        self.reason = None
        self.exit_code = exit_code
        self.ends = []
        self.log = log

    def poll(self):
        return self.exit_code

    def cancel(self, reason):
        self.log.append(('cancel', reason, self.pid))
        self.ends.append(reason)
        if self.reason is None:
            self.reason = reason
        return self.reason


class FakePlan:
    def facts(self):
        return {'isolated': True, 'ac_sid': 'S-1-15-3-9-synthetic', 'job': 'core-held'}


class FakeAuthority:
    def __init__(self, log):
        self.log = log
        self.children = {}
        self.plans = []
        self.noted = []

    def fence(self, execution_id):
        return None

    def teardown(self, execution_id, *, reason=''):
        return {}

    def record(self, execution_id):
        return None

    def note_failure(self, spec, err):
        self.noted.append(err)

    def request_for(self, spec):
        self.plans.append(spec)
        return FakePlan()


class FakeAdapter:
    id = 'fake-harness'

    def __init__(self, handle, stop_raises=None):
        self.handle = handle
        self.stop_raises = stop_raises
        self.starts = []
        self.resumes = []
        self.stops = []

    def start(self, spec):
        self.starts.append(spec)
        return self.handle

    def resume(self, spec, resume_state):
        self.resumes.append((spec, resume_state))
        return self.handle

    def stop(self, handle, *, grace_s=0.0):
        self.stops.append((handle, grace_s))
        if self.stop_raises is not None:
            raise self.stop_raises


@pytest.fixture
def os_procs(monkeypatch):
    """The OS process layer: the create time is answered from a knob, and a real tree
    kill is a failure, never a call."""
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: CREATION)

    def no_tree_kill(pid, ct):
        raise AssertionError('the real tree kill was reached: %r' % ((pid, ct),))

    monkeypatch.setattr(proc, 'kill_pid_tree', no_tree_kill)


def _handle(eid, pid=PID):
    return base.ProcessHandle(eid, pid, CREATION, str(ExecPaths(eid).dir))


def _spawn_lines(eid):
    return [row for row in LocalNode.registry()
            if row.get('op') == 'spawn' and row.get('execution_id') == eid]


# probe 1: local.py:901-905
def test_a_stop_that_fails_for_another_reason_propagates_and_is_never_read_as_gone(
        os_procs):
    """Catch: `except base.StopRefused` widened to `except Exception: return 'gone'`
    turns a real stop failure into a clean end, and the execution is reported stopped
    while its process still runs. The stop must surface to the caller."""
    log = []
    node = LocalNode(isolation=FakeAuthority(log))
    eid = new_id()
    handle = _handle(eid)
    adapter = FakeAdapter(handle, stop_raises=OSError('access denied'))

    with pytest.raises(OSError, match='access denied'):
        node.kill(adapter, handle, reason='estop')

    assert adapter.stops == [(handle, 0.0)]
    assert log == []


# probe 2: local.py:894-898
def test_a_child_that_already_exited_is_not_cancelled_and_the_identity_path_decides(
        os_procs):
    """Catch: dropping `child.poll() is None` from `_running` cancels a child that has
    already ended, and the kill reports 'killed' for a process that no longer runs
    while the live path (adapter stop on the recorded identity) is skipped."""
    log = []
    authority = FakeAuthority(log)
    node = LocalNode(isolation=authority)
    eid = new_id()
    exited = FakeLaunch(PID, log, exit_code=0)
    authority.children[(eid, 1)] = exited
    handle = _handle(eid)
    adapter = FakeAdapter(handle)

    assert node.kill(adapter, handle, reason='estop') == 'killed'

    assert exited.ends == [] and log == []           # the exited child was not cancelled
    assert adapter.stops == [(handle, 0.0)]           # the recorded identity was stopped


# probe 3: local.py:795-797
def test_a_spec_that_already_carries_an_isolation_plan_is_not_asked_for_another(
        tmp_path, os_procs):
    """Catch: removing the `spec.isolation is None` guard asks the authority for a second
    plan, so the process starts under a plan Core did not make for this spawn. The
    registry line must carry the facts of the plan the spec already had."""
    log = []
    authority = FakeAuthority(log)
    node = LocalNode(isolation=authority)
    eid = new_id()
    handle = _handle(eid)
    adapter = FakeAdapter(handle)
    own = FakePlan()
    spec = base.ExecutionSpec(execution_id=eid, prompt='go', workdir=str(tmp_path))
    spec = dataclasses.replace(spec, isolation=own)

    got = node.spawn(adapter, spec, isolated=True)

    assert got is handle
    assert authority.plans == []
    assert adapter.starts == [spec] and adapter.starts[0].isolation is own
    (line,) = _spawn_lines(eid)
    assert line['ac_sid'] == 'S-1-15-3-9-synthetic' and line['isolated'] is True


# probe 4: local.py:795-800
def test_a_resumed_isolated_spawn_takes_its_plan_before_the_adapter_resumes(tmp_path,
                                                                            os_procs):
    """Catch: moving `_isolate` below the start/resume choice, or applying it only to
    `adapter.start`, sends a resumed isolated process out without a plan. The resume
    must get the plan Core requested, and the first start must not be asked again."""
    log = []
    authority = FakeAuthority(log)
    node = LocalNode(isolation=authority)
    eid = new_id()
    handle = _handle(eid)
    adapter = FakeAdapter(handle)
    spec = base.ExecutionSpec(execution_id=eid, prompt='go', workdir=str(tmp_path))

    node.spawn(adapter, spec, isolated=True, resume_state={'session': 's1'})

    assert adapter.starts == []
    assert len(adapter.resumes) == 1
    resumed_spec, state = adapter.resumes[0]
    assert state == {'session': 's1'}
    assert isinstance(resumed_spec.isolation, FakePlan)
    assert authority.plans == [spec]


# probe 5: local.py:1705-1708
def test_a_seed_target_that_already_exists_is_refused_before_the_store_is_opened(
        monkeypatch):
    """Catch: moving the `_present` check after `store_open` or the Git reads, or letting
    a present workspace be adopted, lets a second seed run over an existing workspace.
    The refusal must come before anything else reads the store."""
    eid = new_id()
    work = ExecPaths(eid).work
    os.makedirs(work)

    def no_store(*a, **k):
        raise AssertionError('the store was opened for a seed whose target exists')

    monkeypatch.setattr(LocalNode, 'store_open', staticmethod(no_store))
    monkeypatch.setattr(LocalNode, 'store_git', staticmethod(no_store))

    with pytest.raises(L.StoreError, match='a seed target that already exists'):
        LocalNode.seed_workspace('project-1', eid, 'a' * 40, 'archeus/task-1', workdirs=None)

    assert os.path.isdir(work)


# probe 6: local.py:69-76
def test_a_git_dir_exactly_at_the_cap_is_accepted_and_one_more_character_is_refused(
        tmp_path, monkeypatch):
    """Catch: `>=` for `>` in check_worktree_path refuses a worktree Git would accept
    at the boundary; `>` for `>=` lets through one a character past Git's limit. The
    length measured is that of the `.git` path under the absolute worktree path."""
    base_dir = os.path.abspath(str(tmp_path))
    cap = len(os.path.join(base_dir, '.git')) + 10      # past the temp root, so both sides exist
    monkeypatch.setattr(L, 'GIT_DIR_MAX', cap)

    def path_with_git_length(n):
        probe = os.path.join(base_dir, 'w')
        extra = n - len(os.path.join(os.path.abspath(probe), '.git'))
        path = os.path.join(base_dir, 'w' * (1 + extra))
        assert len(os.path.join(os.path.abspath(path), '.git')) == n
        return path

    L.check_worktree_path(path_with_git_length(cap))

    with pytest.raises(L.PathTooLong, match='needs a .git path of %d characters' % (cap + 1)):
        L.check_worktree_path(path_with_git_length(cap + 1))


# probe 7: local.py:1190-1191
def test_an_existing_worktree_directory_is_returned_without_git_or_the_length_check(
        tmp_path, monkeypatch):
    """Catch: moving the `isdir` return below the length check or the `git worktree add`
    call makes a restart re-run Git over a directory this execution already made, and
    a too-long path is refused on a retry that must be a no-op."""
    monkeypatch.setattr(L, 'GIT_DIR_MAX', 10)

    def no_git(*a, **k):
        raise AssertionError('git ran for a worktree directory that already exists')

    monkeypatch.setattr(L, '_project_git', no_git)
    path = str(tmp_path / 'made-before-restart')
    os.makedirs(path)

    assert LocalNode.add_worktree(str(tmp_path), path, 'task.key', base='main') == path


# probe 8: local.py:1212-1218
def test_a_missing_git_listing_removes_nothing_and_answers_not_listed(tmp_path,
                                                                      monkeypatch):
    """Catch: a `None` listing read as an empty or matching one (for example `in ''`
    treated as present) issues `worktree remove --force` on a path Git never listed,
    which can delete a directory Core did not make. No listing means no removal."""
    calls = []

    def no_git(root, args, *a, **k):
        calls.append(list(args))
        return None

    monkeypatch.setattr(L, '_project_git_text', no_git)
    path = str(tmp_path / 'wt')

    assert LocalNode.remove_worktree(str(tmp_path), path) is False
    assert calls == [['worktree', 'list', '--porcelain']]
