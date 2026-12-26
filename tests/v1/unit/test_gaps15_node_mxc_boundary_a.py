"""T-1513: the uncovered branches of `archeus/node/mxc_boundary.py` 150-258 (the environment merge,
job termination, and the launch paths), at tip d90db18a.

Ranked, each name is the branch its assertion catches:

  1 `_environment` 208-210                  a caller name in any case wins over an env row, and the
                                            upper-cased match drops `Path` for `PATH`
  2 `_environment` 209-210                  a caller `systemroot` counts as present for `SYSTEMROOT`
  3 `_environment` 210                      presence decides, so an empty caller value is kept
  4 `_environment` 210                      with no env rows the result is a copy of env
  5 `_environment` 208-210                  with no caller env the result is a copy of env rows
  6 `terminate_job` 191-192                 one delegate call, same job object, value returned
  7 `terminate_job` 191-192                 a delegate's failure propagates, never reported as done
  8 `launch` 217-219                        timeout None takes the boundary's; 0 is passed through
  9 `_launch` 236-239                       an unknown profile is refused before any timeout or grant
 10 `launch_confined` 230-234               a ConfinedChild failure cancels the launch once and re-raises

Closest existing tests, for comparison only: tests/v1/unit/test_gaps2_node_mxc_boundary.py and
tests/v1/unit/test_gaps8_mxc_boundary.py (launch path, not _environment or terminate_job).

The Job is a recorder and the launch is a recorder: no Win32 call, no subprocess, no MXC SDK.
"""

import os

import pytest

from archeus.core.domain import ids
from archeus.node import isolation as iso
from archeus.node import mxc_boundary, mxc_ledger
from archeus.node.mxc_boundary import MxcBoundary


class Jobs:
    def __init__(self, terminate=None):
        self.terminated = []
        self._terminate = terminate or (lambda job: 'stopped')

    def terminate_job(self, job):
        self.terminated.append(job)
        return self._terminate(job)


class FakeLaunch:
    made = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.pid = 4321
        self.started = None
        self.cancels = []
        FakeLaunch.made.append(self)

    def start(self, *, job):
        self.started = job

    def cancel(self, *, reason='cancelled'):
        self.cancels.append(reason)


@pytest.fixture(autouse=True)
def no_launch(monkeypatch):
    FakeLaunch.made = []
    monkeypatch.setattr(mxc_boundary.local, 'MxcLaunch', FakeLaunch)


def make(tmp_path, *, jobs=None, **kwargs):
    ledger = mxc_ledger.Ledger(tmp_path / 'ledger')
    return MxcBoundary(ledger=ledger, jobs=jobs or Jobs(), win32=None, sdk_root=None, pins=None,
                       schema_validator=None, process_reader=None, **kwargs)


def reserve(boundary, cwd):
    eid = ids.new_id('execution')
    key = iso.principal(eid).key
    boundary._reserved[key] = [(os.path.normpath(str(cwd)), 'rw')]
    return iso.profile_name(key)


def test_a_caller_name_in_any_case_wins_and_the_upper_cased_row_is_dropped(tmp_path):
    b = make(tmp_path, env_rows={'Path': 'b', 'SYSTEMROOT': 'c'})
    assert b._environment({'PATH': 'a'}) == {'PATH': 'a', 'SYSTEMROOT': 'c'}


def test_a_lower_case_caller_name_counts_as_present(tmp_path):
    b = make(tmp_path, env_rows={'SYSTEMROOT': 'c'})
    assert b._environment({'systemroot': 'x'}) == {'systemroot': 'x'}


def test_an_empty_caller_value_still_wins_over_the_row(tmp_path):
    b = make(tmp_path, env_rows={'PATH': 'x'})
    assert b._environment({'PATH': ''}) == {'PATH': ''}


def test_with_no_env_rows_the_result_is_a_copy_of_the_caller_env(tmp_path):
    b = make(tmp_path)
    env = {'A': '1'}
    out = b._environment(env)
    out['A'] = '2'
    out['B'] = '3'
    assert env == {'A': '1'}
    assert b.env_rows == {}


def test_with_no_caller_env_the_result_is_a_copy_of_the_env_rows(tmp_path):
    b = make(tmp_path, env_rows={'PATH': 'p', 'SYSTEMROOT': 'c'})
    out = b._environment({})
    assert out == {'PATH': 'p', 'SYSTEMROOT': 'c'}
    out['PATH'] = 'changed'
    assert b.env_rows == {'PATH': 'p', 'SYSTEMROOT': 'c'}


def test_terminate_job_delegates_once_with_the_same_job_and_returns_its_value(tmp_path):
    jobs = Jobs(terminate=lambda job: 'stopped-value')
    b = make(tmp_path, jobs=jobs)
    job = object()
    assert b.terminate_job(job) == 'stopped-value'
    assert len(jobs.terminated) == 1 and jobs.terminated[0] is job


def test_a_failed_kill_propagates_and_is_never_reported_as_done(tmp_path):
    def refuse(job):
        raise OSError('access denied')
    b = make(tmp_path, jobs=Jobs(terminate=refuse))
    with pytest.raises(OSError, match='access denied'):
        b.terminate_job(object())


def test_timeout_none_takes_the_boundary_timeout_and_zero_is_passed_through(tmp_path):
    cwd = tmp_path / 'work'
    cwd.mkdir()
    b = make(tmp_path, timeout_ms=30000)
    profile = reserve(b, cwd)
    b.launch(['tool.exe'], cwd=str(cwd), env={}, profile=profile, job=None, stdin=None,
             stdout=None)
    b.launch(['tool.exe'], cwd=str(cwd), env={}, profile=profile, job=None, stdin=None,
             stdout=None, timeout_ms=0)
    assert [launch.kwargs['timeout_ms'] for launch in FakeLaunch.made] == [30000, 0]


def test_an_unknown_profile_is_refused_before_any_deadline_or_grant_check(tmp_path):
    b = make(tmp_path)
    with pytest.raises(mxc_boundary.IsolationUnavailable) as caught:
        b.launch(['tool.exe'], cwd=str(tmp_path), env={}, profile='psec:nobody', job=None,
                 stdin=None, stdout=None, timeout_ms=None)
    assert caught.value.reason == 'profile_unknown'
    assert FakeLaunch.made == []


def test_a_confined_child_that_fails_to_start_ends_its_launch_once_and_re_raises(
        tmp_path, monkeypatch):
    cwd = tmp_path / 'work'
    cwd.mkdir()
    b = make(tmp_path, timeout_ms=30000)
    profile = reserve(b, cwd)

    class Boom(Exception):
        pass

    def fail(*args, **kwargs):
        raise Boom('no output file')
    monkeypatch.setattr(mxc_boundary.mxc_verifier, 'ConfinedChild', fail)
    with pytest.raises(Boom):
        b.launch_confined(['check.exe'], cwd=str(cwd), env={}, profile=profile, job=None,
                          timeout=5, stdin_path=str(tmp_path / 'in'),
                          out_path=str(tmp_path / 'out'))
    assert len(FakeLaunch.made) == 1
    assert FakeLaunch.made[0].cancels == ['the confined child failed to start']
