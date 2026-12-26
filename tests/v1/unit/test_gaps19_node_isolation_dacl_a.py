"""T-1625: the token SID and DACL readers of archeus/node/isolation.py lines 2447-2498.

The Win32 names here are module globals bound under `if WINDOWS:` (isolation.py:2005),
not factory closures, so the card's seam premise is corrected: the `Host` harness from
test_pins_node_isolation_1850_2254 runs that block's AST against a faked ctypes and
exposes `give`, `fail`, `reject`, `acl` and `calls_of`. Its healthy answers are reused.

Probe 5 (NULL DACL) is not repeated: test_pins_node_isolation_1850_2254.py:796 asserts
the same list and freed descriptor. Probe 9 overlaps 802-806 there and adds the GetAce
call order and the free on the success path.
"""

import os

import pytest

from archeus.node import isolation as iso
from v1.unit.test_pins_node_isolation_1850_2254 import (
    DACL_SECURITY_INFORMATION, SE_OBJECT_TYPE, USER, Host, access_ace)


@pytest.fixture
def host():
    return Host()


# probe 1: isolation.py:2451-2459
def test_user_sid_open_failure_and_handle_close(host):
    host.fail('OpenProcessToken', 5)
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary._user_sid()
    assert (err.value.reason, err.value.detail) == ('token', 'winerror=5')
    assert host.closed == []


def test_user_sid_handle_closed_when_token_sid_raises(host):
    host.use_token()
    host.fail('ConvertSidToStringSidW', 87)
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary._user_sid()
    assert err.value.reason == 'token'
    assert host.closed == [0x101]


# probe 2: isolation.py:2462-2464. A failed GetTokenInformation never raises here:
# _token_buffer (isolation.py:2432-2433) returns (None, None), so the _WinFail path is
# reached through ConvertSidToStringSidW in _sid_str.
def test_user_sid_token_fault_becomes_unavailable(host):
    host.use_token()
    host.fail('ConvertSidToStringSidW', 87)
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary._user_sid()
    assert err.value.reason == 'token'
    assert 'ConvertSidToStringSidW failed' in err.value.detail
    assert 'winerror=87' in err.value.detail


# probe 3: isolation.py:2465-2467
def test_user_sid_empty_is_refused(host):
    host.use_token(user=None)
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary._user_sid()
    assert (err.value.reason, err.value.detail) == (
        'token', 'the process token names no user')
    assert host.closed == [0x101]


def test_user_sid_returns_the_token_user(host):
    host.use_token()
    assert host.boundary._user_sid() == USER


# probe 4: isolation.py:2477-2479
def test_dacl_named_info_failure_names_path(host, tmp_path):
    path = str(tmp_path / 'in.txt')
    host.dacl_error = 5
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary.dacl(path)
    assert (err.value.reason, err.value.detail) == ('dacl_unreadable', '%s: winerror=5' % path)
    (asked, kind, what) = host.calls_of('GetNamedSecurityInfoW')[-1][:3]
    assert (asked, kind, what) == (os.path.abspath(path), SE_OBJECT_TYPE,
                                   DACL_SECURITY_INFORMATION)
    assert host.freed == []


# probe 6: isolation.py:2484-2488
def test_dacl_acl_information_failure(host, tmp_path):
    path = str(tmp_path / 'in.txt')
    host.acl([access_ace(0, 'S-1-5', 0x1)])
    host.acl_info_fail = True
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary.dacl(path)
    assert (err.value.reason, err.value.detail) == (
        'dacl_unreadable', '%s: GetAclInformation winerror=5' % path)
    assert host.freed == [host.sd_addr]


# probe 7: isolation.py:2490-2492
def test_dacl_ace_read_failure_returns_nothing(host, tmp_path):
    path = str(tmp_path / 'in.txt')
    host.acl([access_ace(0, 'S-1-5', 0x1), access_ace(0, USER, 0x2)])
    host.ace_fail = (1,)
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary.dacl(path)
    assert (err.value.reason, err.value.detail) == (
        'dacl_unreadable', '%s: ACE 1 of 2 could not be read' % path)
    assert host.freed == [host.sd_addr]


# probe 8: isolation.py:2493-2495
def test_dacl_ace_past_end_is_malformed(host, tmp_path):
    path = str(tmp_path / 'in.txt')
    host.acl([access_ace(0, 'S-1-1-0', 0x1200A9)], in_use=12)
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary.dacl(path)
    assert (err.value.reason, err.value.detail) == (
        'dacl_malformed', '%s: ACE 0 runs past the ACL' % path)
    assert host.freed == [host.sd_addr]


# probe 9: isolation.py:2496-2498
def test_dacl_success_order_and_free(host, tmp_path):
    host.acl([access_ace(0, 'S-1-5', 0x1), access_ace(0, USER, 0x2)])
    assert host.boundary.dacl(str(tmp_path / 'in.txt')) == [
        (0, 'S-1-5', 0x1, 0), (0, USER, 0x2, 0)]
    assert [args[1] for args in host.calls_of('GetAce')] == [0, 1]
    assert host.freed == [host.sd_addr]


# probe 10: isolation.py:1929-1930 via dacl
def test_dacl_zero_size_ace_refused_via_parse_ace(host, tmp_path):
    host.acl([bytes(4)])
    with pytest.raises(iso.IsolationUnavailable) as err:
        host.boundary.dacl(str(tmp_path / 'in.txt'))
    assert (err.value.reason, err.value.detail) == ('dacl_malformed', 'an ACE of 0 bytes')
    assert host.freed == [host.sd_addr]
