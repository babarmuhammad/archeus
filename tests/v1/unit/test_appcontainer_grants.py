"""The log of access entries for a protected run, over a stand-in writer: no test here changes
a real access list, and every folder is inside the test's own temporary directory."""
import json
import os
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.infra.paths import ExecPaths, VerifyPaths, run_dir
from archeus.node import appcontainer_grants as G
from archeus.node import isolation as iso
from archeus.node import staging

from .test_appcontainer_boundary import MASK, Jobs, _key, journal, leave_profile, make
from .test_pv20_isolation import (FakeNode, _staged_hook, new_execution_id,  # noqa: F401
                                  os_tripwire)


class Crash(BaseException):
    """The process dies here: nothing that handles an error runs on it."""


class Writer:
    """Writes into the synthetic access list the boundary's readers read."""

    def __init__(self, jobs):
        self.acl = jobs.acl
        self.applied, self.removed = [], []
        self.on_apply = self.on_remove = lambda path: None
        self.after_apply = self.after_remove = lambda path: None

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
    writer = Writer(jobs)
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
    w.log = lambda req=None: ledger_dir / (
        iso.profile_name((req or w.req).execution_id) + G.SUFFIX)
    w.logged = lambda req=None: [(r['path'], r['access']) for r in json.loads(
        w.log(req).read_text(encoding='utf-8'))['entries']]
    w.sid = lambda req=None: 'S-1-15-2-%s' % iso.profile_name(
        (req or w.req).execution_id).rpartition('.')[2]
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


def test_a_folder_that_is_gone_counts_as_removed(world):
    authority = world.start()
    authority.establish(world.req)
    ctl = world.req.grant_for('sentinel').path
    os.rmdir(ctl)
    assert authority.teardown(world.req.execution_id)['profile'] == 'torn_down'
    assert os.path.normpath(ctl) not in [p for p, _ in world.writer.removed]
    assert not world.log().exists()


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
    assert authority.teardown(eid)['profile'] == 'quarantined'
    assert os.path.normpath(req_dir) not in [p for p, _ in world.writer.removed]
    assert os.path.normpath(req_dir) in [p for p, _ in world.logged()]
    (os.rmdir if os.name == 'nt' else os.remove)(moved)
    os.rename(aside, moved)
    assert authority.reclaim() == [eid]
    assert not world.log().exists()


def _broken(world, how):
    data = json.loads(world.log().read_text(encoding='utf-8'))
    first = data['entries'][0]
    text = {'not json': '{', 'another sid': dict(data, sid='S-1-15-2-9'),
            'an extra field': dict(data, more=1), 'no entries': {'sid': data['sid']},
            'an entry with no access': dict(data, entries=[{'path': first['path']}]),
            'an unknown access': dict(data, entries=[dict(first, access='full')]),
            'a relative path': dict(data, entries=[dict(first, path='somewhere')]),
            # the last of a repeated key wins a plain load: it must not get to
            'a repeated key': '{"sid":"x","sid":"%s","entries":[]}' % data['sid']}[how]
    world.log().write_text(text if isinstance(text, str) else json.dumps(text), encoding='utf-8')
    return world.log().read_bytes()


@pytest.mark.parametrize('how', ['not json', 'another sid', 'an extra field', 'no entries',
                                 'an entry with no access', 'an unknown access',
                                 'a relative path', 'a repeated key'])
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
    log = G.GrantLog(world.ledger().root)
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
        G.GrantLog(world.ledger().root, world.writer).apply(
            world.req.execution_id, world.sid(), grants)
    assert err.value.reason == 'grant_refused', err.value.detail
    assert world.writer.applied == [] and not world.log().exists()


def _folder(path):
    os.makedirs(path, exist_ok=True)
    return path


@pytest.mark.parametrize('what', [
    'a user folder', 'an installed program', 'a drive root', 'archeus home', 'run',
    'the execution directory', 'another execution', 'a worktree', 'out through ..',
    'the runtime folder', 'a stage that does not verify', 'no such folder'])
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
        'no such folder': lambda: os.path.join(own.state, 'absent'),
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
    with pytest.raises(iso.IsolationUnavailable):
        G.GrantLog(world.ledger().root, world.writer).apply(
            world.req.execution_id, world.sid(), [iso.Grant(path, 'rw')])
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
    log = G.GrantLog(world.ledger().root, world.writer)
    log.apply(key, 'S-1-15-2-1-1', [iso.Grant(p.checkout, 'rw'), iso.Grant(scratch, 'rw'),
                                    iso.Grant(world.stage, 'rx')])
    assert [a for _, _, a in world.writer.applied] == ['rw', 'rw', 'rx']
    log.remove(key, 'S-1-15-2-1-1')
    assert [p_ for p_, _ in world.writer.removed] == [p_ for p_, _, _ in world.writer.applied]
