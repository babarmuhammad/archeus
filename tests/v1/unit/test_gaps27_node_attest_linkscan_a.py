"""T-1918: probes for archeus/node/attest.py and archeus/node/linkscan.py not pinned by
the existing attest and linkscan suites.

Attest: integers beyond float range reach math.isfinite and escape as OverflowError
instead of a no-evidence result (four strict xfails); edge probes for zero, infinite
and negative timestamps. The module holds no digest, record file or node name, so
those parts of the card do not apply here.

Linkscan: real hard links and drive-relative or dot-dot roots on tmp_path; no
symlink, junction or network path is needed. No source defect found in linkscan.
"""

import os

import pytest

from archeus.node import attest, linkscan

PORT = 51234
PID = 4242
CREATED = 100.0
WXC = 'wxc-exec'
HUGE = 10 ** 400


def _owner(_port):
    return attest.PeerOwner(PID)


def _exec(creation_time=CREATED):
    return attest.ProcessInfo(True, creation_time, (WXC,), True)


def _clock(value=1.0):
    return lambda: value


def _binding(accepted_at=1.0, creation_time=CREATED):
    return attest.ProcessBinding(PORT, PID, creation_time, accepted_at, True)


def _link(source, destination):
    try:
        os.link(source, destination)
    except OSError as err:
        pytest.skip('hardlinks unavailable: %s' % err)


def test_zero_creation_time_is_a_readable_instance_at_accept_and_recheck():
    result = attest.attest_owner(
        remote_port=PORT, resolve_owner=_owner, clock=_clock(),
        read_process=lambda _pid: _exec(creation_time=0))
    assert result.ok is True
    assert result.binding.creation_time == 0
    recheck = attest.binding_valid(
        result.binding, read_process=lambda _pid: _exec(creation_time=0), clock=_clock(1.5))
    assert recheck.ok is True


@pytest.mark.parametrize('accepted_at', [float('inf'), float('-inf')], ids=['future', 'ancient'])
def test_a_non_finite_accept_time_expires_without_reading_the_table(accepted_at):
    reads = []

    def read(pid):
        reads.append(pid)
        return _exec()

    result = attest.binding_valid(
        _binding(accepted_at=accepted_at), read_process=read, clock=_clock(1.0))
    assert result.ok is False
    assert result.failures == (attest.EXPIRED,)
    assert reads == []


def test_a_binding_read_at_its_own_accept_instant_is_valid():
    result = attest.binding_valid(
        _binding(accepted_at=5.0), read_process=lambda _pid: _exec(), clock=_clock(5.0))
    assert result.ok is True


def test_a_negative_finite_clock_is_a_valid_timestamp_at_accept_and_recheck():
    accepted = attest.attest_owner(
        remote_port=PORT, resolve_owner=_owner, clock=_clock(-5.0),
        read_process=lambda _pid: _exec())
    assert accepted.ok is True
    assert accepted.binding.accepted_at == -5.0
    recheck = attest.binding_valid(
        accepted.binding, read_process=lambda _pid: _exec(), clock=_clock(-4.0))
    assert recheck.ok is True


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/attest.py:149 _finite(accepted_at) calls math.isfinite on an int "
    "beyond float range: OverflowError escapes attest_owner, though the module "
    "contract (attest.py:8-9) says a malformed answer is no evidence"))
def test_huge_integer_clock_at_accept_issues_no_binding():
    result = attest.attest_owner(
        remote_port=PORT, resolve_owner=_owner, read_process=lambda _pid: _exec(),
        clock=_clock(HUGE))
    assert result.ok is False
    assert result.binding is None
    assert result.failures == (attest.READER_ERROR,)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/attest.py:187 _finite(now) (and _finite(max_age_s)) calls "
    "math.isfinite on an int beyond float range: OverflowError escapes binding_valid "
    "instead of EXPIRED or READER_ERROR"))
def test_huge_integer_clock_at_recheck_fails_closed():
    result = attest.binding_valid(
        _binding(accepted_at=1.0), read_process=lambda _pid: _exec(), clock=_clock(HUGE))
    assert result.ok is False
    assert result.binding is None


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/attest.py:218 _alive_failures -> _finite(info.creation_time) calls "
    "math.isfinite on an int beyond float range: OverflowError escapes binding_valid "
    "(called at attest.py:198) instead of CREATION_TIME_UNREADABLE"))
def test_huge_integer_creation_time_at_recheck_fails_closed():
    result = attest.binding_valid(
        _binding(accepted_at=1.0), read_process=lambda _pid: _exec(creation_time=HUGE),
        clock=_clock(1.5))
    assert result.ok is False
    assert result.binding is None
    assert attest.CREATION_TIME_UNREADABLE in result.failures or attest.CREATION_TIME_MISMATCH in result.failures


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/attest.py:133 _finite(info.creation_time) calls math.isfinite on an "
    "int beyond float range: OverflowError escapes attest_owner, not a fail-closed "
    "result with failures"))
def test_huge_integer_creation_time_at_accept_is_reported_as_unreadable():
    result = attest.attest_owner(
        remote_port=PORT, resolve_owner=_owner, clock=_clock(),
        read_process=lambda _pid: _exec(creation_time=HUGE))
    assert result.ok is False
    assert attest.CREATION_TIME_UNREADABLE in result.failures


def test_a_hardlink_pair_wholly_outside_the_root_is_not_reported(tmp_path):
    outside = tmp_path / 'outside'
    scan = tmp_path / 'scan'
    outside.mkdir()
    scan.mkdir()
    (scan / 'plain.txt').write_bytes(b'x')
    (outside / 'a').write_bytes(b'y')
    _link(str(outside / 'a'), str(outside / 'b'))
    assert linkscan.multi_linked_files(str(scan)) == []


def test_dot_dot_in_the_root_resolves_before_the_scan(tmp_path):
    scan = tmp_path / 'scan'
    (scan / 'sub').mkdir(parents=True)
    (scan / 'x').write_bytes(b'x')
    _link(str(scan / 'x'), str(scan / 'sub' / 'y'))
    found = linkscan.multi_linked_files(str(tmp_path / 'scan' / 'sub' / '..'))
    assert found == ['sub/y', 'x']
    assert all('..' not in name for name in found)


def test_drive_relative_root_resolves_against_its_drive_cwd(tmp_path, monkeypatch):
    scan = tmp_path / 'scan'
    scan.mkdir()
    (scan / 'x').write_bytes(b'x')
    _link(str(scan / 'x'), str(scan / 'y'))
    monkeypatch.chdir(tmp_path)
    drive = os.path.splitdrive(str(tmp_path))[0]
    assert linkscan.multi_linked_files(drive + 'scan') == ['x', 'y']
