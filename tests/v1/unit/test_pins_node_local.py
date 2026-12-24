"""T-409 — pins for the security-relevant conditions of `archeus/node/local.py` that no
existing test would catch.

Every row below is a condition that was read in the source, searched for in the whole
`tests/` tree, and found missing: deleting, inverting or loosening it leaves the current
suite green (the verdict table, naming the test that already covers each of the other
conditions, is in the card's report). Each refusal therefore sits beside its positive
control, so no row can pass vacuously.

1  local.py:1102-1104 `pending_requests` — a request file is Core's sequence number as
   `respond()` writes it. `'007'`, `'01'`, `'+5'`, `'-6'`, `'0x7'` and `'4.req.JSON'` are
   the execution's own choice of name and must be neither read nor answered as another
   execution's request. (`head == str(int(head))` or `head.isascii()` deleted: green.)
2  local.py:995-999  `unended` — a spawn line whose `execution_id` is not a non-empty
   string is skipped, never handed to the e-stop: its pid is not Core's to end. (The
   `isinstance`/truthiness guard deleted: green, and the malformed line's pid is killed.)
3  local.py:950-953  `_registry` — a line appended after a torn tail (the crash case)
   starts on its own line, so the e-stop still reads the record before it. (The
   `text = '\\n' + text` fixup deleted: green, and two records merge into one corrupt line.)
4  local.py:2164-2165 `_outside_executions` — one path passed where a collection of
   workdirs is meant is refused: a string iterates into characters and a generator is
   empty the second time round, and either way no execution area is checked at all.
5  local.py:1548-1553 `store_git` — `NoSuchRevision` is answered only by a *silent*
   failing `rev-parse`; `-q` on another subcommand, or a `rev-parse` that was not run
   silent, is an ordinary `StoreError`. (Either clause of the `if` loosened: green.)
6  local.py:1436-1437 `run_check` — a timeout of zero or less is refused before the
   output folder is made and before a child is created; the watchdog would otherwise
   fire the instant the check begins. (`timeout <= 0` loosened to `timeout < 0`: green.)
7  local.py:681 `_read_back_step` — the owned-resource read-back verifies only `True` or
   a non-empty list/tuple of what is still owned; an empty list, or a tuple when only
   `list` is trusted, is no verification and the end is never clean. (`and answer`
   deleted, or `(list, tuple)` narrowed to `list`: green.)
8  local.py:480-481 `_resource_record` — a read-back that is not a dict holding exactly
   the keys `applied` and `observed` is refused as malformed, and is never unpacked into
   the ownership record the ledger seals before the resume. (Either half deleted: green.)
9  local.py:1210-1212 `end_state` — an untracked path holding a newline is refused: the
   NUL-separated list cannot be split back out, and a digest of a mis-split untracked
   set is a boundary check that passes on a state nobody measured.

Nothing here starts a process, a Git, a thread, a socket or a sleep. Every OS call is
answered in-process at the seam the existing tests already fake (`proc.git`, `proc.run`,
`subprocess.Popen`, `shutil.which`/`_git_exe`, `_project_git`, `_project_git_text`), and an
autouse guard trips if a row forgets one. Fixtures are bytes with explicit newlines, every
path comes from `tmp_path`, no name holds a reserved character or a newline, and no
expectation reads an operating system's error wording.
"""

import hashlib
import json
import os
import subprocess
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.infra import paths
from archeus.node import local, mxc_ledger, staging

#: the executable every pin record names: resolved, never started
GIT = os.path.join(os.path.abspath(os.sep), 'fake', 'git', 'cmd',
                   'git.exe' if os.name == 'nt' else 'git')
#: the version string a pin record holds where Git is never started
VERSION = 'git version 2.50.0'
#: what a process creation time reads as, for the fake child nobody started
CREATE_TIME = 1750000000


@pytest.fixture(autouse=True)
def no_real_os_call(monkeypatch):
    """This module's own guard: nothing in it may reach Git, a child or the process
    table. A row that wants one installs its own fake over these, which monkeypatch
    lets it do; anything it forgets trips here instead of running something on the
    machine that reviews this file."""
    def boom(*a, **k):
        raise AssertionError('a real OS call was reached: %r %r' % (a[:1], sorted(k)))
    for name in ('git', 'run', 'kill_tree', 'kill_pid_tree', 'spawn_terminal',
                 'spawn_detached', 'pid_alive', 'process_create_time'):
        monkeypatch.setattr(local.proc, name, boom)
    monkeypatch.setattr(subprocess, 'Popen', boom)
    monkeypatch.setattr(subprocess, 'run', boom)
    monkeypatch.setattr(local.shutil, 'which', lambda name: GIT)
    local._git_exe.cache_clear()
    local._VERSION.clear()
    local._VERSION[GIT] = VERSION
    yield
    local._VERSION.clear()
    local._git_exe.cache_clear()


def _write(path, payload):
    with open(path, 'wb') as handle:
        handle.write(json.dumps(payload).encode('utf-8'))


# ── 1: the mailbox reads only the names respond() writes ─────────────────────

def test_pending_requests_keeps_the_canonical_sequence_names(tmp_path):
    """local.py:1102-1104. The execution chooses the file names in `req/`; only the
    sequence as `respond()` writes it — ASCII decimal, no padding, no sign, no prefix —
    is a request Core may answer. `'007.req.json'` read as 7 would be judged, and
    answered, in place of the execution's real seventh request."""
    eid = ids.new_id('execution')
    box = paths.ExecPaths(eid).req
    os.makedirs(box)
    _write(os.path.join(box, '7.req.json'), {'nonce': 'n7', 'ask': 'go'})
    # every one of these names a different number, or no number at all, to the execution
    for junk in ('007.req.json', '01.req.json', '+5.req.json', '-6.req.json',
                 '4.req.JSON', '0x7.req.json', 'req.json', '7.json', '7.req.jsonx'):
        _write(os.path.join(box, junk), {'nonce': 'junk', 'ask': 'other'})
    assert local.LocalNode.pending_requests(eid) == [(7, {'nonce': 'n7', 'ask': 'go'})]


def test_a_junk_request_name_gets_no_answer_of_its_own(tmp_path):
    """The same gate from the other side: answering the one real request writes one
    answer file, named by the canonical sequence. The junk-named request is still
    unanswered, and `pending_requests` still reports it as nothing."""
    eid = ids.new_id('execution')
    box = paths.ExecPaths(eid).req
    os.makedirs(box)
    _write(os.path.join(box, '9.req.json'), {'nonce': 'n9'})
    _write(os.path.join(box, '09.req.json'), {'nonce': 'n9-junk'})
    pending = local.LocalNode.pending_requests(eid)
    assert [seq for seq, _request in pending] == [9]
    local.LocalNode.respond(eid, 9, pending[0][1], 'deny', 'pinned')
    assert sorted(os.listdir(paths.ExecPaths(eid).res)) == ['9.res.json']
    assert local.LocalNode.pending_requests(eid) == []


# ── 2: the registry's spawn lines the e-stop may act on ─────────────────────

def _registry_text(lines):
    return ''.join(json.dumps(line, sort_keys=True) + '\n' for line in lines)


def _registry_file(text):
    os.makedirs(paths.run_dir(), exist_ok=True)
    with open(paths.processes_registry(), 'wb') as handle:
        handle.write(text)


def test_unended_ends_only_the_processes_whose_owner_is_named(tmp_path):
    """local.py:995-999. The e-stop ends what `unended` returns. A spawn line whose
    `execution_id` is a number, null, empty or a list names no execution of ours, so
    its pid is not Core's to end: the line is skipped, and the good line beside it —
    and only it — is kept."""
    mine, other = ids.new_id('execution'), ids.new_id('execution')
    _registry_text_lines = [
        {'op': 'spawn', 'execution_id': mine, 'process_seq': 1, 'pid': 4100},
        {'op': 'spawn', 'execution_id': 42, 'process_seq': 1, 'pid': 4101},
        {'op': 'spawn', 'execution_id': None, 'process_seq': 1, 'pid': 4102},
        {'op': 'spawn', 'execution_id': '', 'process_seq': 1, 'pid': 4103},
        {'op': 'spawn', 'execution_id': ['e'], 'process_seq': 1, 'pid': 4104},
        {'op': 'spawn', 'execution_id': other, 'process_seq': 2, 'pid': 4105},
        {'op': 'end', 'execution_id': other, 'process_seq': 2},
    ]
    _registry_file(_registry_text(_registry_text_lines).encode('utf-8'))
    kept = local.LocalNode.unended()
    assert [(r['execution_id'], r['process_seq'], r['pid']) for r in kept] == [
        (mine, 1, 4100)]


def test_unended_answers_for_a_spawn_line_with_no_end_line(tmp_path):
    """The control beside that gate: one spawn and its end, spelled the same way,
    leave nothing to end — the filter above is a filter on a list that does work."""
    mine = ids.new_id('execution')
    _registry_file(_registry_text([
        {'op': 'spawn', 'execution_id': mine, 'process_seq': 1, 'pid': 4200},
        {'op': 'end', 'execution_id': mine, 'process_seq': 1}]).encode('utf-8'))
    assert local.LocalNode.unended() == []


# ── 3: a registry that survived a crash mid-line ────────────────────────────

def test_a_torn_last_registry_line_starts_its_own_line(tmp_path):
    """local.py:950-953. The last write may have died halfway, leaving no newline. The
    next record must still begin a line of its own: without the fixup the two records
    merge into one corrupt line, and the e-stop loses the spawn it was meant to end."""
    mine = ids.new_id('execution')
    spawn = {'op': 'spawn', 'execution_id': mine, 'process_seq': 1, 'pid': 4300}
    os.makedirs(os.path.dirname(paths.processes_registry()), exist_ok=True)
    with open(paths.processes_registry(), 'wb') as handle:
        handle.write(json.dumps(spawn, sort_keys=True).encode('utf-8'))   # torn: no \n
    local.LocalNode()._registry({'op': 'end', 'execution_id': mine, 'process_seq': 1})
    assert [row['op'] for row in local.LocalNode.registry()] == ['spawn', 'end']
    assert local.LocalNode.unended() == []


def test_a_record_after_a_whole_line_adds_only_a_newline(tmp_path):
    """The same seam with nothing torn: the tail is a newline, so the new record is
    appended as it stands — the fixup must not learn to write blank lines of its own."""
    mine = ids.new_id('execution')
    node = local.LocalNode()
    node._registry({'op': 'spawn', 'execution_id': mine, 'process_seq': 1, 'pid': 4301})
    node._registry({'op': 'end', 'execution_id': mine, 'process_seq': 1})
    with open(paths.processes_registry(), 'rb') as handle:
        raw = handle.read()
    assert raw.count(b'\n') == 2 and b'\n\n' not in raw
    assert [row['pid'] for row in local.LocalNode.registry() if row['op'] == 'spawn'] == [4301]


# ── 4: one path where a collection of workdirs is meant ─────────────────────

@pytest.mark.parametrize('workdirs', [
    pytest.param(os.path.join('C:', os.sep, 'recorded', 'workdir'), id='one-windows-style-path'),
    pytest.param('/recorded/workdir', id='one-posix-path'),
    pytest.param(b'recorded', id='one-bytes-path'),
    pytest.param((p for p in ['recorded']), id='an-iterated-once-generator'),
])
def test_a_single_path_for_workdirs_is_refused(workdirs):
    """local.py:2164-2165. `workdirs` is the collection Core read from its database. A
    bare string iterates into single characters and a generator is spent the second
    time round: either way the area list comes out empty and a store call could be
    pointed at a running execution's own directory and pass. It is refused by shape."""
    with pytest.raises(local.StoreError, match='collection of paths'):
        local._outside_executions([os.path.join(str(paths.archeus_home()), 'store.git')],
                                  workdirs)


def test_a_collection_of_workdirs_is_accepted(tmp_path):
    """The control: the same path as an element of a list is a collection, is checked,
    and — being neither Core's run/, nor its worktrees, nor a recorded workdir — is
    allowed through. An empty entry names nothing and is skipped."""
    local._outside_executions(
        [os.path.join(str(tmp_path), 'store.git')],
        [os.path.join(str(tmp_path), 'recorded-workdir'), ''])


def test_a_workdir_inside_a_recorded_area_is_refused():
    """And the check is not only its shape: a store path inside one of the *workdirs*
    it was given is refused, which is the answer the guard above exists to protect."""
    home = str(paths.archeus_home())
    with pytest.raises(local.StoreError, match='inside an execution area'):
        local._outside_executions([os.path.join(home, 'run', 'store.git')], [home])


# ── 5: only a silent failing rev-parse is "no such revision" ────────────────

@pytest.mark.parametrize('args,kind', [
    pytest.param(['rev-parse', '--verify', '-q', 'c' * 40], local.NoSuchRevision,
                 id='silent-rev-parse'),
    pytest.param(['rev-parse', '--verify', 'c' * 40], local.StoreError,
                 id='rev-parse-not-run-silent'),
    pytest.param(['cat-file', '-q', 'blob', 'c' * 40], local.StoreError,
                 id='silent-but-not-rev-parse'),
])
def test_no_such_revision_is_answered_only_by_a_silent_rev_parse(tmp_path, args, kind,
                                                                monkeypatch):
    """local.py:1548-1553. A caller that cannot find a revision is told so only when the
    subcommand is `rev-parse` and it was run silent with nothing said. A `-q` on
    `cat-file`, or a `rev-parse` that was not run silent, is a store fault: swallowing
    it as "no such revision" turns a broken store into a clean empty answer for
    whatever is checking that a commit exists."""
    asked = []
    def run(argv, **kwargs):
        asked.append((list(argv), kwargs))
        return SimpleNamespace(returncode=1, stdout='', stderr='')
    monkeypatch.setattr(local.proc, 'run', run)      # the autouse guard, replaced on purpose
    store = os.path.join(str(tmp_path), 'store.git')
    with pytest.raises(kind) as got:
        local.LocalNode.store_git('trusted', args, workdirs=(), git_dir=store)
    assert isinstance(got.value, local.StoreError)
    assert isinstance(got.value, local.NoSuchRevision) is (kind is local.NoSuchRevision)
    assert len(asked) == 1 and asked[0][0][-len(args):] == args
    assert asked[0][1]['stdin'] is None


def test_a_revision_that_resolves_is_the_answer_unchanged(tmp_path, monkeypatch):
    """The control beside that gate: the same silent `rev-parse`, succeeding, returns
    its stdout whole — the three rows above refuse an answer, not the call."""
    def run(argv, **kwargs):
        return SimpleNamespace(returncode=0, stdout='%s\n' % ('c' * 40), stderr='')
    monkeypatch.setattr(local.proc, 'run', run)
    store = os.path.join(str(tmp_path), 'store.git')
    assert local.LocalNode.store_git(
        'trusted', ['rev-parse', '--verify', '-q', 'HEAD'], workdirs=(),
        git_dir=store) == '%s\n' % ('c' * 40)


def test_a_call_the_mode_does_not_allow_never_reaches_git(tmp_path, monkeypatch):
    """The line before the gate: the allowlist is read off the mode, and a subcommand
    outside it is refused with no call at all — `rev-parse` is `trusted`'s to make and
    `base`'s alone, so the rows above cannot be reached from another mode either."""
    asked = []
    monkeypatch.setattr(local.proc, 'run', lambda argv, **kwargs: asked.append(argv) or (
        SimpleNamespace(returncode=0, stdout='', stderr='')))
    with pytest.raises(local.StoreError, match='not a base call'):
        local.LocalNode.store_git('base', ['cat-file', '-q', 'blob', 'c' * 40],
                                  workdirs=(), git_dir=os.path.join(str(tmp_path), 's.git'))
    assert asked == []


# ── 6: a check with no time to run ───────────────────────────────────────────

@pytest.mark.parametrize('timeout', [pytest.param(0, id='zero'),
                                     pytest.param(-1, id='negative'),
                                     pytest.param(0.0, id='zero-float')])
def test_a_check_without_time_is_refused_before_anything(tmp_path, timeout):
    """local.py:1436-1437. `run_check`'s watchdog fires at `timeout`; with zero or less
    it fires the instant the child is created, and every check the node runs is
    reported as a timeout that never had a chance to fail. Refused before the output
    folder exists and before a process is created."""
    out = os.path.join(str(tmp_path), 'checks', '1.out')
    with pytest.raises(ValueError, match='finite, positive timeout'):
        local.LocalNode.run_check(str(tmp_path), ['the-project-tool'], timeout=timeout,
                                  out_path=out)
    assert not os.path.exists(os.path.dirname(out))


# ── the MXC harness: one launch, everything injected ────────────────────────

class Policy:
    def __init__(self, raw):
        self.raw = raw


class Backend:
    """The injected transport this file needs: it compiles the policy the launch is
    asked to compile and spawns a child nobody started, calling the ledger seam exactly
    as the native backend does — after membership is verified, before the resume."""

    def __init__(self, workspace, readonly):
        self.raw = {'version': '1.0.0', 'containment': 'fixture-tier',
                    'filesystem': {'readwritePaths': [workspace],
                                   'readonlyPaths': list(readonly), 'deniedPaths': []}}
        self.calls = []

    def compile_policy(self, *, workspace, readonly, denied, cwd, command_line, env,
                       timeout_ms, ui, egress, proxy_url, capabilities=None):
        assert ui is False and egress == 'deny' and proxy_url is None
        self.calls.append('compile')
        return Policy(self.raw)

    def spawn(self, policy, *, exe, job, before_resume=None):
        child = SimpleNamespace(pid=4400, create_time=CREATE_TIME, terminate=lambda: None,
                                close=lambda: None, poll=lambda: None)
        self.calls.append(('spawn', exe, job))
        if before_resume is not None:
            before_resume(child)
        return child


class Boundary:
    """Core's held Job as this file reads it: it ends the tree when asked and reports
    no member, which is what a quiescent end needs and nothing more."""

    def __init__(self, count=0):
        self.terminated, self.counts = [], []
        self.count = count

    def terminate_job(self, job):
        self.terminated.append(job)

    def job_active_processes(self, job):
        self.counts.append(job)
        return self.count


class Fixture:
    """One launch's world inside the run's temp area: a staged fake SDK, the two
    directories the policy grants, a ledger of its own, and a clock and a pause that
    never sleep. The ledger and its journal are handed over before the launch is
    started, which is the only order either means anything in."""

    def __init__(self, root):
        self.sdk = root / 'sdk'
        (self.sdk / 'bin' / 'x64').mkdir(parents=True)
        (self.sdk / 'package.json').write_text(json.dumps(
            {'name': staging.MXC_PACKAGE, 'version': staging.MXC_VERSION}), encoding='utf-8')
        (self.sdk / staging.MXC_EXE).write_bytes(b'the fake launcher')
        self.pins = {rel: hashlib.sha256((self.sdk / rel).read_bytes()).hexdigest()
                     for rel in ('package.json', staging.MXC_EXE)}
        self.work = str(root / 'work')
        os.mkdir(self.work)
        self.runtime = str(root / 'runtime')
        os.mkdir(self.runtime)
        self.ledger = mxc_ledger.Ledger(str(root / 'ledger'))
        self.execution_id = 'exec_pin'

    def launch(self, boundary=True, **over):
        args = dict(backend=Backend(self.work, (self.runtime,)), sdk_root=str(self.sdk),
                    pins=self.pins, outcome=lambda process: 0, workspace=self.work,
                    readonly=(self.runtime,), cwd=self.work,
                    command_line='fixture command', timeout_ms=1000,
                    execution_id=self.execution_id, clock=lambda: 0.0,
                    pause=lambda seconds: None, quiescence_wait=0.0)
        args.update(over)
        launch = local.MxcLaunch(**args)
        launch.ledger = self.ledger
        launch.journal = mxc_ledger.journal_name(self.execution_id, 1)
        if boundary is not None:
            launch.boundary = Boundary() if boundary is True else boundary
            launch._end_job = launch.boundary.terminate_job
        else:
            launch.boundary = None
        return launch

    def started(self, **over):
        """A launch past the durable ownership record: intent, then ownership, on file."""
        launch = self.launch(**over)
        launch.start(job='caller-owned-job')
        return launch

    def records(self):
        journal = mxc_ledger.journal_name(self.execution_id, 1)
        data = self.ledger.journals().get(journal, b'')
        rows, invalid = mxc_ledger.read_records(data, journal)
        assert not invalid, 'the harness wrote a record the ledger cannot read back'
        return rows


@pytest.fixture
def mxc(tmp_path):
    return Fixture(tmp_path / 'mxc-world')


# ── 7: a read-back that names nothing verifies nothing ───────────────────────

def test_only_an_answer_that_names_the_resources_reads_as_a_verification(mxc):
    """local.py:681. The read-back is what turns an end from a quarantine into a
    completion, and it verifies `True` or a non-empty list or tuple of what is still
    owned. An empty list is the reader saying nothing, and a tuple is as good an answer
    as a list: both halves are settled here so neither is a guess."""
    launch = mxc.started()
    seen = []
    launch.resource_reader = lambda journal, owner: (seen.append((journal, owner['op'])),
                                                     True)[1]
    assert launch._read_back_step(launch.journal) is True
    owned = ['the runtime directory', 'the job object']
    for answer in (owned, tuple(owned)):
        launch.resource_reader = lambda journal, owner, answer=answer: answer
        assert launch._read_back_step(launch.journal) == answer
    for answer in (False, None, 1, 'absent', [], (), {}, ''):
        launch.resource_reader = lambda journal, owner, answer=answer: answer
        assert launch._read_back_step(launch.journal) is None, repr(answer)
    assert seen == [(launch.journal, 'ownership')]        # the returned ownership, not the grants


def test_an_end_whose_reader_names_nothing_is_never_clean(mxc):
    """local.py:681 where it costs something. The Job is empty and the reader is the
    only other thing standing between this end and a clean one: an answer of `[]` names
    no resource, verifies nothing, and the journal's last record must be a quarantine,
    not a completion. Without the `and answer` half of the condition the empty list is
    taken as "nothing is owned" and this same end is journalled clean."""
    launch = mxc.launch(resource_reader=lambda journal, owner: [])
    launch.start(job='caller-owned-job')
    state = launch.cancel(reason='host asked', outcome=0)
    assert launch.facts['quiescent'] is True            # the Job really did empty
    assert launch.facts['faults'] == {'read_back': 'unknown_ownership'}
    assert state['state'] == mxc_ledger.DEAD_UNVERIFIED
    ops = [row['op'] for row in mxc.records()]
    assert ops[-1] == 'quarantine' and 'completion' not in ops


def test_an_end_whose_reader_verifies_absence_is_the_clean_one(mxc):
    """The control beside that row: every other step of the ending went, and a reader
    that answers `True` is the only thing left — completion journalled, no quarantine.
    So the row above fails on the read-back and on nothing else."""
    launch = mxc.launch(resource_reader=lambda journal, owner: True)
    launch.start(job='caller-owned-job')
    state = launch.cancel(reason='host asked', outcome=0)
    assert launch.facts['faults'] == {} and launch.facts['quiescent'] is True
    assert state['state'] == mxc_ledger.DEAD_CLEAN
    ops = [row['op'] for row in mxc.records()]
    assert ops[-1] == 'completion' and 'quarantine' not in ops


# ── 8: the read-back that is not two facts ──────────────────────────────────

@pytest.mark.parametrize('facts', [
    pytest.param({'applied': []}, id='observed-missing'),
    pytest.param({'applied': [], 'observed': None, 'pid': 4400}, id='an-extra-key'),
    pytest.param({}, id='no-keys-at-all'),
    pytest.param(['applied', 'observed'], id='a-list-naming-the-two-keys'),
    pytest.param(None, id='nothing-at-all'),
    pytest.param('applied,observed', id='one-flat-string'),
])
def test_a_read_back_that_is_not_two_facts_is_refused_whole(mxc, facts):
    """local.py:480-481. The ownership record the ledger seals — the record the resume
    waits for and the e-stop reads — is built out of the read-back, so a read-back is
    taken only as a dict holding exactly `applied` and `observed`. Anything else is
    refused as malformed and is never unpacked into that record."""
    launch = mxc.launch()
    asked = []
    launch.readback = lambda child: asked.append(child) or facts
    child = SimpleNamespace(pid=4400, create_time=CREATE_TIME)
    with pytest.raises(staging.StageError, match='read-back is malformed'):
        launch._resource_record(child)
    assert len(asked) == 1                        # read once, then refused
    assert launch._resource is None               # nothing was taken as this launch's own
    assert mxc.records() == []                    # and nothing reached the journal


def _read_back_of(launch, child):
    """A well-formed read-back for this launch: the grants the policy was compiled with,
    applied as asked, and observed to match them. Built from the launch's own compiled
    policy so the control says nothing about a backend this file cannot run."""
    fs = launch.policy.raw['filesystem']
    grants = [{'resource': local.mxc_resource_id(path), 'access': access}
              for key, access in (('readwritePaths', 'rw'), ('readonlyPaths', 'ro'),
                                  ('deniedPaths', 'deny'))
              for path in fs.get(key, ())]
    return {'applied': [dict(grant) for grant in grants],
            'observed': {'backend': launch.policy.raw['containment'],
                         'tier': local._MXC_TIER, 'pid': child.pid,
                         'create_time': child.create_time,
                         'effective_grants': [dict(grant) for grant in grants],
                         'workload_identity': 'fixture-workload-identity',
                         'capability_sids': []}}


def test_a_read_back_of_exactly_two_facts_is_the_one_that_is_sealed(mxc):
    """The control beside that gate: the dict of exactly the two facts is accepted, and
    the ownership record the launch seals before the resume carries what it said — the
    same pid and creation time, the applied grants it returned, the observation read."""
    launch = mxc.launch()
    child = SimpleNamespace(pid=4400, create_time=CREATE_TIME)
    launch.readback = lambda seen: _read_back_of(launch, child)
    launch._record_intent()
    launch._record_ownership(child)
    rows = mxc.records()
    assert [row['op'] for row in rows] == ['intent', 'ownership']
    assert rows[-1]['pid'] == 4400 and rows[-1]['create_time'] == CREATE_TIME
    assert sorted(grant['access'] for grant in rows[-1]['applied']) == ['ro', 'rw']
    assert rows[-1]['observed']['workload_identity'] == 'fixture-workload-identity'


# ── 9: an untracked path with a newline in it ───────────────────────────────

def _reads(answers, seen):
    """`_project_git` and `_project_git_text` answered per subcommand, nothing started.
    `end_state` prefixes every call with `--no-optional-locks`, so the subcommand is the
    argument after it."""
    def answer(prefix, args, **kwargs):
        sub = args[1] if args[0] == '--no-optional-locks' else args[0]
        seen.append((sub, list(args), kwargs))
        if sub not in answers:
            raise AssertionError('end_state asked for %r, which this row did not offer' % sub)
        return answers[sub]
    return (lambda root, args, timeout=60, stdin=None, max_bytes=None: answer(None, args,
                                                                               stdin=stdin),
            # no repository inside
            lambda root, args, timeout=60: '' if args == ['ls-files', '--stage', '-z']
            else answer(None, args))


def _state(head, diff, others):
    return {'rev-parse': SimpleNamespace(returncode=0, stdout='%s\n' % head, stderr=''),
            'diff': SimpleNamespace(returncode=0, stdout=diff, stderr=''),
            'ls-files': SimpleNamespace(returncode=0, stdout=others, stderr='')}


HEAD, DIFF = 'e' * 40, 'diff --git a/a.py b/a.py\n'


def test_an_untracked_path_holding_a_newline_is_no_state(monkeypatch, tmp_path):
    """local.py:1210-1212. `end_state` pins the untracked set from a NUL-separated
    `ls-files -z`; a path that itself holds a newline cannot be split back out of that
    list, so the whole state is refused. Digesting a mis-split set would let a guard
    that compares two such digests report "the workdir did not change" for a workdir
    whose untracked content was never what was measured."""
    work = tmp_path / 'workdir'
    work.mkdir()
    seen = []
    project_git, project_git_text = _reads(_state(HEAD, DIFF, 'a.py\0b\nc.py\0d.py\0'), seen)
    monkeypatch.setattr(local, '_project_git', project_git)
    monkeypatch.setattr(local, '_project_git_text', project_git_text)
    assert local.LocalNode.end_state(str(work)) is None
    assert [call[0] for call in seen] == ['rev-parse', 'diff', 'ls-files']
    # `hash-object` is never reached: the state is refused before one hash is asked for


def test_the_untracked_set_is_hashed_when_no_path_asks_for_it(monkeypatch, tmp_path):
    """The control beside that refusal: the same reads over ordinary paths give the
    digest of HEAD, the diff, the sorted untracked list and its hashes — so the row
    above refuses a state, not every state."""
    work = tmp_path / 'workdir'
    work.mkdir()
    seen = []
    answers = _state(HEAD, DIFF, 'b.py\0a.py\0')
    answers['hash-object'] = SimpleNamespace(returncode=0, stdout='f' * 40, stderr='')
    project_git, project_git_text = _reads(answers, seen)
    monkeypatch.setattr(local, '_project_git', project_git)
    monkeypatch.setattr(local, '_project_git_text', project_git_text)
    digest = local.LocalNode.end_state(str(work))
    want = hashlib.sha256()
    for part in (HEAD, DIFF, '\0'.join(['a.py', 'b.py']), 'f' * 40):
        want.update(part.encode('utf-8'))
        want.update(b'\0')
    assert digest == want.hexdigest()
    hashing = [call for call in seen if call[0] == 'hash-object']
    assert len(hashing) == 1 and hashing[0][2]['stdin'] == 'a.py\nb.py\n'
