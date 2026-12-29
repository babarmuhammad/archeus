"""T-1591: branch gaps of archeus/node/attest.py lines 100-208 (_attest and the head of
binding_valid), plus the _finite helper they share.

Candidate branches, highest risk first (file: archeus/node/attest.py):
 1. :141-142  the user path accepts only with no alive and no user failure
 2. :133-134, :213-214  an unreadable creation time never yields a user binding
 3. :109-121  remote_port, owner.pid shapes refused before read_process runs
 4. :111-114, :123-126  resolve_owner or read_process raising gives READER_ERROR
 5. :127-128  read_process returning something that is not a ProcessInfo is MALFORMED
 6. :145-150  a clock that raises or is non-finite gives READER_ERROR and no binding
 7. :135-139  failure order is fixed: launcher, then Core Job
 8. :152-159  the binding carries its fields; core_job_at_accept is the execution flag
 9. :177-206  binding_valid refuses a changed creation time (pid reuse)
10. :243-245  _finite refuses bool and non-finite values

Every reader is an injected plain function. No Win32, Toolhelp, owner table, socket or
process is touched, so the file is platform neutral.
"""

import math

import pytest

from archeus.node import attest
from archeus.node.attest import (CREATION_TIME_MISMATCH, CREATION_TIME_UNREADABLE, DEAD,
                                 LAUNCHER_UNPROVEN, MALFORMED, MALFORMED_OWNER, NO_OWNER,
                                 OUTSIDE_CORE_JOB, READER_ERROR, PeerOwner, ProcessInfo)

PORT = 51234
PID = 4242
USER = ProcessInfo(alive=True, creation_time=100.0, ancestors=('explorer.exe',),
                   in_core_job=False, same_session=True, outside_core=True)
EXECUTION = ProcessInfo(alive=True, creation_time=100.0, ancestors=('wxc-exec',),
                        in_core_job=True)


def _owner(port, pid=PID):
    return PeerOwner(pid=pid)


def _attest(info, *, user_allowed=True, clock=lambda: 10.0, port=PORT, owner=_owner,
            reader=None):
    reader = reader or (lambda pid: info)
    kwargs = dict(remote_port=port, resolve_owner=owner, read_process=reader, clock=clock)
    if user_allowed:
        return attest.attest_peer(**kwargs)
    return attest.attest_owner(**kwargs)


def _replace(info, **changes):
    return info._replace(**changes)


# ── 1. the user path ──

@pytest.mark.parametrize('info, expect_ok', [
    (USER, True),
    (_replace(USER, alive=False), False),
    (_replace(USER, creation_time=None), False),
    (_replace(USER, in_core_job=True), False),
    (_replace(USER, ancestors=('explorer.exe', 'wxc-exec')), False),
    (_replace(USER, same_session=False), False),
    (_replace(USER, outside_core=False), False),
], ids=['clean-user', 'dead', 'unreadable-creation', 'inside-core-job', 'launcher-present',
        'other-session', 'core-descendant'])
def test_user_path_accepts_only_when_no_alive_or_user_failure(info, expect_ok):
    result = _attest(info)
    assert result.ok is expect_ok
    if expect_ok:
        assert result.binding.core_job_at_accept is False
    else:
        assert result.binding is None and result.failures


# ── 2. an unreadable creation time ──

@pytest.mark.parametrize('creation_time', [None, math.nan, math.inf, True],
                         ids=['none', 'nan', 'inf', 'bool'])
def test_creation_time_unreadable_never_yields_a_user_binding(creation_time):
    info = _replace(USER, creation_time=creation_time)
    result = _attest(info)
    assert result.ok is False and result.binding is None
    assert CREATION_TIME_UNREADABLE in result.failures
    assert _attest(info, user_allowed=False).ok is False


# ── 3. shapes refused before any process read ──

@pytest.mark.parametrize('port', [True, '51234', None, 1.0], ids=['bool', 'str', 'none', 'float'])
def test_remote_port_shape_is_refused_before_read_process(port):
    reads = []
    result = _attest(USER, port=port, reader=lambda pid: reads.append(pid) or USER)
    assert result == attest.AttestResult(False, None, (MALFORMED_OWNER,))
    assert reads == []


def test_owner_pid_none_is_no_owner_and_never_read():
    reads = []
    result = _attest(USER, owner=lambda port: PeerOwner(pid=None),
                     reader=lambda pid: reads.append(pid) or USER)
    assert result == attest.AttestResult(False, None, (NO_OWNER,))
    assert reads == []


@pytest.mark.parametrize('pid', [True, 0, -1, '4242'], ids=['bool', 'zero', 'negative', 'str'])
def test_owner_pid_shape_is_malformed_before_read_process(pid):
    reads = []
    result = _attest(USER, owner=lambda port: PeerOwner(pid=pid),
                     reader=lambda p: reads.append(p) or USER)
    assert result == attest.AttestResult(False, None, (MALFORMED_OWNER,))
    assert reads == []


# ── 4. reader faults are reader errors, not crashes ──

def test_reader_exceptions_are_reader_error():
    def owner_fails(port):
        raise ValueError('owner table gone')

    def process_fails(pid):
        raise RuntimeError('process table gone')
    assert _attest(USER, owner=owner_fails) == attest.AttestResult(False, None, (READER_ERROR,))
    assert _attest(USER, reader=process_fails) == attest.AttestResult(False, None,
                                                                      (READER_ERROR,))


# ── 5. a non-ProcessInfo answer ──

@pytest.mark.parametrize('answer', [('alive', 1, (), True), {'alive': True}, None],
                         ids=['tuple', 'dict', 'none'])
def test_non_processinfo_is_malformed(answer):
    result = _attest(USER, reader=lambda pid: answer)
    assert result == attest.AttestResult(False, None, (MALFORMED,))


def test_non_peerowner_answer_is_malformed_owner():
    result = _attest(USER, owner=lambda port: (PID,))
    assert result == attest.AttestResult(False, None, (MALFORMED_OWNER,))


# ── 6. the clock ──

def _raises():
    raise RuntimeError('clock gone')


@pytest.mark.parametrize('clock', [_raises, lambda: math.nan, lambda: math.inf],
                         ids=['raises', 'nan', 'inf'])
def test_clock_fault_gives_reader_error_with_no_binding(clock):
    result = _attest(USER, clock=clock)
    assert result == attest.AttestResult(False, None, (READER_ERROR,))


# ── 7. failure order and truthiness ──

def test_failure_tuple_order_is_fixed():
    info = ProcessInfo(alive=False, creation_time=None, ancestors=(), in_core_job=False)
    result = _attest(info, user_allowed=False)
    assert result.failures == (DEAD, CREATION_TIME_UNREADABLE, LAUNCHER_UNPROVEN,
                               OUTSIDE_CORE_JOB)


def test_core_job_must_be_true_not_truthy_so_outside_is_reported():
    info = _replace(EXECUTION, in_core_job=1)
    result = _attest(info, user_allowed=False)
    assert result.ok is False
    assert result.failures == (OUTSIDE_CORE_JOB,)


# ── 8. binding fields ──

def test_binding_fields_and_execution_flag():
    execution = _attest(EXECUTION, user_allowed=False)
    assert execution.ok is True
    assert execution.binding == attest.ProcessBinding(
        remote_port=PORT, pid=PID, creation_time=100.0, accepted_at=10.0,
        core_job_at_accept=True)
    assert execution.failures == ()

    user = _attest(USER)
    assert user.ok is True
    assert user.binding == attest.ProcessBinding(
        remote_port=PORT, pid=PID, creation_time=100.0, accepted_at=10.0,
        core_job_at_accept=False)


# ── 9. binding_valid: pid reuse is caught by the creation time ──

def test_binding_valid_refuses_a_changed_creation_time():
    binding = _attest(EXECUTION, user_allowed=False).binding
    recycled = _replace(EXECUTION, creation_time=999.0)
    result = attest.binding_valid(binding, read_process=lambda pid: recycled,
                                  clock=lambda: 10.5)
    assert result == attest.AttestResult(False, None, (CREATION_TIME_MISMATCH,))


def test_binding_valid_refuses_a_missing_binding_without_reading():
    reads = []
    result = attest.binding_valid(None, read_process=lambda pid: reads.append(pid) or EXECUTION,
                                  clock=lambda: 10.0)
    assert result.ok is False and reads == []


# ── 10. _finite ──

@pytest.mark.parametrize('value', [True, False, math.nan, math.inf, -math.inf, '1', None],
                         ids=['true', 'false', 'nan', 'inf', 'neg-inf', 'str', 'none'])
def test_finite_rejects_bool_and_non_finite(value):
    assert attest._finite(value) is False


@pytest.mark.parametrize('value', [0, -3, 1.5], ids=['zero', 'negative', 'float'])
def test_finite_accepts_plain_finite_numbers(value):
    assert attest._finite(value) is True
