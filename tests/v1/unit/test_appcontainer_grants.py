"""The log of access entries for a protected run, over a stand-in writer: no test here changes
a real access list, and every folder is inside the test's own temporary directory."""
import hashlib
import json
import os
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.infra.paths import ExecPaths, VerifyPaths, isolation_state, run_dir, runtime_dir
from archeus.node import appcontainer_grants as G
from archeus.node import isolation as iso
from archeus.node import relay_build, staging

from .test_appcontainer_boundary import MASK, Jobs, _key, journal, leave_profile, make
from .test_pv20_isolation import (FakeNode, _staged_hook, new_execution_id,  # noqa: F401
                                  os_tripwire)


class Crash(BaseException):
    """The process dies here: nothing that handles an error runs on it."""


def _ident(path):
    info = os.stat(path)
    return '%016x-%032x' % (info.st_dev % 2 ** 64, info.st_ino)


class Folder:
    def __init__(self, writer, path):
        self.writer, self.path, self.id = writer, path, _ident(path)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def grant(self, sid, access):
        self.writer.stands[self.id] = self.path
        self.writer.apply(self.path, sid, access)

    def revoke(self, sid, *, again=False):
        self.writer.again.append((self.path, again))
        self.writer.remove(self.path, sid)


class Writer:
    """Writes into the synthetic access list the boundary's readers read. A folder is named by
    its file system identity, and its list moves with it."""

    def __init__(self, jobs, tree):
        self.acl, self.tree, self.stands = jobs.acl, str(tree), {}
        self.applied, self.removed, self.again = [], [], []
        self.on_apply = self.on_remove = lambda path: None
        self.after_apply = self.after_remove = lambda path: None

    def open(self, path):
        return Folder(self, path)

    def find(self, ident, near):
        for folder, _, _ in os.walk(self.tree):
            if _ident(folder) == ident:
                was = self.stands.get(ident, folder)
                if was != folder:
                    self.acl[_key(folder)] = self.acl.pop(_key(was), [])
                    self.stands[ident] = folder
                return Folder(self, folder)
        raise OSError('%s was not found' % ident)

    def apply(self, path, sid, access):
        self.on_apply(path)
        self.applied.append((path, sid, access))
        entries = [e for e in self.acl.get(_key(path), []) if e[1] != sid]
        self.acl[_key(path)] = entries + [(0, sid, MASK[access], 3)]
        self.after_apply(path)

    def remove(self, path, sid):
        self.on_remove(path)
        self.removed.append((path, sid))
        self.acl[_key(path)] = [e for e in self.acl.get(_key(path), []) if e[1] != sid]
        self.after_remove(path)


def raising(error, at=1):
    seen = []

    def hook(path):
        seen.append(path)
        if len(seen) == at:
            raise error
    return hook


def own_request(stage, execution_id=None):
    """The production layout's rows, on folders Core makes under the temporary home."""
    eid = execution_id or new_execution_id()
    p = ExecPaths(eid)
    for d in (p.work, p.req, p.res, p.ctl, p.state, run_dir()):
        os.makedirs(d, exist_ok=True)
    spawn_config = os.path.join(p.res, 'settings.json')
    with open(spawn_config, 'w', encoding='utf-8') as f:
        f.write('{}')
    grants = (iso.Grant(p.work, 'rw', 'workspace'), iso.Grant(stage, 'rx', 'runtime'),
              iso.Grant(stage, 'rx', 'hook'), iso.Grant(p.req, 'rw', 'request'),
              iso.Grant(p.res, 'rx', 'response'), iso.Grant(p.ctl, 'rx', 'sentinel'),
              iso.Grant(p.state, 'rw', 'state'))
    return iso.IsolationRequest(execution_id=eid, workspace=p.work, grants=grants,
                                mailbox=p.req, response=p.res, sentinel=p.ctl,
                                spawn_config=spawn_config, state_dir=p.state,
                                core_state=run_dir(), core_only=(p.dir,), broker='broker')


@pytest.fixture
def stage(tmp_path):
    return os.path.dirname(_staged_hook(tmp_path)[0])


@pytest.fixture
def world(tmp_path, stage):
    jobs = Jobs()
    writer = Writer(jobs, tmp_path)
    ledger_dir = tmp_path / 'ledger'
    w = SimpleNamespace(tmp=tmp_path, stage=stage, jobs=jobs, writer=writer,
                        req=own_request(stage))

    def start(request=None, *, with_writer=True):
        """A Core over what is on disk: a new one is a restart."""
        w.boundary = make(tmp_path, jobs=jobs, ledger=w.ledger(),
                          writer=writer if with_writer else None)
        req = request or w.req
        w.authority = iso.Isolation(FakeNode(), boundary=w.boundary, plan=lambda spec: req)
        return w.authority

    from archeus.node import mxc_ledger
    w.ledger = lambda: mxc_ledger.Ledger(ledger_dir)
    w.start = start
    w.log = lambda req=None: ledger_dir / ((req or w.req).execution_id + G.SUFFIX)
    w.logged = lambda req=None: [(r['path'], r['access']) for r in json.loads(
        w.log(req).read_text(encoding='utf-8'))['entries']]
    w.sid = lambda req=None: 'S-1-15-2-%s' % iso.profile_name(
        (req or w.req).execution_id).rpartition('.')[2]
    w.grants = lambda writer=writer, derive=None: G.GrantLog(
        w.ledger().root, writer, derive=derive or (lambda key: w.sid()))
    w.held = lambda sid: sorted(p for p, es in jobs.acl.items() if any(e[1] == sid for e in es))
    return w


def rows(request):
    """The request's rows, each path once."""
    return list(dict.fromkeys((os.path.normpath(g.path), g.access) for g in request.grants))


# ── the hook ──

def test_the_run_is_established_through_the_hook(world):
    rec = world.start().establish(world.req)
    assert rec.state == 'established' and rec.sid == world.sid()
    assert world.writer.applied == [(p, rec.sid, a) for p, a in rows(world.req)]


def test_without_a_writer_the_conditions_read_what_is_there(world):
    with pytest.raises(iso.IsolationUnavailable) as err:
        world.start(with_writer=False).establish(world.req)
    assert err.value.reason == 'condition_unmet:grants'
    assert not world.log().exists()


def test_the_log_holds_the_entry_when_the_writer_is_called(world):
    seen = []
    authority = world.start()
    world.writer.on_apply = lambda path: seen.append((path, [p for p, _ in world.logged()]))
    authority.establish(world.req)
    assert len(seen) == len(rows(world.req))
    for i, (path, logged) in enumerate(seen):
        assert logged == [p for p, _ in rows(world.req)][:i + 1]


def test_a_writer_failing_on_the_second_leaves_two_to_remove_and_no_start(world):
    authority = world.start()
    world.writer.on_apply = raising(OSError('write'), at=2)
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(world.req)
    assert err.value.reason == 'grant_write'
    assert world.writer.removed == [(p, world.sid()) for p, _ in rows(world.req)[:2]]
    assert not world.log().exists() and world.held(world.sid()) == []
    assert authority.record(world.req.execution_id).state == 'failed'


def test_when_removal_fails_too_the_log_keeps_both(world):
    authority = world.start()
    world.writer.on_apply = raising(OSError('write'), at=2)
    world.writer.on_remove = lambda path: (_ for _ in ()).throw(OSError('remove'))
    with pytest.raises(iso.IsolationUnavailable):
        authority.establish(world.req)
    assert world.logged() == rows(world.req)[:2]
    assert authority.record(world.req.execution_id).state == 'quarantined'


@pytest.mark.parametrize('at', ['between log and write', 'between write and crossing off',
                                'between removal and crossing off'])
def test_a_crash_ends_clean_at_the_next_reclaim(world, at):
    authority = world.start()
    if at == 'between removal and crossing off':
        authority.establish(world.req)
        world.writer.after_remove = raising(Crash(), at=2)
        with pytest.raises(Crash):
            authority.teardown(world.req.execution_id, reason='ended')
    else:
        name = 'on_apply' if at == 'between log and write' else 'after_apply'
        setattr(world.writer, name, raising(Crash(), at=2))
        with pytest.raises(Crash):
            authority.establish(world.req)
    assert world.log().exists()
    world.writer.on_apply = world.writer.after_apply = world.writer.after_remove = lambda p: None
    assert world.start().reclaim() == [world.req.execution_id]
    assert not world.log().exists() and world.held(world.sid()) == []
    assert world.authority.record(world.req.execution_id) is None


# ── removal ──

@pytest.mark.parametrize('end', ['teardown', 'reclaim'])
def test_exactly_what_is_logged_is_removed(world, end):
    authority = world.start()
    authority.establish(world.req)
    state = world.req.grant_for('state').path
    foreign = (0, 'S-1-15-2-someone-else', MASK['rw'], 3)
    world.jobs.acl[_key(state)].append(foreign)
    if end == 'teardown':
        assert authority.teardown(world.req.execution_id)['profile'] == 'torn_down'
    else:
        assert world.start().reclaim() == [world.req.execution_id]
    assert world.writer.removed == [(p, world.sid()) for p, _ in rows(world.req)]
    assert world.jobs.acl[_key(state)] == [foreign]
    assert not world.log().exists()


def test_two_executions_on_one_stage_keep_their_own_entries(world):
    other = own_request(world.stage)
    world.start().establish(world.req)
    first = world.authority
    world.start(other).establish(other)
    first.teardown(world.req.execution_id)
    assert world.held(world.sid()) == []
    assert _key(world.stage) in world.held(world.sid(other))
    assert world.logged(other) == rows(other)


def test_a_resume_applies_again_and_logs_nothing_twice(world):
    authority = world.start()
    authority.establish(world.req)
    authority.establish(world.req)
    assert world.logged() == rows(world.req)
    assert world.writer.applied[len(rows(world.req)):] == world.writer.applied[:len(rows(world.req))]


def test_a_removal_that_fails_keeps_the_profile_and_is_tried_again(world):
    authority = world.start()
    authority.establish(world.req)
    eid = world.req.execution_id
    journal(world.boundary, eid)
    name = leave_profile(world.boundary, eid)
    world.writer.on_remove = raising(OSError('remove'), at=2)
    assert authority.teardown(eid)['profile'] == 'quarantined'
    assert world.boundary.bindings._part.deleted == []
    assert world.logged() == [rows(world.req)[1]]
    assert authority.reclaim() == [eid]
    assert world.boundary.bindings._part.deleted == [name]
    assert not world.log().exists()


@pytest.mark.parametrize('how', ['gone', 'a file in its place'])
def test_a_folder_that_cannot_be_found_stays_logged_and_is_reported(world, how):
    authority = world.start()
    authority.establish(world.req)
    ctl = world.req.grant_for('sentinel').path
    os.rmdir(ctl)
    if how != 'gone':
        _file(ctl)
    out = authority.teardown(world.req.execution_id)
    assert out['profile'] == 'quarantined'
    assert [p for p, _ in world.logged()] == [os.path.normpath(ctl)]
    assert 'not found' in authority.record(world.req.execution_id).failure \
        + authority.record(world.req.execution_id).reason
    assert authority.reclaim() == [] and world.log().exists()


@pytest.mark.parametrize('how', ['renamed', 'moved into another folder of the run'])
def test_a_renamed_folder_is_cleared_where_it_stands_now(world, how):
    authority = world.start()
    authority.establish(world.req)
    state = world.req.grant_for('state').path
    there = state + '.was' if how == 'renamed' \
        else os.path.join(world.req.grant_for('workspace').path, 'kept')
    os.rename(state, there)
    assert authority.teardown(world.req.execution_id)['profile'] == 'torn_down'
    assert (os.path.normpath(there), world.sid()) in world.writer.removed
    assert world.held(world.sid()) == [] and not world.log().exists()
    # only a folder still where it was logged is written when no entry is found on it
    again = dict(world.writer.again)
    assert again[os.path.normpath(there)] is False and again[os.path.normpath(world.stage)] is True


def _link(link, target):
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


@pytest.mark.parametrize('swapped', ['the folder', 'a folder above it'])
def test_a_folder_swapped_for_a_link_is_not_followed(world, swapped):
    authority = world.start()
    authority.establish(world.req)
    eid = world.req.execution_id
    req_dir = world.req.grant_for('request').path
    moved = req_dir if swapped == 'the folder' else ExecPaths(eid).dir
    aside = moved + '.aside'
    outside = world.tmp / 'outside'
    (outside / 'req').mkdir(parents=True)
    os.rename(moved, aside)
    _link(moved, outside)
    assert authority.teardown(eid)['profile'] == 'torn_down'
    reached = [os.path.realpath(p) for p, _ in world.writer.removed]
    assert os.path.realpath(outside / 'req') not in reached
    assert os.path.normpath(req_dir.replace(moved, aside)) in [p for p, _ in world.writer.removed]
    assert not world.log().exists()


@pytest.mark.parametrize('second', ['a link', 'a hard link'])
def test_a_second_name_inside_at_removal_keeps_that_folders_entry(world, second):
    """A run can make one while it works; what a removal would reach through it is unknown."""
    authority = world.start()
    authority.establish(world.req)
    state = world.req.grant_for('state').path
    outside = world.tmp / 'outside'
    outside.mkdir()
    planted = os.path.join(state, 'second')
    if second == 'a link':
        _link(planted, outside)
    else:
        (outside / 'f').write_text('x')
        os.link(outside / 'f', planted)
    assert authority.teardown(world.req.execution_id)['profile'] == 'quarantined'
    assert os.path.normpath(state) not in [p for p, _ in world.writer.removed]
    assert world.logged() == [(os.path.normpath(state), 'rw')]
    (os.rmdir if second == 'a link' and os.name == 'nt' else os.remove)(planted)
    assert authority.reclaim() == [world.req.execution_id]
    assert not world.log().exists()


def _broken(world, how):
    data = json.loads(world.log().read_text(encoding='utf-8'))
    first = data['entries'][0]
    text = {'not json': '{', 'another sid': dict(data, sid='S-1-15-2-9'),
            'an extra field': dict(data, more=1), 'no entries': {'sid': data['sid']},
            'an entry with no access': dict(data, entries=[{'path': first['path']}]),
            'an unknown access': dict(data, entries=[dict(first, access='full')]),
            'a relative path': dict(data, entries=[dict(first, path='somewhere')]),
            'an entry with no identity': dict(data, entries=[{'path': first['path'],
                                                              'access': first['access']}]),
            'an identity that is none': dict(data, entries=[dict(first, id='..')]),
            # the last of a repeated key wins a plain load: it must not get to
            'a repeated key': '{"sid":"x","sid":"%s","entries":[]}' % data['sid']}[how]
    world.log().write_text(text if isinstance(text, str) else json.dumps(text), encoding='utf-8')
    return world.log().read_bytes()


@pytest.mark.parametrize('how', ['not json', 'another sid', 'an extra field', 'no entries',
                                 'an entry with no access', 'an unknown access',
                                 'a relative path', 'a repeated key',
                                 'an entry with no identity', 'an identity that is none'])
def test_a_broken_log_removes_nothing_and_refuses(world, how):
    authority = world.start()
    authority.establish(world.req)
    left = _broken(world, how)
    assert authority.teardown(world.req.execution_id)['profile'] == 'quarantined'
    assert world.writer.removed == [] and world.log().read_bytes() == left
    applied = len(world.writer.applied)
    with pytest.raises(iso.IsolationUnavailable, match='grant_log'):
        world.boundary.apply_grants(world.req, world.sid())
    assert len(world.writer.applied) == applied and world.log().read_bytes() == left


def test_a_log_that_cannot_be_written_means_no_write(world, monkeypatch):
    authority = world.start()
    real = G.config.write_json_atomic
    monkeypatch.setattr(G.config, 'write_json_atomic', lambda path, *a, **k: False
                        if str(path).endswith(G.SUFFIX) else real(path, *a, **k))
    with pytest.raises(iso.IsolationUnavailable, match='grant_log'):
        authority.establish(world.req)
    assert world.writer.applied == []


def test_without_a_writer_granting_refuses_and_logged_entries_stay(world):
    log = world.grants(None)
    with pytest.raises(iso.IsolationUnavailable, match='grant_writer'):
        log.apply(world.req.execution_id, world.sid(), world.req.grants)
    assert not world.log().exists()
    world.start().establish(world.req)
    with pytest.raises(iso.IsolationUnavailable, match='grant_writer'):
        world.start(with_writer=False).boundary.delete_profile(world.req.execution_id)
    assert world.logged() == rows(world.req)


def test_the_grant_log_is_no_journal(world):
    world.start().establish(world.req)
    assert world.log().exists()
    assert world.boundary.ledger.journal_names() == []
    assert world.authority.reconcile_ledger() == {}


# ── what may be granted ──

def _refused(world, path, access='rw', at_end=True):
    """The row is last, so an earlier good row written first would show."""
    good = world.req.grants
    grants = good + (iso.Grant(str(path), access, 'extra'),) if at_end else good
    with pytest.raises(iso.IsolationUnavailable) as err:
        world.grants().apply(
            world.req.execution_id, world.sid(), grants)
    assert err.value.reason == 'grant_refused', err.value.detail
    assert world.writer.applied == [] and not world.log().exists()


def _folder(path):
    os.makedirs(path, exist_ok=True)
    return path


def _file(path):
    with open(path, 'w') as f:
        f.write('x')
    return path


@pytest.mark.parametrize('what', [
    'a user folder', 'an installed program', 'a drive root', 'archeus home', 'run',
    'the execution directory', 'another execution', 'a worktree', 'out through ..',
    'the runtime folder', 'a stage that does not verify', 'no such folder', 'a file'])
def test_a_folder_core_did_not_make_for_this_run_is_refused(world, what):
    from archeus.infra import paths
    own = ExecPaths(world.req.execution_id)
    home = paths.archeus_home()
    path = {
        'a user folder': lambda: _folder(str(world.tmp / 'Documents')),
        'an installed program': lambda: _folder(str(world.tmp / 'Programs' / 'app')),
        'a drive root': lambda: os.path.splitdrive(str(world.tmp))[0] + os.sep,
        'archeus home': lambda: home,
        'run': run_dir,
        'the execution directory': lambda: own.dir,
        'another execution': lambda: _folder(ExecPaths(new_execution_id()).state),
        'a worktree': lambda: _folder(os.path.join(home, 'worktrees', 'm', 'key')),
        'out through ..': lambda: os.path.join(own.state, '..', '..', '..'),
        'the runtime folder': paths.runtime_dir,
        'a stage that does not verify': lambda: _folder(os.path.join(paths.runtime_dir(), 'ab')),
        'no such folder': lambda: os.path.join(_folder(own.req), 'absent'),
        'a file': lambda: _file(os.path.join(_folder(own.req), 'note.txt')),
    }[what]()
    _refused(world, path, 'rx' if 'stage' in what or 'runtime' in what else 'rw')


@pytest.mark.parametrize('what', ['a user folder', 'a drive root', 'archeus home'])
def test_a_folder_outside_is_refused_without_looking_at_it(world, monkeypatch, what):
    from archeus.infra import paths
    path = {'a user folder': str(world.tmp / 'Documents'),
            'a drive root': os.path.splitdrive(str(world.tmp))[0] + os.sep,
            'archeus home': paths.archeus_home()}[what]
    looked = []
    for name in ('lstat', 'stat', 'scandir', 'listdir'):
        real = getattr(os, name)
        monkeypatch.setattr(os, name, lambda p, *a, _r=real, **k: (
            looked.append(os.path.normcase(str(p))), _r(p, *a, **k))[1])
    scanned = []
    monkeypatch.setattr(G.mxc, 'scan_grant', scanned.append)
    monkeypatch.setattr(G.staging, 'verify', scanned.append)
    with pytest.raises(iso.IsolationUnavailable):
        world.grants().apply(
            world.req.execution_id, world.sid(), [iso.Grant(path, 'rw')])
    assert scanned == []
    # archeus_home() resolves its own spelling, which off Windows is an lstat of each folder in it
    if os.name == 'nt' or what != 'archeus home':
        assert os.path.normcase(path) not in looked


@pytest.mark.parametrize('access', ['x', 'full', ''])
def test_only_rw_and_rx_are_granted(world, access):
    _refused(world, world.req.grant_for('state').path, access)


def test_a_stage_is_never_granted_for_writing(world):
    _refused(world, world.stage, 'rw')


def test_a_path_through_a_link_is_refused(world):
    state = world.req.grant_for('state').path
    target = world.tmp / 'elsewhere'
    (target / 'inner').mkdir(parents=True)
    _link(os.path.join(state, 'link'), target)
    _refused(world, os.path.join(state, 'link', 'inner'))


@pytest.mark.parametrize('second', ['a hard link', 'a link'])
def test_a_second_name_inside_refuses_before_any_write(world, second):
    state = world.req.grant_for('state').path      # the last row
    outside = world.tmp / 'outside'
    outside.mkdir()
    if second == 'a link':
        _link(os.path.join(state, 'second'), outside)
    else:
        (outside / 'f').write_text('x')
        os.link(outside / 'f', os.path.join(state, 'second'))
    _refused(world, None, at_end=False)


def test_a_verifiers_folders_and_its_stage_are_granted(world):
    vid = ids.new_id('verification')
    p = VerifyPaths(vid, 1)
    scratch = os.path.dirname(p.checkout)
    os.makedirs(p.checkout)
    key = iso.Principal('verify', vid, 1).key
    log = world.grants(derive=lambda k: 'S-1-15-2-1-1')
    log.apply(key, 'S-1-15-2-1-1', [iso.Grant(p.checkout, 'rw'), iso.Grant(scratch, 'rw'),
                                    iso.Grant(world.stage, 'rx')])
    assert [a for _, _, a in world.writer.applied] == ['rw', 'rw', 'rx']
    log.remove(key, 'S-1-15-2-1-1')
    assert [p_ for p_, _ in world.writer.removed] == [p_ for p_, _, _ in world.writer.applied]


# ── removal does not depend on the isolation record ──

def _fail_the_ownership_save(authority):
    real, seen = authority._save, []

    def save(rec):
        seen.append(rec)
        if len(seen) == 2:          # the save inside `_own`
            raise OSError('the record is busy')
        return real(rec)
    authority._save = save
    return lambda: setattr(authority, '_save', real)


def _resumed_and_failed(world):
    authority = world.start()
    authority.establish(world.req)
    restore = _fail_the_ownership_save(authority)
    with pytest.raises(iso.IsolationUnavailable):
        authority.establish(world.req)
    restore()
    assert authority.record(world.req.execution_id).owned is False
    return authority


@pytest.mark.parametrize('end', ['teardown', 'reclaim'])
def test_a_record_that_lost_its_ownership_still_gives_the_entries_back(world, end):
    authority = _resumed_and_failed(world)
    eid = world.req.execution_id
    if end == 'teardown':
        assert authority.teardown(eid)['profile'] == 'torn_down'
    else:
        assert authority.reclaim() == [eid]
    assert world.held(world.sid()) == [] and not world.log().exists()
    assert authority.record(eid) is None


def test_an_unowned_record_stays_while_its_entries_do(world):
    authority = _resumed_and_failed(world)
    eid = world.req.execution_id
    world.writer.on_remove = raising(OSError('remove'))
    assert authority.teardown(eid)['profile'] == 'quarantined'
    assert authority.record(eid) is not None and world.log().exists()
    assert authority.reclaim() == [eid]
    assert authority.record(eid) is None and not world.log().exists()


def _spoil(world, how):
    path = isolation_state(world.req.execution_id)
    if how == 'lost':
        os.remove(path)
    elif how == 'unreadable':
        with open(path, 'w', encoding='utf-8') as f:
            f.write('{')
    else:                           # 'preexisting': a profile Core refused to adopt
        rec = world.authority.record(world.req.execution_id)
        rec.state, rec.owned, rec.preexisting = 'failed', False, True
        world.authority._save(rec)


@pytest.mark.parametrize('how', ['lost', 'unreadable', 'preexisting'])
def test_reclaim_removes_what_no_record_would(world, how):
    authority = world.start()
    authority.establish(world.req)
    eid = world.req.execution_id
    _spoil(world, how)
    done = world.start().reclaim()
    assert world.held(world.sid()) == [] and not world.log().exists()
    assert done == ([eid] if how == 'lost' else [])
    assert os.path.exists(isolation_state(eid)) is (how != 'lost')


@pytest.mark.parametrize('how', ['lost', 'unreadable'])
def test_a_live_principals_log_is_left(world, how):
    world.start().establish(world.req)
    _spoil(world, how)
    assert world.start().reclaim([world.req.execution_id]) == []
    assert world.writer.removed == [] and world.logged() == rows(world.req)


def test_entries_that_stay_are_not_reported_gone_and_are_tried_again(world):
    world.start().establish(world.req)
    _spoil(world, 'lost')
    authority = world.start()
    world.writer.on_remove = raising(OSError('remove'))
    assert authority.reclaim() == []
    assert world.log().exists()
    assert authority.reclaim() == [world.req.execution_id]


def test_the_sweep_leaves_the_entries_of_a_process_still_running(world):
    authority = world.start()
    authority.establish(world.req)
    authority._live[world.req.execution_id] = SimpleNamespace(wait=lambda s: None)
    assert authority.reclaim() == []
    assert authority.record(world.req.execution_id).state == 'quarantined'
    assert world.writer.removed == [] and world.logged() == rows(world.req)


@pytest.mark.parametrize('how', ['lost', 'preexisting'])
def test_a_process_still_running_keeps_the_entries_no_record_would_remove(world, how):
    authority = world.start()
    authority.establish(world.req)
    _spoil(world, how)
    authority._live[world.req.execution_id] = SimpleNamespace(wait=lambda s: None)
    assert authority.reclaim() == []
    assert world.writer.removed == [] and world.logged() == rows(world.req)
    authority._live.clear()
    authority.reclaim()
    assert world.held(world.sid()) == [] and not world.log().exists()


def test_a_process_still_running_keeps_the_entries_of_an_unowned_record(world):
    authority = _resumed_and_failed(world)
    eid = world.req.execution_id
    authority._live[eid] = SimpleNamespace(wait=lambda s: None)
    assert authority.teardown(eid)['profile'] == 'busy'
    assert world.writer.removed == [] and world.logged() == rows(world.req)
    authority._live.clear()
    assert authority.reclaim() == [eid]
    assert authority.record(eid) is None and not world.log().exists()


def test_logs_that_cannot_be_listed_lose_nothing_the_sweep_did(world, monkeypatch):
    authority = world.start()
    authority.establish(world.req)
    notes = []
    monkeypatch.setattr(authority, '_note', notes.append)

    def principals():
        raise PermissionError('the folder is held')
    monkeypatch.setattr(world.boundary.grant_log, 'principals', principals)
    assert authority.reclaim() == [world.req.execution_id]
    assert authority.reclaim() == []
    assert [n['op'] for n in notes if n['op'] == 'isolation_fault'] == ['isolation_fault']


def test_a_writer_with_no_place_for_its_log_is_refused():
    with pytest.raises(ValueError, match='nowhere to log'):
        G.GrantLog(None, object())


def test_a_verifier_that_started_during_the_sweep_is_left(world, monkeypatch):
    authority = world.start()
    authority.establish(world.req)
    listed = authority.stale

    def stale(live):
        found = listed(live)
        authority._confined.add(world.req.execution_id)      # after the sweep read who is live
        return found
    monkeypatch.setattr(authority, 'stale', stale)
    assert authority.reclaim() == []
    assert authority.record(world.req.execution_id).state == 'established'
    assert world.writer.removed == [] and world.logged() == rows(world.req)


def test_a_fault_that_stays_is_noted_once_with_a_log_beside_it(world, monkeypatch):
    authority = world.start()
    authority.establish(world.req)
    notes = []
    monkeypatch.setattr(authority, '_note', notes.append)

    def teardown(*args, **kw):
        raise OSError('disk full')
    monkeypatch.setattr(authority, 'teardown', teardown)
    for _ in range(3):
        assert authority.reclaim() == []
    assert [n['op'] for n in notes] == ['isolation_fault']


def test_a_log_with_no_principals_name_is_reported_and_left(world):
    authority = world.start()
    strays = [world.log().parent / n for n in ('notes.grants', 'verify.x.1.grants')]
    for stray in strays:
        stray.write_text('{}', encoding='utf-8')
    assert authority.reclaim() == []
    assert world.writer.removed == [] and all(s.exists() for s in strays)
    assert {'notes.grants', 'verify.x.1.grants'} <= set(authority.invalid)


def test_a_verifiers_log_without_a_record_is_reclaimed(world):
    vid = ids.new_id('verification')     # attempt 7: the fake's SID ends in the attempt
    checkout = VerifyPaths(vid, 7).checkout
    os.makedirs(checkout)
    key = iso.Principal('verify', vid, 7).key
    authority = world.start()
    sid = world.boundary.derive_sid(key)
    world.boundary.grant_log.apply(key, sid, [iso.Grant(checkout, 'rw')])
    assert authority.reclaim() == [key]
    assert world.held(sid) == []


def _beside(call, seen):
    """*call* on its own thread, waited for briefly: a sweep or a resume runs beside the writer,
    and one that had to wait for it shows as a missing answer instead of a hang."""
    thread = threading.Thread(target=lambda: seen.append(call()), daemon=True)
    thread.start()
    thread.join(2)
    return thread


def test_reclaim_during_an_establishment_leaves_it(world):
    authority = world.start()
    seen, threads = [], []
    world.writer.after_apply = lambda path: threads.append(_beside(authority.reclaim, seen))
    assert authority.establish(world.req).state == 'established'
    for thread in threads:
        thread.join(10)
    assert seen == [[]] * len(rows(world.req))
    assert world.writer.removed == [] and world.logged() == rows(world.req)


def test_nothing_is_established_while_its_entries_are_being_swept(world):
    world.start().establish(world.req)
    _spoil(world, 'lost')
    authority = world.start()
    seen, threads = [], []

    def establish():
        try:
            authority.establish(world.req)
        except iso.IsolationUnavailable as err:
            return err.reason
        return 'established'
    world.writer.on_remove = lambda path: threads.append(_beside(establish, seen))
    assert authority.reclaim() == [world.req.execution_id]
    for thread in threads:
        thread.join(10)
    assert set(seen) == {'being_reclaimed'} and len(seen) == len(rows(world.req))
    assert not os.path.exists(isolation_state(world.req.execution_id))


# ── one principal's log, one at a time ──

def test_a_grant_waits_for_a_removal_of_the_same_principal(world):
    log = world.grants()
    first, second = (iso.Grant(world.req.grant_for(r).path, 'rw') for r in ('request', 'state'))
    eid = world.req.execution_id
    log.apply(eid, world.sid(), [first])
    other = threading.Thread(target=lambda: log.apply(eid, world.sid(), [first, second]))
    early = []

    def during_remove(path):
        if not other.ident:
            other.start()
            other.join(0.5)
            early.append(not other.is_alive())
    world.writer.on_remove = during_remove
    log.remove(eid, world.sid())
    other.join(10)
    assert early == [False]
    held = world.held(world.sid())
    assert held == sorted(_key(p) for p, _ in world.logged()) and len(held) == 2


# ── the SID ──

@pytest.mark.parametrize('sid', ['', None, 'garbage', 'S-1-1-0', 'S-1-5-18', 'S-1-15-2-',
                                 'S-1-15-2-1', 'S-1-15-2-2', 'S-1-15-3-1'])
def test_only_one_app_containers_sid_is_taken(world, sid):
    log = world.grants(derive=lambda key: sid)     # even where the boundary derives it
    eid = world.req.execution_id
    for call in (lambda: log.apply(eid, sid, world.req.grants), lambda: log.remove(eid, sid)):
        with pytest.raises(iso.IsolationUnavailable, match='grant_sid'):
            call()
    assert world.writer.applied == [] and world.writer.removed == [] and not world.log().exists()


def test_another_principals_sid_is_not_taken(world):
    log = world.grants()
    eid = world.req.execution_id
    for call in (lambda: log.apply(eid, 'S-1-15-2-9-9', world.req.grants),
                 lambda: log.remove(eid, 'S-1-15-2-9-9')):
        with pytest.raises(iso.IsolationUnavailable, match='grant_sid'):
            call()
    assert world.writer.applied == [] and not world.log().exists()


def test_a_boundary_that_derives_no_sid_writes_nothing(world):
    authority = world.start()
    world.boundary.bindings._part.derive_sid = lambda name: ''
    with pytest.raises(iso.IsolationUnavailable, match='grant_sid'):
        authority.establish(world.req)
    assert world.writer.applied == []


# ── what a log may name ──

@pytest.mark.parametrize('row', ['a user folder', 'another execution', 'a stage for writing'])
def test_a_logged_row_that_could_not_be_granted_refuses_the_whole_log(world, row):
    authority = world.start()
    authority.establish(world.req)
    bad = {'a user folder': {'path': str(world.tmp / 'Documents'), 'access': 'rw'},
           'another execution': {'path': ExecPaths(new_execution_id()).state, 'access': 'rw'},
           'a stage for writing': {'path': os.path.normpath(world.stage), 'access': 'rw'}}[row]
    data = json.loads(world.log().read_text(encoding='utf-8'))
    bad['id'] = data['entries'][0]['id']
    data['entries'].append(bad)                     # last, so a good row would be removed first
    world.log().write_text(json.dumps(data), encoding='utf-8')
    left = world.log().read_bytes()
    assert authority.teardown(world.req.execution_id)['profile'] == 'quarantined'
    assert world.writer.removed == [] and world.log().read_bytes() == left


@pytest.mark.parametrize('entries', [{}, ''])
def test_entries_that_are_no_list_are_not_an_empty_log(world, entries):
    world.log().parent.mkdir(exist_ok=True)
    world.log().write_text(json.dumps({'sid': world.sid(), 'entries': entries}),
                           encoding='utf-8')
    with pytest.raises(iso.IsolationUnavailable, match='grant_log'):
        world.grants().remove(world.req.execution_id, world.sid())
    assert world.log().exists()


def test_without_a_log_deleting_a_profile_derives_nothing(tmp_path):
    boundary = make(tmp_path)
    boundary.bindings._part.errors['derive_sid'] = OSError('derive')
    boundary.delete_profile(new_execution_id())


def test_a_log_that_names_nothing_is_removed_and_reported_once(world):
    authority = world.start()
    world.log().parent.mkdir(exist_ok=True)
    sid = world.boundary.derive_sid(world.req.execution_id)
    world.log().write_text(json.dumps({'sid': sid, 'entries': []}), encoding='utf-8')
    assert authority.reclaim() == [world.req.execution_id]
    assert not world.log().exists() and authority.reclaim() == []


def test_a_torn_down_record_with_a_log_left_is_swept(world):
    authority = world.start()
    authority.establish(world.req)
    rec = authority.record(world.req.execution_id)
    rec.state, rec.sid = 'torn_down', ''
    authority._save(rec)
    world.start().reclaim()
    assert world.held(world.sid()) == [] and not world.log().exists()


def test_the_sweep_calls_nothing_where_there_is_no_log(world, monkeypatch):
    authority = world.start()
    called = []
    for name in ('derive_sid', 'profile_exists', 'delete_profile'):
        monkeypatch.setattr(world.boundary.bindings._part, name,
                            lambda *a, _n=name: called.append(_n))
    assert authority.reclaim() == [] and called == []


# ── the identity and the disk, before the write ──

def test_the_log_names_the_folder_by_identity_before_it_is_written(world):
    seen = []
    world.writer.on_apply = lambda path: seen.append(
        (_ident(path), json.loads(world.log().read_text(encoding='utf-8'))['entries'][-1]))
    world.start().establish(world.req)
    assert seen and all(row.get('id') == ident for ident, row in seen)


def test_the_log_is_flushed_under_its_own_name_before_the_write(world, monkeypatch):
    """The temporary file is flushed already; the rename is what has to reach the disk."""
    events = []
    real_fsync, real_replace = os.fsync, os.replace

    def fsync(fd):
        events.append(('flush', os.fstat(fd).st_ino))
        real_fsync(fd)

    def replace(source, target):
        real_replace(source, target)
        if str(target).endswith(G.SUFFIX):
            events.append(('renamed', os.stat(target).st_ino))
    monkeypatch.setattr(os, 'fsync', fsync)
    monkeypatch.setattr(os, 'replace', replace)
    world.writer.on_apply = lambda path: events.append(('write', path))
    world.start().establish(world.req)
    first = events.index(next(e for e in events if e[0] == 'write'))
    renamed = next(e for e in events[:first] if e[0] == 'renamed')
    assert ('flush', renamed[1]) in events[events.index(renamed):first]


# ── names that differ in case ──

def test_a_folder_spelled_in_another_case_is_not_taken_for_the_runs_own(world):
    other = os.path.join(ExecPaths(world.req.execution_id).dir, 'Req')
    os.makedirs(other, exist_ok=True)       # one folder where case is ignored, else two
    _refused(world, other)


# ── one folder's list at a time, and no wait without end ──

def test_two_runs_change_the_shared_stage_one_at_a_time(world):
    other = own_request(world.stage)
    stage = os.path.normpath(world.stage)
    grant = [iso.Grant(world.stage, 'rx')]
    theirs = world.grants(derive=lambda key: world.sid(other))
    second = threading.Thread(target=lambda: theirs.apply(other.execution_id, world.sid(other),
                                                          grant))
    early = []

    def during(path):
        if path == stage and not second.ident:
            second.start()
            second.join(0.5)
            early.append(not second.is_alive())
    world.writer.on_apply = during
    world.grants().apply(world.req.execution_id, world.sid(), grant)
    second.join(20)
    assert early == [False]
    assert [s for _, s, _ in world.writer.applied] == [world.sid(), world.sid(other)]


@pytest.mark.parametrize('held', ['the log', 'a folder'])
def test_a_lock_that_stays_held_refuses_after_a_bounded_wait(world, monkeypatch, held):
    """As another Core on this home holds it: a resume waits under `Isolation._lock`."""
    authority = world.start()
    authority.establish(world.req)
    monkeypatch.setattr(G, 'LOCK_WAIT_S', 0.2, raising=False)
    stage = os.path.normpath(world.stage)
    lock = str(world.log()) + '.lock' if held == 'the log' \
        else str(world.log().parent / (_ident(stage) + '.lock'))
    seen = []
    with G._locked(lock):
        thread = _beside(lambda: _outcome(lambda: authority.establish(world.req)), seen)
        answered = not thread.is_alive()
    thread.join(20)
    assert answered and seen == ['grant_busy']


def test_a_removal_that_cannot_have_the_folder_keeps_the_row(world, monkeypatch):
    authority = world.start()
    authority.establish(world.req)
    monkeypatch.setattr(G, 'LOCK_WAIT_S', 0.2, raising=False)
    stage = os.path.normpath(world.stage)
    with G._locked(str(world.log().parent / (_ident(stage) + '.lock'))):
        assert authority.teardown(world.req.execution_id)['profile'] == 'quarantined'
    assert world.logged() == [(stage, 'rx')]


def test_a_removal_takes_the_principals_log_lock(world, monkeypatch):
    log = world.grants()
    eid = world.req.execution_id
    log.apply(eid, world.sid(), world.req.grants)
    monkeypatch.setattr(G, 'LOCK_WAIT_S', 0.2)
    with G._locked(str(world.log()) + '.lock'):
        assert _outcome(lambda: log.remove(eid, world.sid())) == 'grant_busy'
    assert world.writer.removed == [] and world.logged() == rows(world.req)


# ── the lock is the system's: a holder that dies holds nothing ──

HOLD = '''import sys, time
from archeus.node import appcontainer_grants as G
with G._locked(sys.argv[1]):
    print('held', flush=True)
    time.sleep(60)
'''


def test_a_lock_another_process_holds_is_free_once_that_process_is_killed(tmp_path,
                                                                          monkeypatch):
    lock = str(tmp_path / 'ledger' / 'x.lock')
    monkeypatch.setattr(G, 'LOCK_WAIT_S', 0.5)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))
    child = subprocess.Popen([sys.executable, '-c', HOLD, lock], cwd=root,
                             stdout=subprocess.PIPE, text=True,
                             env=dict(os.environ, PYTHONPATH=root))
    try:
        assert child.stdout.readline().strip() == 'held'
        assert _outcome(lambda: _take(lock)) == 'grant_busy'
        child.kill()
        child.wait(30)
        assert _outcome(lambda: _take(lock)) == 'done'
    finally:
        child.kill()
        child.wait(30)
        child.stdout.close()


def test_a_lock_file_naming_a_live_process_holds_nothing(tmp_path, monkeypatch):
    """A dead holder's process id handed out again must not keep the list for good."""
    lock = tmp_path / 'x.lock'
    lock.write_text('%d 0 left' % os.getpid(), encoding='utf-8')
    monkeypatch.setattr(G, 'LOCK_WAIT_S', 0.2)
    assert _outcome(lambda: _take(str(lock))) == 'done'


def test_lock_files_stay_and_are_neither_a_log_nor_a_stray(world):
    authority = world.start()
    authority.establish(world.req)
    assert authority.teardown(world.req.execution_id)['profile'] == 'torn_down'
    left = list(world.log().parent.glob('*.lock'))
    assert left                         # removing one would pull it from under a waiter
    assert world.grants().principals() == ([], [])
    assert authority.reclaim() == [] and not authority.invalid


def _take(path):
    with G._locked(path):
        pass


def _outcome(call):
    try:
        call()
    except iso.IsolationUnavailable as err:
        return err.reason
    return 'done'


# ── the relay's folder (fyq1832) ──

def built_relay(body=b'MZ relay'):
    """The folder `relay_build` leaves under the runtime, without a compiler."""
    folder = os.path.join(runtime_dir(), 'relay-' + relay_build.SOURCE_SHA256)
    os.makedirs(folder, exist_ok=True)
    program = os.path.join(folder, relay_build.PROGRAM)
    with open(program, 'wb') as f:
        f.write(body)
    with open(os.path.join(folder, relay_build.RECORD), 'w', encoding='ascii') as f:
        f.write(hashlib.sha256(body).hexdigest())
    return program


def test_a_brokered_run_is_granted_the_relay_it_is_started_through(world):
    program = built_relay()
    authority = world.start()
    world.boundary.transport, world.boundary.relay = object(), lambda: program
    sid = authority.establish(world.req).sid
    folder = os.path.dirname(program)
    assert world.writer.applied[-1] == (os.path.normpath(folder), sid, 'rx')
    assert (os.path.normpath(folder), 'rx') in world.logged()
    authority.teardown(world.req.execution_id, reason='ended')
    assert world.held(sid) == [] and not world.log().exists()


def test_a_relay_whose_hash_differs_is_not_granted(world):
    program = built_relay()
    with open(program, 'ab') as f:
        f.write(b'!')
    authority = world.start()
    world.boundary.transport, world.boundary.relay = object(), lambda: program
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(world.req)
    assert err.value.reason == 'relay_program'
    assert os.path.normpath(os.path.dirname(program)) not in [
        p for p, _, _ in world.writer.applied]


def test_a_relay_is_never_granted_for_writing(world):
    folder = os.path.dirname(built_relay())
    with pytest.raises(iso.IsolationUnavailable, match='grant_refused'):
        world.grants().apply(world.req.execution_id, world.sid(), [iso.Grant(folder, 'rw')])
    assert world.writer.applied == []
