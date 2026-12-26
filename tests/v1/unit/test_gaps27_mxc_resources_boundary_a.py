"""T-1795: round-27 gap probes for `archeus/node/mxc_resources.py` and `archeus/node/mxc_boundary.py`,
synthetic facts and recorders only: no process, no Job, no MXC SDK, no real home.

  1 `mxc_resources.py` 84-87    capability SIDs must be a list of SID strings: a bare string, a
                                  mapping or a non-string member is refused
  2 `mxc_resources.py` 213      separation_problems refuses a list item that is not a record
  3 `mxc_boundary.py` 141-146   a residue line that cannot be written refuses the release with
                                  `residue_unrecorded`, and the reservation is kept
  4 `mxc_boundary.py` 159-162   a grant whose path the scan refuses is not established: False,
                                  and no row is kept
  5 `mxc_boundary.py` 247-258   a broker port becomes the proxy URL on the loopback host, and the
                                  broker is asked for the execution's own key
  6 `mxc_boundary.py` 136-146   releasing twice writes two residue lines and never refuses
  7 `mxc_boundary.py` 50-53     the default outcome reads only the launcher's own exit

Already pinned and not repeated: control characters and grant shapes (test_gaps2_node_mxc_resources,
test_gaps8_mxc_resources), the observed pid and create time (test_mxc_resources), the residue line
with no ledger (test_gaps8_mxc_boundary), the launch refusals and the broker and ledger seams
passed through (test_mxc_boundary, test_gaps15_node_mxc_boundary_a).
"""

import json
import os
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.node import isolation as iso
from archeus.node import mxc, mxc_boundary, mxc_ledger, mxc_resources as resources
from archeus.node.mxc_boundary import MxcBoundary

EXEC = ids.new_id('execution')
SID = 'S-1-15-3-1'
OWNER = 'S-1-15-2-999999'
BACKEND = 'processcontainer'
TIER = 'base-container'


class Recorder:
    def __getattr__(self, name):
        raise AssertionError('no OS call expected, got %s' % name)


class FakeLaunch:
    made = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        FakeLaunch.made.append(self)

    def start(self, *, job):
        self.started = job

    def cancel(self, *, reason='cancelled'):
        pass


@pytest.fixture(autouse=True)
def no_process(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError('no process expected')
    import subprocess
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    monkeypatch.setattr(subprocess, 'run', refuse)
    monkeypatch.setattr(subprocess, 'call', refuse)
    FakeLaunch.made = []
    monkeypatch.setattr(mxc_boundary.local, 'MxcLaunch', FakeLaunch)


def make(tmp_path, **kwargs):
    return MxcBoundary(ledger=mxc_ledger.Ledger(tmp_path / 'ledger'), jobs=Recorder(),
                       clock=lambda: 12.5, win32=None, sdk_root=None, pins=None,
                       schema_validator=None, process_reader=None, **kwargs)


def grants(*pairs):
    return [{'resource': resource, 'access': access} for resource, access in pairs]


def record(*, capability_sids=(SID,)):
    planned = {'backend': BACKEND, 'tier': TIER, 'grants': grants(('workspace', 'rw'))}
    observed = {'pid': 41, 'create_time': 900, 'backend': BACKEND, 'tier': TIER,
                'effective_grants': grants(('workspace', 'rw')), 'workload_identity': OWNER,
                'capability_sids': capability_sids}
    return resources.build_record(execution_id='exec-1', pid=41, create_time=900,
                                  planned=planned, applied=grants(('workspace', 'rw')),
                                  observed=observed)


@pytest.mark.parametrize('sids, message', [
    (SID, 'capability SID list must be a list of SIDs'),
    ({SID: 1}, 'capability SID list must be a list of SIDs'),
    ([7], 'invalid capability SID'),
])
def test_capability_sids_are_a_list_of_sid_strings(sids, message):
    with pytest.raises(resources.ResourceRecordError) as caught:
        record(capability_sids=sids)
    assert str(caught.value) == message


def test_a_list_item_that_is_not_a_record_is_refused_by_separation_problems():
    with pytest.raises(resources.ResourceRecordError, match='resource record required'):
        resources.separation_problems([record(), {'execution_id': 'exec-1'}])


def test_a_residue_line_that_cannot_be_written_refuses_the_release_and_keeps_the_reservation(
        tmp_path):
    boundary = make(tmp_path)
    sid = boundary.create_profile(EXEC)['sid']
    boundary.ledger.root = str(tmp_path / 'missing' / 'ledger')
    with pytest.raises(iso.IsolationUnavailable) as caught:
        boundary.delete_profile(EXEC)
    assert caught.value.reason == 'residue_unrecorded'
    assert boundary.profile_exists(EXEC) is True
    assert boundary._key_of(sid) is not None


def test_a_grant_the_scan_refuses_is_not_established_and_leaves_no_row(tmp_path, monkeypatch):
    boundary = make(tmp_path)
    sid = boundary.create_profile(EXEC)['sid']
    granted = tmp_path / 'work'
    granted.mkdir()

    def refuse(path):
        raise mxc.MxcUnavailable('aliased path')
    monkeypatch.setattr(mxc, 'scan_grant', refuse)
    assert boundary.grant_established(str(granted), sid, 'rw') is False
    assert boundary.granted_to(str(granted), sid) is False


def test_a_broker_port_becomes_the_loopback_proxy_url_and_the_broker_gets_the_key(tmp_path):
    calls = []
    boundary = make(tmp_path, broker=SimpleNamespace(
        reach=lambda key: calls.append(key) or 'http://127.0.0.1:4321'))
    workspace = tmp_path / 'work'
    workspace.mkdir()
    sid = boundary.create_profile(EXEC)['sid']
    assert boundary.grant_established(str(workspace), sid, 'rw') is True
    key = iso.principal(EXEC).key
    profile = iso.profile_name(key)
    boundary.launch(['tool.exe'], cwd=str(workspace), env={}, profile=profile, job=None,
                    stdin=None, stdout=None, timeout_ms=1000)
    assert calls == [key]
    assert FakeLaunch.made[0].kwargs['proxy_url'] == 'http://127.0.0.1:4321'


def test_releasing_twice_writes_two_residue_lines_and_never_refuses(tmp_path):
    boundary = make(tmp_path)
    boundary.create_profile(EXEC)
    boundary.delete_profile(EXEC)
    boundary.delete_profile(EXEC)
    with open(os.path.join(boundary.ledger.root, mxc_boundary.RESIDUE), encoding='utf-8') as f:
        lines = [json.loads(line) for line in f]
    assert [line['op'] for line in lines] == ['registration_residue', 'registration_residue']
    assert boundary.profile_exists(EXEC) is False


def test_the_default_outcome_reads_only_the_launchers_own_exit(tmp_path):
    process = SimpleNamespace(launcher_exit='ended-by-launcher', succeeded=True)
    assert make(tmp_path).outcome(process) == 'ended-by-launcher'
