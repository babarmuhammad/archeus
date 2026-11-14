"""T-1702: the `win32_mxc` gaps left once test_gaps_node_win32_mxc.py, test_pins_node_win32_mxc.py,
test_win32_mxc.py and test_gaps20_node_win32_mxc_a.py are in place.

Probes: a failed close of the policy file inside remove_policy, a failed close of one
directory lease, and a failed GetExitCodeProcess. Every kernel32 entry is a plain callable
set on a bare Win32Api, so no handle, file or process is touched and the file runs on any OS.
"""

import ctypes as c

import pytest

from archeus.node import win32_mxc as w


def bare_api(monkeypatch):
    errors = [0]
    monkeypatch.setattr(c, 'get_last_error', lambda: errors[0], raising=False)
    api = object.__new__(w.Win32Api)
    api.functions = {name: (lambda *args: 1) for name in w.SIGNATURES}
    api.private_directory = 'C:\\private'
    api.errors = errors
    return api


# probe 1: win32_mxc.py:177-183 (a failed file close skips the delete, still frees directories)
def test_a_failed_policy_file_close_skips_the_delete_and_still_frees_the_directories(monkeypatch):
    api = bare_api(monkeypatch)
    calls = []
    api.functions['CloseHandle'] = lambda handle: calls.append(('close', handle)) or (
        0 if handle == 5 else 1)
    api.functions['DeleteFileW'] = lambda path: calls.append(('delete', path)) or 1
    api.errors[0] = 6
    with pytest.raises(w.Win32Error, match='CloseHandle: 6'):
        api.remove_policy('C:\\private\\p.json', w.PolicyLease(5, [11, 12, 13]))
    assert ('delete', 'C:\\private\\p.json') not in calls
    assert [call for call in calls if call[0] == 'close'] == [('close', 5), ('close', 13),
                                                              ('close', 12), ('close', 11)]


# probe 2 (strict xfail): win32_mxc.py:182-183 (remove_policy) and :173-175 (protected_policy):
# the release loop stops at the first failed CloseHandle, so the directories below it leak.
# Premise: test_gaps_node_win32_mxc.py::test_a_refused_delete_still_gives_back_every_leased_handle
# pins that every leased handle is given back when one step fails; a failed close is the sibling case.
@pytest.mark.xfail(strict=True, reason="win32_mxc.py:182-183 remove_policy release loop stops at the "
                   "first failed CloseHandle, leaving directory handles 11 open")
def test_one_failed_directory_close_still_gives_back_the_other_directories(monkeypatch):
    api = bare_api(monkeypatch)
    closed = []
    api.functions['CloseHandle'] = lambda handle: closed.append(handle) or (0 if handle == 12 else 1)
    api.functions['DeleteFileW'] = lambda path: 1
    api.errors[0] = 6
    with pytest.raises(w.Win32Error):
        api.remove_policy('C:\\private\\p.json', w.PolicyLease(5, [11, 12, 13]))
    assert closed == [5, 13, 12, 11]


# probe 3: win32_mxc.py:277-279 (a failed exit-code read is an error, never an exit code of 0)
def test_a_failed_exit_code_read_is_an_error_never_an_exit_code(monkeypatch):
    api = bare_api(monkeypatch)
    api.functions['WaitForSingleObject'] = lambda *args: 0
    api.functions['GetExitCodeProcess'] = lambda *args: 0
    api.errors[0] = 5
    with pytest.raises(w.Win32Error, match='GetExitCodeProcess: 5'):
        api.poll(4)
