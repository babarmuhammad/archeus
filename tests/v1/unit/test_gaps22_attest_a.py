"""T-1709: gap probes for archeus/node/attest.py, fail-closed branches no test pins yet.

Probes, highest risk first (file: archeus/node/attest.py):
 1. :238   an empty launcher name must not prove an empty ancestor entry (strict xfail)
 2. :183   a non-finite max age must not switch expiry off (strict xfail, judgement:
           test_nan_max_age_does_not_switch_expiry_off pins the same intent for NaN)
 3. :146   a bool or text clock at accept must issue no binding (strict xfail)
 4. :180   a bool or text clock at recheck must fail closed (strict xfail)
 5. :31-33 every failure code is a stable lowercase token with no path or secret
 6. :96-97 attest_peer reads the owner and the process table exactly once

Every reader is an injected plain function. No Win32, process, socket or file is touched.
"""

import re

import pytest

from archeus.node import attest

PORT = 51234
PID = 4242
CREATED = 100
WXC = 'wxc-exec'


def _owner(_port):
    return attest.PeerOwner(PID)


def _exec_process(_pid):
    return attest.ProcessInfo(True, CREATED, (WXC,), True)


def _clock(value=1.0):
    return lambda: value


def _binding(accepted_at=1.0):
    return attest.ProcessBinding(PORT, PID, CREATED, accepted_at, True)


@pytest.mark.xfail(strict=True, reason="archeus/node/attest.py:238 an empty launcher "
                   "matches an empty ancestor entry: malformed evidence is accepted")
def test_empty_launcher_does_not_prove_an_empty_ancestor():
    result = attest.attest_owner(
        remote_port=PORT, resolve_owner=_owner, clock=_clock(),
        read_process=lambda _pid: attest.ProcessInfo(True, CREATED, ('',), True),
        launcher='')
    assert result.ok is False
    assert result.binding is None
    assert result.failures


@pytest.mark.xfail(strict=True, reason="archeus/node/attest.py:183 an infinite max_age_s "
                   "makes every binding unexpiring, the switch the NaN pin forbids")
def test_non_finite_max_age_still_expires():
    result = attest.binding_valid(
        _binding(accepted_at=1.0), read_process=_exec_process, clock=_clock(1e9),
        max_age_s=float('inf'))
    assert result.ok is False
    assert result.failures == (attest.EXPIRED,)


@pytest.mark.xfail(strict=True, reason="archeus/node/attest.py:146 float() coerces a bool "
                   "or text clock, so a malformed clock issues a binding")
@pytest.mark.parametrize('clock_value', [True, '5.0'], ids=['bool', 'text'])
def test_a_bool_or_text_clock_issues_no_binding_at_accept(clock_value):
    result = attest.attest_owner(
        remote_port=PORT, resolve_owner=_owner, read_process=_exec_process,
        clock=_clock(clock_value))
    assert result.ok is False
    assert result.binding is None
    assert result.failures == (attest.READER_ERROR,)


@pytest.mark.xfail(strict=True, reason="archeus/node/attest.py:180 float() coerces a bool "
                   "or text clock at recheck, so a malformed clock keeps a binding alive")
@pytest.mark.parametrize('clock_value, accepted_at', [(True, 1.0), ('5.0', 4.5)],
                         ids=['bool', 'text'])
def test_a_bool_or_text_clock_fails_closed_at_recheck(clock_value, accepted_at):
    result = attest.binding_valid(
        _binding(accepted_at=accepted_at), read_process=_exec_process,
        clock=_clock(clock_value))
    assert result.ok is False
    assert result.failures == (attest.READER_ERROR,)


def test_every_failure_code_is_a_stable_lowercase_token():
    codes = {value for name, value in vars(attest).items()
             if name.isupper() and isinstance(value, str) and not name.startswith('DEFAULT')}
    assert codes
    token = re.compile(r'^[a-z_]+$')
    assert all(token.match(code) for code in codes)

    scenarios = [
        attest.attest_owner(remote_port=PORT, resolve_owner=lambda _p: attest.PeerOwner(None),
                            read_process=_exec_process, clock=_clock()),
        attest.attest_owner(remote_port=PORT, resolve_owner=_owner,
                            read_process=lambda _p: attest.ProcessInfo(
                                False, None, ('x',), False),
                            clock=_clock()),
        attest.attest_peer(remote_port=PORT, resolve_owner=_owner,
                           read_process=lambda _p: attest.ProcessInfo(
                               True, CREATED, (WXC,), True),
                           clock=_clock()),
        attest.binding_valid(_binding(), read_process=lambda _p: attest.ProcessInfo(
            True, CREATED + 1, (), False), clock=_clock()),
    ]
    reported = {code for result in scenarios for code in result.failures}
    assert reported
    assert reported <= codes
    assert all(token.match(code) for code in reported)


def test_attest_peer_reads_the_owner_and_the_process_once():
    owner_calls, process_calls = [], []

    def owner(port):
        owner_calls.append(port)
        return attest.PeerOwner(PID)

    def process(pid):
        process_calls.append(pid)
        return attest.ProcessInfo(True, CREATED, (), False, same_session=True,
                                  outside_core=True)

    result = attest.attest_peer(remote_port=PORT, resolve_owner=owner, read_process=process,
                                clock=_clock())
    assert result.ok is True
    assert result.binding.core_job_at_accept is False
    assert owner_calls == [PORT]
    assert process_calls == [PID]
