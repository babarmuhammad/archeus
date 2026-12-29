import ctypes
import os
import socket
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.node import broker_bridge as bridge_mod
from archeus.node import origin_native
from archeus.node import win32_mxc as mxc

REQUEST = (b'POST /v1/messages?beta=true HTTP/1.1\r\nHost: 127.0.0.1:9\r\n'
           b'Authorization: Bearer brk_x\r\nContent-Length: 2\r\n\r\n{}')
CORE = 999


class SilentPipe:
    def __init__(self):
        self.gate = threading.Event()
        self.shut = self.closed = False

    def sendall(self, data):
        pass

    def recv(self, n):
        self.gate.wait(3)              # bounded, so a bridge that never cuts fails rather than hangs
        return b''

    def shutdown(self, how):
        self.shut = True
        self.gate.set()

    def close(self):
        self.closed = True


def test_a_silent_pipe_is_cut_when_idle_and_frees_its_slot():
    pipe = SilentPipe()
    bridge = bridge_mod.Bridge(lambda: pipe, concurrent=1, idle_s=10.0, relay_idle_s=0.2)
    server, client = socket.socketpair()
    try:
        client.sendall(REQUEST)
        worker = threading.Thread(target=bridge.serve, args=(server,), daemon=True)
        worker.start()
        worker.join(2)
        assert not worker.is_alive()
        assert pipe.shut and pipe.closed
        assert bridge._slots.acquire(blocking=False)
    finally:
        client.close()
        server.close()
        bridge.close()


class _Kernel:
    """kernel32 for one readers call: *table* is {pid: (parent, exe, created)}."""

    def __init__(self, table):
        self.table, self.snapshots, self.pending = table, 0, []

    def OpenProcess(self, access, inherit, pid):
        return pid if pid in self.table else 0

    def CloseHandle(self, handle):
        return 1

    def WaitForSingleObject(self, handle, ms):
        return origin_native.WAIT_TIMEOUT

    def GetProcessTimes(self, handle, *times):
        times[0]._obj.low, times[0]._obj.high = self.table[handle][2], 0
        return 1

    def IsProcessInJob(self, handle, job, inside):
        inside._obj.value = 0
        return 1

    def CreateToolhelp32Snapshot(self, flags, pid):
        self.snapshots += 1
        self.pending = list(self.table.items())
        return 7

    def Process32FirstW(self, snapshot, entry):
        return self.Process32NextW(snapshot, entry)

    def Process32NextW(self, snapshot, entry):
        if not self.pending:
            return 0
        pid, (parent, exe, _) = self.pending.pop(0)
        entry._obj.pid, entry._obj.parent, entry._obj.exe = pid, parent, exe
        return 1

    def ProcessIdToSessionId(self, pid, session):
        session._obj.value = 1
        return 1

    def GetCurrentProcessId(self):
        return CORE


def test_one_ancestry_walk_takes_one_process_snapshot():
    kernel = _Kernel({500: (400, 'claude.exe', 100), 400: (300, 'a.exe', 90),
                      300: (200, 'b.exe', 80), 200: (100, 'c.exe', 70),
                      100: (0, 'd.exe', 60)})
    api = object.__new__(origin_native.Win32OriginApi)
    api.kernel, api.iphlp = kernel, None
    info = origin_native.native_readers(api, core_port=1, jobs=lambda: ()).read_process(500)
    assert info.ancestors == ('a', 'b', 'c', 'd')
    assert kernel.snapshots == 1


@pytest.fixture
def bare_mxc(monkeypatch):
    monkeypatch.setattr(ctypes, 'get_last_error', lambda: 29, raising=False)
    api = object.__new__(mxc.Win32Api)
    api.private_directory = 'C:\\private'
    api.functions = {name: (lambda *args: 1) for name in mxc.SIGNATURES}
    return api


def test_a_failed_write_still_deletes_the_policy_when_its_close_also_fails(bare_mxc):
    api, calls = bare_mxc, []

    def info(handle, kind, ref, size):
        ref._obj.attributes = 0x10
        return 1

    api.functions.update({
        'CreateFileW': lambda path, *args: 5 if path.endswith('.json') else 11,
        'GetFileInformationByHandleEx': info,
        'WriteFile': lambda *args: 0,
        'CloseHandle': lambda handle: calls.append(('close', handle)) or (0 if handle == 5 else 1),
        'DeleteFileW': lambda path: calls.append(('delete', path)) or 1,
    })
    with pytest.raises(mxc.Win32Error, match='WriteFile'):
        api.protected_policy(b'{}')
    assert [call for call in calls if call[0] == 'delete']
