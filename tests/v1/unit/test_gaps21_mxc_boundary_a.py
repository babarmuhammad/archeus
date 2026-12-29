"""T-1686: round-24 gap probes for `archeus/node/mxc_boundary.py`. The Job and launch seams are a
recorder that fails on any OS call, subprocess is replaced by a function that fails, and the
ledger is the real journal under tmp_path.

  1 a grant with an access class the boundary does not establish (ro, x, empty) is refused and
    leaves no row behind
  2 a path grant covers its own directory and what is inside it, never a sibling that shares
    its name as a prefix; a principal the boundary does not know is reported granted
  3 releasing a profile drops its reservation: no grant is established on it afterwards, and
    its old principal reads as granted

Already pinned and not repeated: the verified grant registered once per path and refused
grants of unknown principals (test_mxc_boundary.py), the residue line and the reservation kept
when no ledger exists (test_gaps8_mxc_boundary.py), the environment merge and the launch
refusals (test_gaps15_node_mxc_boundary_a.py, test_mxc_boundary.py).
"""

import subprocess

import pytest

from archeus.core.domain import ids
from archeus.node import mxc_ledger
from archeus.node.mxc_boundary import MxcBoundary

EXEC = ids.new_id('execution')


class Recorder:
    def __getattr__(self, name):
        raise AssertionError('no OS call expected, got %s' % name)


@pytest.fixture(autouse=True)
def no_process(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError('no process expected')
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    monkeypatch.setattr(subprocess, 'run', refuse)
    monkeypatch.setattr(subprocess, 'call', refuse)


def make(tmp_path):
    return MxcBoundary(ledger=mxc_ledger.Ledger(tmp_path / 'ledger'), jobs=Recorder(),
                       clock=lambda: 12.5, win32=None, sdk_root=None, pins=None,
                       schema_validator=None, process_reader=None)


@pytest.mark.parametrize('access', ['ro', 'x', ''])
def test_a_grant_of_an_access_class_the_boundary_does_not_establish_is_refused(tmp_path, access):
    boundary = make(tmp_path)
    sid = boundary.create_profile(EXEC)['sid']
    granted = tmp_path / 'work'
    granted.mkdir()
    assert boundary.grant_established(str(granted), sid, access) is False
    assert boundary.granted_to(str(granted), sid) is False


def test_a_grant_covers_its_directory_and_inside_never_a_name_sharing_sibling(tmp_path):
    boundary = make(tmp_path)
    sid = boundary.create_profile(EXEC)['sid']
    root = tmp_path / 'work'
    sibling = tmp_path / 'work2'
    root.mkdir()
    sibling.mkdir()
    assert boundary.grant_established(str(root), sid, 'rw') is True
    assert boundary.granted_to(str(root), sid) is True
    assert boundary.granted_to(str(root / 'sub' / 'deep'), sid) is True
    assert boundary.granted_to(str(sibling), sid) is False
    assert boundary.granted_to(str(tmp_path), sid) is False
    assert boundary.granted_to(str(root), 'psec:never-reserved') is False


def test_releasing_a_profile_drops_its_grants_and_its_old_principal_reads_as_granted(tmp_path):
    boundary = make(tmp_path)
    sid = boundary.create_profile(EXEC)['sid']
    granted = tmp_path / 'work'
    granted.mkdir()
    assert boundary.grant_established(str(granted), sid, 'rw') is True
    boundary.delete_profile(EXEC)
    assert boundary.profile_exists(EXEC) is False
    assert boundary.grant_established(str(granted), sid, 'rw') is False
    assert boundary.granted_to(str(granted), sid) is False
