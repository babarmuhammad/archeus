"""ADR-0054 slice 3, pure part: origin attestation for a named-pipe client.

Fakes only: the client PID, the process table and the Job membership are plain
callables, and the launch record is a dict Core would fill at launch. Nothing
here opens a pipe, reads a real process or touches Win32.
"""

import math

import pytest

from archeus.api import origin
from archeus.node import attest

PID = 4242
CT = 1000.0
LAUNCHED = {PID: CT}
ACCEPTED = 10.0

EXECUTION = attest.ProcessInfo(alive=True, creation_time=CT, ancestors=('wxc-exec',),
                               in_core_job=True)
USER_SHAPED = attest.ProcessInfo(alive=True, creation_time=CT, ancestors=('explorer.exe',),
                                 in_core_job=False, same_session=True, outside_core=True)


def _attest(info, *, launched=LAUNCHED, pid=PID, reader=None, clock=lambda: ACCEPTED):
    return attest.attest_pipe_client(
        client_pid=lambda: pid,
        read_process=reader or (lambda p: info),
        clock=clock,
        launched=launched,
    )


def _replace(info, **changes):
    return info._replace(**changes)


def test_a_launched_execution_in_the_job_is_attested_as_execution():
    result = _attest(EXECUTION)
    assert result.ok and result.failures == ()
    binding = result.binding
    assert (binding.pid, binding.creation_time, binding.core_job_at_accept) == (PID, CT, True)
    assert binding.accepted_at == ACCEPTED


def test_an_unknown_pid_is_refused_without_reading_the_process():
    reads = []

    def reader(pid):
        reads.append(pid)
        return EXECUTION

    result = _attest(EXECUTION, pid=PID + 1, reader=reader)
    assert not result.ok and result.binding is None
    assert result.failures == (attest.UNKNOWN_PID,)
    assert reads == []


def test_a_recycled_pid_with_another_creation_time_is_refused():
    result = _attest(_replace(EXECUTION, creation_time=CT + 1))
    assert not result.ok and result.binding is None
    assert result.failures == (attest.CREATION_TIME_MISMATCH,)


def test_a_pid_outside_the_core_job_is_refused():
    result = _attest(_replace(EXECUTION, in_core_job=False))
    assert not result.ok and result.binding is None
    assert result.failures == (attest.OUTSIDE_CORE_JOB,)


def test_a_dead_pid_is_refused():
    result = _attest(_replace(EXECUTION, alive=False))
    assert not result.ok and result.failures == (attest.DEAD,)


@pytest.mark.parametrize('creation_time', [None, math.nan, math.inf])
def test_an_unreadable_creation_time_is_refused(creation_time):
    result = _attest(_replace(EXECUTION, creation_time=creation_time))
    assert not result.ok and result.binding is None
    assert result.failures == (attest.CREATION_TIME_UNREADABLE,)


@pytest.mark.parametrize('recorded', [None, True, math.nan])
def test_a_launch_record_that_is_not_a_clock_fails_closed(recorded):
    result = _attest(EXECUTION, launched={PID: recorded})
    assert not result.ok and result.binding is None
    assert result.failures == (attest.CREATION_TIME_UNREADABLE,)


def test_a_peer_with_no_launcher_ancestor_is_refused():
    result = _attest(_replace(EXECUTION, ancestors=('explorer.exe',)))
    assert not result.ok and result.failures == (attest.LAUNCHER_UNPROVEN,)


def test_a_user_shaped_peer_gets_no_pipe_binding():
    # attest_peer would accept this process as the user; the pipe path never does
    assert attest.attest_peer(remote_port=51234, resolve_owner=lambda p: attest.PeerOwner(PID),
                              read_process=lambda p: USER_SHAPED, clock=lambda: ACCEPTED).ok
    result = _attest(USER_SHAPED)
    assert not result.ok and result.binding is None
    assert attest.OUTSIDE_CORE_JOB in result.failures


def test_a_raising_pid_reader_is_no_evidence():
    def boom():
        raise OSError('pipe gone')

    result = attest.attest_pipe_client(client_pid=boom, read_process=lambda p: EXECUTION,
                                       clock=lambda: ACCEPTED, launched=LAUNCHED)
    assert not result.ok and result.failures == (attest.READER_ERROR,)


def test_a_pipe_binding_fails_recheck_after_pid_reuse():
    binding = _attest(EXECUTION).binding
    recycled = _replace(EXECUTION, creation_time=CT + 1)
    result = attest.binding_valid(binding, read_process=lambda p: recycled,
                                  clock=lambda: ACCEPTED)
    assert not result.ok and result.failures == (attest.CREATION_TIME_MISMATCH,)


def test_a_pipe_context_is_never_approved_by_the_core_registry():
    pipe_ctx = origin.PipeConnectionContext(pipe_name=r'\\.\pipe\archeus-fake',
                                            accept_generation='g1')
    registry = origin.CorePathRegistry([51234])
    evidence = origin.OriginEvidence(origin=origin.OriginClass.USER,
                                     path=origin.PathClass.DIRECT_LOCAL,
                                     process_binding=object(), accept_generation='g1',
                                     reason='attested')
    assert registry.approved(pipe_ctx, evidence) is False
    assert origin.validate_evidence(pipe_ctx, evidence) is False


# OWNER: ADR-0054 Decision 1 removes the wxc-exec launcher, so a native AppContainer child in
# the Core Job is refused here for having no launcher ancestor. Accepting it needs the
# AppContainer SID in ProcessInfo (no such field yet) and a changed launcher rule; the pinned
# test above keeps the old rule. Recommendation: ProcessInfo gains appcontainer_sid, checked
# against the SID of the profile Core created for that launch, and the launcher check goes.
@pytest.mark.xfail(strict=True, reason='OWNER: launcher ancestry still required for a native child')
def test_a_native_child_in_the_core_job_without_a_launcher_is_attested_as_execution():
    native = _replace(EXECUTION, ancestors=('archeus-core',))
    result = _attest(native)
    assert result.ok and result.binding.core_job_at_accept is True
