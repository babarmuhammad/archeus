"""T-1685: round-24 gap probes for `archeus/node/origin_native.py`. The api is a fake; the real
`Win32OriginApi` is built with `object.__new__` and a fake kernel, so no DLL loads and no handle
is opened. Nothing is attested against a real socket or process.

  1 a peer row owned by pid 0 names no owner, even on the exact loopback pair
  2 a child whose creation time cannot be read ends the ancestor walk at once
  3 a process probe with no Job handles never asks IsProcessInJob, and still closes its handle
  4 a pid missing from the process snapshot reads as parent 0 with no name, which ends a chain
  5 an api failure during a process read propagates, and no ProcessInfo is produced

Already pinned and not repeated: the owner's exact-row rule and near misses (test_origin_native
test_a_row_that_is_not_the_direct_loopback_peer_names_no_owner), the parent-recycling rule
(test_a_parent_created_after_its_child_is_a_recycled_pid_and_ends_the_chain), the failed
snapshot and failed Job probe (test_gaps2_node_origin_native.py), and the null Job handle.
"""

import pytest

from archeus.node import origin_native as on
from archeus.node.origin_native import ESTABLISHED, RawProcess, TcpRow, native_readers

CORE_PID = 8000
PEER = 54321
CORE = 8731


class Api:
    def __init__(self, table, rows=()):
        self.table, self.rows = table, list(rows)

    def tcp_rows(self):
        return list(self.rows)

    def core_pid(self):
        return CORE_PID

    def core_session(self):
        return 2

    def snapshot(self):
        return {}

    def process(self, pid, jobs, *, rows=None):
        return self.table.get(pid)


def proc(pid, parent, creation, name, *, alive=True, session=2, jobs=False):
    return RawProcess(alive=alive, creation_time=creation, parent_pid=parent, name=name,
                      session_id=session, in_jobs=jobs)


def test_a_peer_row_owned_by_pid_zero_names_no_owner():
    row = TcpRow('127.0.0.1', PEER, '127.0.0.1', CORE, ESTABLISHED, 0)
    readers = native_readers(Api({}, rows=[row]), core_port=CORE, jobs=lambda: ())
    assert readers.resolve_owner(PEER).pid is None


def test_a_child_whose_creation_time_is_unreadable_ends_the_ancestor_walk_at_once():
    def table(child_creation):
        return {4124: proc(4124, 100, child_creation, 'curl.exe'),
                100: proc(100, 0, 10, 'services.exe')}

    known = native_readers(Api(table(200)), core_port=CORE, jobs=lambda: ())
    assert known.read_process(4124).ancestors == ('services',)

    unknown = native_readers(Api(table(None)), core_port=CORE, jobs=lambda: ())
    info = unknown.read_process(4124)
    assert info.ancestors == ()
    assert info.creation_time is None


class Kernel:
    def __init__(self):
        self.calls = []

    def OpenProcess(self, access, inherit, pid):
        self.calls.append(('open', pid))
        return 5

    def WaitForSingleObject(self, handle, timeout):
        return on.WAIT_TIMEOUT

    def GetProcessTimes(self, handle, *refs):
        return 1

    def IsProcessInJob(self, handle, job, inside):
        self.calls.append(('job', job))
        return 1

    def CloseHandle(self, handle):
        self.calls.append(('close', handle))
        return 1

    def ProcessIdToSessionId(self, pid, ref):
        return 1

    def CreateToolhelp32Snapshot(self, flags, pid):
        return 9

    def Process32FirstW(self, snapshot, ref):
        return 0

    def Process32NextW(self, snapshot, ref):
        return 0


def real_api(kernel):
    api = object.__new__(on.Win32OriginApi)
    api.kernel = kernel
    api.iphlp = None
    return api


def test_a_probe_with_no_job_handles_never_asks_a_job_and_still_closes_its_handle():
    kernel = Kernel()
    info = real_api(kernel).process(4124, ())
    assert info.in_jobs is False and info.alive is True
    assert [c for c in kernel.calls if c[0] == 'job'] == []
    assert ('close', 5) in kernel.calls


def test_a_pid_missing_from_the_snapshot_reads_as_parent_zero_with_no_name():
    info = real_api(Kernel()).process(4124, ())
    assert info.parent_pid == 0
    assert info.name == ''


def test_an_api_failure_during_a_process_read_propagates_and_yields_no_process_info():
    class Failing(Api):
        def process(self, pid, jobs, *, rows=None):
            raise OSError('OpenProcess denied')

    readers = native_readers(Failing({}), core_port=CORE, jobs=lambda: ())
    with pytest.raises(OSError, match='OpenProcess denied'):
        readers.read_process(4124)
