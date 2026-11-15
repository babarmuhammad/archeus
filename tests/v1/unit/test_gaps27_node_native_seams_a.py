"""Card T-1961: pure seams of mxc_native, win32_mxc and origin_native probed against scripted
Win32 and iphlp answers. No DLL is loaded and no native call is made: every kernel function
is a fake, and ctypes is used only for the in-memory layout of the structs and buffers the
real calls would fill. Each strict xfail names the source line where the defect sits."""

import ctypes
import os
import struct

import pytest

from archeus.node import mxc_native as mn
from archeus.node import origin_native as on
from archeus.node import win32_mxc as w
from archeus.node.mxc import MxcUnavailable

CORE = 8731
CORE_PID = 8000
PEER = 54321
SESSION = 2
FILE_ACCESS = 0x40000000


@pytest.fixture(autouse=True)
def no_native_load(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError('a native library was loaded')

    monkeypatch.setattr(ctypes, 'WinDLL', refuse, raising=False)
    monkeypatch.setattr(ctypes, 'get_last_error', lambda: 0, raising=False)


def _refused(call):
    try:
        call()
    except Exception:
        return True
    return False


def _store(ref, value):
    ref._obj.value = value
    return 1


def make_win32(functions, tmp_path):
    api = object.__new__(w.Win32Api)
    api.functions = functions
    api.private_directory = os.path.abspath(str(tmp_path))
    return api


class PolicyKernel:
    def __init__(self, *, file_result=99, write_count=None):
        self.file_result = file_result
        self.write_count = write_count or (lambda size: size)
        self.written = bytearray()
        self.closed, self.deleted = [], []
        self.next_handle = 200
        self.functions = {
            'CreateFileW': self.create_file,
            'GetFileInformationByHandleEx': self.file_info,
            'WriteFile': self.write_file,
            'DeleteFileW': self.delete_file,
            'CloseHandle': self.close_handle,
        }

    def create_file(self, name, access, share, security, disposition, flags, template):
        if access == FILE_ACCESS:
            return self.file_result
        self.next_handle += 1
        return self.next_handle

    def file_info(self, handle, info_class, buffer, size):
        buffer._obj.attributes = 0x10
        return 1

    def write_file(self, handle, chunk, size, count, overlapped):
        reported = self.write_count(size)
        self.written += chunk[:reported]
        count._obj.value = reported
        return 1

    def delete_file(self, name):
        self.deleted.append(name)
        return 1

    def close_handle(self, handle):
        self.closed.append(handle)
        return 1


class MxcApi:
    def __init__(self, path=r'C:\private\policy.json'):
        self.path = path
        self.handles = []
        self.removed = []

    def protected_policy(self, data):
        handle = object()
        self.handles.append(handle)
        return self.path, handle

    def remove_policy(self, path, handle):
        self.removed.append((path, handle))


class PipeApi:
    def __init__(self):
        self.delivered = bytearray()

    def read(self, handle, size):
        return b''

    def write(self, handle, data):
        self.delivered += data
        return 1000

    def poll(self, handle):
        return 0

    def close_handle(self, handle):
        return None


class IphlpTable:
    def __init__(self, blob):
        self.blob = blob

    def GetExtendedTcpTable(self, buffer, size, order, family, table_class, reserved):
        if buffer is None:
            size._obj.value = len(self.blob)
            return 122
        ctypes.memmove(buffer, self.blob, min(len(self.blob), size._obj.value))
        size._obj.value = len(self.blob)
        return 0


class OriginApi:
    def __init__(self, table):
        self.table = table

    def process(self, pid, jobs):
        return self.table.get(pid)

    def core_pid(self):
        return CORE_PID

    def core_session(self):
        return SESSION

    def tcp_rows(self):
        return []


def proc(parent, created, name, *, alive=True):
    return on.RawProcess(alive=alive, creation_time=created, parent_pid=parent, name=name,
                         session_id=SESSION, in_jobs=False)


def readers(table):
    return on.native_readers(OriginApi(table), core_port=CORE, jobs=lambda: ())


def chain_table(depth, *, parent_of_last=CORE_PID):
    table = {CORE_PID: proc(1, 10, 'python.exe')}
    pids = [4124] + [2000 + i for i in range(depth - 1)]
    for index, pid in enumerate(pids):
        parent = pids[index + 1] if index + 1 < len(pids) else parent_of_last
        table[pid] = proc(parent, 1000 - index, f'n{index}.exe')
    return table


def test_a_policy_handle_that_is_invalid_is_refused_and_leaves_no_lease(tmp_path):
    kernel = PolicyKernel(file_result=w.INVALID_HANDLE)
    api = make_win32(kernel.functions, tmp_path)
    with pytest.raises(w.Win32Error, match='CreateFileW'):
        api.protected_policy(b'{}')
    assert kernel.written == bytearray()
    assert w.INVALID_HANDLE not in kernel.closed


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="archeus/node/win32_mxc.py:154 a NULL CreateFileW answer is not "
                          "INVALID_HANDLE_VALUE, so it passes the check and becomes the "
                          "policy lease; remove_policy later cannot close it")
def test_a_null_policy_handle_is_refused_not_leased(tmp_path):
    kernel = PolicyKernel(file_result=None)
    api = make_win32(kernel.functions, tmp_path)
    assert _refused(lambda: api.protected_policy(b'{}')) is True


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="archeus/node/win32_mxc.py:164 a WriteFile count above the chunk is "
                          "accepted and the offset jumps past the payload, so a short policy "
                          "file is leased as complete")
def test_a_write_that_claims_more_bytes_than_it_was_given_is_refused(tmp_path):
    kernel = PolicyKernel(write_count=lambda size: size + 10)
    api = make_win32(kernel.functions, tmp_path)
    assert _refused(lambda: api.protected_policy(b'x' * 100)) is True


def test_a_policy_write_that_is_exact_and_short_completes_the_whole_payload(tmp_path):
    kernel = PolicyKernel(write_count=lambda size: min(size, 7))
    api = make_win32(kernel.functions, tmp_path)
    data = bytes(range(256)) * 3
    path, lease = api.protected_policy(data)
    assert bytes(kernel.written) == data
    assert path.endswith('.json') and lease.file == 99


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="archeus/node/win32_mxc.py:303-310 a successful ReadFile that moves "
                          "zero bytes is reported as EOF (b''), closing stdout early; the "
                          "pipe had promised data, so the answer is pending (None)")
def test_a_pipe_read_that_succeeds_with_no_bytes_is_pending_not_eof(tmp_path):
    functions = {
        'PeekNamedPipe': lambda h, buf, size, done, avail, left: _store(avail, 6),
        'ReadFile': lambda h, buf, size, count, overlapped: _store(count, 0),
    }
    api = make_win32(functions, tmp_path)
    assert api.read(1, 64) is None


def test_a_pipe_read_returns_exactly_the_bytes_the_kernel_counted(tmp_path):
    functions = {
        'PeekNamedPipe': lambda h, buf, size, done, avail, left: _store(avail, 9),
        'ReadFile': lambda h, buf, size, count, overlapped: (
            ctypes.memmove(buf, b'abcdefghi', size), _store(count, 3))[1],
    }
    api = make_win32(functions, tmp_path)
    assert api.read(1, 64) == b'abc'


@pytest.mark.parametrize('high, low, expected',
                         [(0xFFFFFFFF, 0xFFFFFFFF, 2 ** 64 - 1), (1, 0, 2 ** 32), (0, 7, 7)],
                         ids=['all-bits', 'high-only', 'low-only'])
def test_creation_time_keeps_every_bit_of_the_stamp(tmp_path, high, low, expected):
    def times(process, *refs):
        refs[0]._obj.high = high
        refs[0]._obj.low = low
        return 1

    api = make_win32({'GetProcessTimes': times}, tmp_path)
    assert api.creation_time('proc') == expected


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="archeus/node/mxc_native.py:65 a policy path the api repeats "
                          "overwrites the live lease in _policies, so the first handle is "
                          "never released and its policy file stays held")
def test_a_mxc_policy_path_the_api_repeats_does_not_orphan_the_first_lease():
    api = MxcApi()
    transport = mn.Transport(api, None)
    transport.stage_policy({'process': {}})
    first = api.handles[0]
    refused = _refused(lambda: transport.stage_policy({'process': {}}))
    assert refused or first in [handle for _, handle in api.removed]


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="archeus/node/mxc_native.py:62 a non-string policy path raises "
                          "TypeError from ntpath.isabs before the lease is released at line 63, "
                          "so the handle leaks and the refusal is not MxcUnavailable")
def test_a_non_string_policy_path_is_refused_and_its_lease_released():
    api = MxcApi(path=None)
    transport = mn.Transport(api, None)
    with pytest.raises(MxcUnavailable):
        transport.stage_policy({'process': {}})
    assert api.removed == [(None, api.handles[0])]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="archeus/node/mxc_native.py:300-301 a stdin write that reports more "
                          "bytes than it was given advances the offset past the payload and the "
                          "rest of the input is dropped silently instead of refused")
def test_a_stdin_write_that_claims_more_than_it_was_given_is_refused():
    api = PipeApi()
    transport = mn.Transport(api, None, clock=lambda: 0.0, pause=lambda seconds: None)
    proc_ = mn.Process(transport, 'proc', 'thread', 4, 1000, ('in', 'out', 'err'), None, 5)
    proc_.stdin.write(b'abcdef')
    assert _refused(lambda: proc_.wait(timeout=5)) is True


def test_a_stdin_write_that_takes_exactly_its_payload_is_delivered_once():
    api = PipeApi()
    api.write = lambda handle, data: (api.delivered.extend(data), len(data))[1]
    transport = mn.Transport(api, None, clock=lambda: 0.0, pause=lambda seconds: None)
    proc_ = mn.Process(transport, 'proc', 'thread', 4, 1000, ('in', 'out', 'err'), None, 5)
    proc_.stdin.write(b'abcdef')
    assert proc_.wait(timeout=5) == 0
    assert bytes(api.delivered) == b'abcdef'


def test_a_huge_output_bound_is_kept_exact_and_the_total_is_twice_it():
    transport = mn.Transport(MxcApi(), None, output_limit=2 ** 80)
    assert (transport.output_limit, transport.total_limit) == (2 ** 80, 2 ** 81)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="archeus/node/origin_native.py:83-84 a dead intermediate parent ends "
                          "the walk with no Core found, so outside_core reads True for a process "
                          "Core spawned; attest.py:31-32 requires False when a Core process is "
                          "among the ancestors")
def test_a_core_descendant_behind_a_dead_parent_is_not_outside_core():
    table = {
        4124: proc(200, 500, 'child.exe'),
        200: proc(CORE_PID, 100, 'wrapper.exe', alive=False),
        CORE_PID: proc(1, 10, 'python.exe'),
    }
    assert readers(table).read_process(4124).outside_core is False


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="archeus/node/origin_native.py:81 a chain deeper than MAX_ANCESTORS "
                          "stops before Core, so outside_core reads True for a Core descendant; "
                          "attest.py:31-32 requires False when a Core process is an ancestor")
def test_a_core_descendant_deeper_than_the_ancestor_cap_is_not_outside_core():
    assert readers(chain_table(40)).read_process(4124).outside_core is False


@pytest.mark.parametrize('depth', [1, 5])
def test_a_core_descendant_within_the_cap_is_inside_core(depth):
    info = readers(chain_table(depth)).read_process(4124)
    assert info.outside_core is False
    assert len(info.ancestors) == depth - 1


def test_the_launcher_ancestor_is_named_in_lower_case_without_its_suffix():
    table = {
        4124: proc(200, 100, 'child.exe'),
        200: proc(CORE_PID, 50, 'WXC-EXEC.EXE'),
        CORE_PID: proc(1, 10, 'python.exe'),
    }
    info = readers(table).read_process(4124)
    assert info.ancestors == ('wxc-exec',)
    assert info.outside_core is False


def test_port_decodes_network_order_and_stays_within_sixteen_bits_for_any_dword():
    assert on._port(0x8813) == 5000
    assert on._port(0) == 0
    for value in (0xFFFF, 0x12345678, 0xFFFFFFFF):
        assert 0 <= on._port(value) <= 0xFFFF


def test_address_decodes_the_four_octets_in_memory_order():
    assert on._address(0x0100007F) == '127.0.0.1'
    assert on._address(0) == '0.0.0.0'
    assert on._address(0xFFFFFFFF) == '255.255.255.255'


def test_a_tcp_table_that_claims_more_rows_than_it_holds_yields_no_rows():
    blob = struct.pack('<I', 0xFFFFFFFF) + bytes(24)
    api = object.__new__(on.Win32OriginApi)
    api.iphlp = IphlpTable(blob)
    with pytest.raises((ValueError, OverflowError, OSError)):
        api.tcp_rows()
