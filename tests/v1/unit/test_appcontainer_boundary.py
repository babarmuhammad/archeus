"""AppContainerBoundary over fake bindings and a fake access list: no test here reaches Windows."""
import os

import pytest

from archeus.node import appcontainer_boundary as B
from archeus.node import isolation as iso
from archeus.node import mxc_ledger
from archeus.node.pv20_switches import Pv20Switches
from archeus.node.win32_mxc import Win32Error

from .test_pv20_isolation import (FakeBoundary, FakeNode, make_satisfying_request,
                                  new_execution_id, os_tripwire)  # noqa: F401

OPEN = Pv20Switches(**{name: True for name in Pv20Switches.__dataclass_fields__})
ME = 'S-1-5-21-1-2-3-1001'
MASK = {'rw': 0x1301BF, 'rx': 0x1200A9}
PARTS = ('bindings', 'jobs', 'ledger', 'process_reader', 'watchdog')


def _key(path):
    return os.path.normcase(os.path.normpath(path))


class Bindings:
    """The profile calls of the binding contract; `errors[name]` is raised by that call."""

    def __init__(self):
        self.standing, self.deleted, self.errors, self.authority = set(), [], {}, '2'

    def _call(self, call):
        if call in self.errors:
            raise self.errors[call]

    def derive_sid(self, name):
        self._call('derive_sid')
        return 'S-1-15-%s-%s' % (self.authority, name.rpartition('.')[2])

    def profile_exists(self, name):
        self._call('profile_exists')
        return name in self.standing

    def delete_profile(self, name):
        self._call('delete_profile')
        self.deleted.append(name)
        self.standing.discard(name)

    def create_profile(self, name):
        raise AssertionError('the boundary makes no profile: the launch does')


class Jobs(iso.DaclReaders, FakeBoundary):
    """The real grant readers over a synthetic access list, the fake Job."""

    def __init__(self):
        FakeBoundary.__init__(self)
        self.acl = {}

    def dacl(self, path):
        return self.acl.get(_key(path), [])

    def _user_sid(self):
        return ME


def make(tmp_path, **over):
    parts = dict(bindings=Bindings(), jobs=Jobs(), ledger=mxc_ledger.Ledger(tmp_path / 'ledger'),
                 process_reader=lambda pid: None, watchdog=object(), switches=OPEN)
    parts.update(over)
    return B.AppContainerBoundary(**parts)


def setup(tmp_path, *, entries=True):
    boundary = make(tmp_path)
    req = make_satisfying_request(new_execution_id(), str(tmp_path / 'x'))
    if entries:
        sid = boundary.derive_sid(req.execution_id)
        for g in req.grants:
            boundary.jobs._part.acl[_key(g.path)] = [(0, sid, MASK[g.access], 3)]
    return iso.Isolation(FakeNode(), boundary=boundary, plan=lambda spec: req), boundary, req


def journal(boundary, execution_id, seq=1, *, ownership=True, owned=None, disposal=False):
    name = mxc_ledger.journal_name(execution_id, seq)
    ledger, digest = boundary.ledger, '0' * 64
    ledger.append(name, 'intent', requested_policy_digest=digest, planned=[], applied=[],
                  observed={})
    if ownership:
        tag = 'appcontainer-profile:' + iso.profile_name(execution_id)
        ledger.append(name, 'ownership', pid=4242, create_time=7, requested_policy_digest=digest,
                      applied=[], observed={}, owned=[tag] if owned is None else owned)
    if disposal:
        ledger.append(name, 'disposal', verified_absent=True)
    return name


def leave_profile(boundary, execution_id):
    name = iso.profile_name(execution_id)
    boundary.bindings._part.standing.add(name)
    return name


def test_without_entries_the_grants_are_not_established(tmp_path):
    authority, _, req = setup(tmp_path, entries=False)
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(req)
    assert err.value.reason == 'condition_unmet:grants'
    assert authority.record(req.execution_id).state == 'failed'


def test_with_entries_it_establishes_and_tears_down_clean(tmp_path):
    authority, boundary, req = setup(tmp_path)
    rec = authority.establish(req)
    assert rec.sid == boundary.derive_sid(req.execution_id) and rec.sid.startswith('S-1-15-2-')
    assert authority.teardown(req.execution_id, reason='ended')['profile'] == 'torn_down'
    assert boundary.bindings._part.deleted == []


def test_a_hard_link_in_a_granted_folder_refuses_it(tmp_path):
    authority, _, req = setup(tmp_path)
    outside = tmp_path / 'outside.txt'
    outside.write_text('x')
    os.link(outside, os.path.join(req.workspace, 'second-name'))
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(req)
    assert err.value.reason == 'condition_unmet:grants'


def test_an_inherited_administrators_writer_is_a_broad_grant(tmp_path):
    authority, boundary, req = setup(tmp_path)
    boundary.jobs._part.acl[_key(req.workspace)].append((0, 'S-1-5-32-544', MASK['rw'], 3))
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(req)
    assert err.value.reason == 'condition_unmet:no_broad_grants'


@pytest.mark.parametrize('generations', [1, 2])
def test_a_journalled_leftover_is_deleted(tmp_path, generations):
    authority, boundary, req = setup(tmp_path)
    authority.establish(req)
    for seq in range(1, generations + 1):
        journal(boundary, req.execution_id, seq)
    name = leave_profile(boundary, req.execution_id)
    assert authority.teardown(req.execution_id, reason='ended')['profile'] == 'torn_down'
    assert boundary.bindings._part.deleted == [name]


def test_a_failed_delete_quarantines(tmp_path):
    authority, boundary, req = setup(tmp_path)
    authority.establish(req)
    journal(boundary, req.execution_id)
    leave_profile(boundary, req.execution_id)
    boundary.bindings._part.errors['delete_profile'] = Win32Error('DeleteAppContainerProfile', 5)
    assert authority.teardown(req.execution_id, reason='ended')['profile'] == 'quarantined'
    assert authority.record(req.execution_id).state == 'quarantined'


@pytest.mark.parametrize('journals', [
    [], [dict(ownership=False)], [dict(owned=['appcontainer-profile:other'])],
    [dict(disposal=True)], [dict(), dict(ownership=False)]],
    ids=['no journal', 'intent only', 'another name', 'disposed', 'latest has none'])
def test_a_leftover_without_an_ownership_row_is_not_deleted(tmp_path, journals):
    authority, boundary, req = setup(tmp_path)
    authority.establish(req)
    for seq, shape in enumerate(journals, 1):
        journal(boundary, req.execution_id, seq, **shape)
    leave_profile(boundary, req.execution_id)
    assert authority.teardown(req.execution_id, reason='ended')['profile'] == 'quarantined'
    assert boundary.bindings._part.deleted == []
    assert 'profile_unowned' in authority.record(req.execution_id).reason


def test_a_damaged_journal_owns_nothing(tmp_path):
    boundary = make(tmp_path)
    eid = new_execution_id()
    name = journal(boundary, eid)
    with open(os.path.join(boundary.ledger.root, name + '.jsonl'), 'ab') as f:
        f.write(b'torn')
    leave_profile(boundary, eid)
    with pytest.raises(iso.IsolationUnavailable, match='profile_unowned'):
        boundary.delete_profile(eid)
    assert boundary.bindings._part.deleted == []


def test_a_standing_profile_nothing_recorded_is_never_adopted(tmp_path):
    authority, boundary, req = setup(tmp_path)
    leave_profile(boundary, req.execution_id)
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(req)
    assert err.value.reason == 'profile_preexisting'
    assert boundary.bindings._part.deleted == []


def test_an_unfinished_generation_refuses_the_identity(tmp_path):
    boundary = make(tmp_path)
    eid = new_execution_id()
    journal(boundary, eid)
    with pytest.raises(iso.IsolationUnavailable, match='generation_unresolved'):
        boundary.create_profile(eid)


def test_a_record_with_another_sid_is_invalid(tmp_path):
    authority, boundary, req = setup(tmp_path)
    authority.establish(req)
    boundary.bindings._part.authority = '3'
    assert authority.record(req.execution_id).state == 'invalid'


@pytest.mark.parametrize('standing, state', [(False, mxc_ledger.DEAD_CLEAN),
                                             (True, mxc_ledger.DEAD_UNVERIFIED)])
def test_a_crashed_journal_is_read_by_the_profile(tmp_path, standing, state):
    authority, boundary, req = setup(tmp_path)
    name = journal(boundary, req.execution_id)
    if standing:
        leave_profile(boundary, req.execution_id)
    assert authority.reconcile_ledger() == {name: state}
    assert boundary.bindings._part.deleted == []


@pytest.mark.parametrize('error', [Win32Error('call', 5), RuntimeError('r'), ValueError('v')])
@pytest.mark.parametrize('call, member', [
    ('derive_sid', 'derive_sid'), ('derive_sid', 'create_profile'),
    ('profile_exists', 'profile_exists'), ('profile_exists', 'create_profile'),
    ('profile_exists', 'delete_profile'), ('delete_profile', 'delete_profile')])
def test_every_binding_error_is_isolation_unavailable(tmp_path, call, member, error):
    boundary = make(tmp_path)
    eid = new_execution_id()
    if call == 'delete_profile':
        journal(boundary, eid)
        leave_profile(boundary, eid)
    boundary.bindings._part.errors[call] = error
    with pytest.raises(iso.IsolationUnavailable) as err:
        getattr(boundary, member)(eid)
    assert err.value.__cause__ is error


def test_a_job_error_and_an_unlistable_ledger_are_isolation_unavailable(tmp_path):
    jobs = Jobs()
    jobs.active = [OSError('job')]
    boundary = make(tmp_path, jobs=jobs)
    with pytest.raises(iso.IsolationUnavailable):
        boundary.job_active_processes(1)
    eid = new_execution_id()
    leave_profile(boundary, eid)
    os.rmdir(boundary.ledger.root)
    with pytest.raises(iso.IsolationUnavailable):
        boundary.delete_profile(eid)


def test_a_complete_boundary_is_available_only_with_the_switch_open(tmp_path):
    assert make(tmp_path).available() is True
    assert make(tmp_path, switches=None).available() is False
    assert make(tmp_path, switches=Pv20Switches()).available() is False


@pytest.mark.parametrize('missing', PARTS)
def test_every_part_is_needed(tmp_path, missing):
    assert make(tmp_path, **{missing: None}).available() is False


def test_a_boundary_given_nothing_refuses_and_reconciles_nothing():
    boundary = B.AppContainerBoundary(switches=OPEN)
    eid = new_execution_id()
    assert boundary.available() is False and boundary.reconcile() == {}
    for member in ('derive_sid', 'create_profile', 'delete_profile', 'profile_exists',
                   'create_job'):
        with pytest.raises(iso.IsolationUnavailable):
            getattr(boundary, member)(eid)


def test_it_has_no_launch_and_no_capability(tmp_path):
    boundary = make(tmp_path)
    assert not hasattr(boundary, 'launch') and not hasattr(boundary, 'launch_confined')
    assert boundary.id == 'appcontainer' and boundary.capability_grants() == ()
