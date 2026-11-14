"""T-1590: branch gaps of archeus/node/mxc_native.py lines 41-130 (AlreadyDraining,
Transport.__init__, stage_policy, start ordering, create_suspended head).

Candidate branches, highest risk first (file: archeus/node/mxc_native.py):
 1. :93-96    create_suspended pops the policy lease by path (an unstaged path is a KeyError)
              -- not probed: already pinned on purpose by
              test_gaps_node_mxc_native.py::test_unstaged_policy_path_is_refused_before_any_allocation
 2. :78-79    start refuses a None job before any child exists
 3. :83-84    job membership must be exactly True
 4. :85-90    a before_resume fault terminates the suspended child and never resumes it
 5. :59-66    stage_policy with a relative path removes the lease and refuses
 6. :48-57    Transport bounds: positive plain ints, total defaults to twice the output bound
 7. :98-103   create_suspended refuses a relative application path and a NUL before any pipe
 8. :104-107  three pipes in order (False, True, True), each pair kept
 9. :110-126  success closes the inherited child ends and keeps the parent ends
10. :116-118  a creation time that is not a positive int terminates the process

The Win32 seam is a fake ledger: every handle, process and policy file is a number or
string this file owns. No pipe, process, Job, file or policy is created for real, so the
file runs the same on Windows, Linux and macOS.
"""

from types import SimpleNamespace

import pytest

from archeus.node import mxc, mxc_native as native

APP = 'C:\\Archeus\\launcher.exe'
POLICY_PATH = 'C:\\Archeus\\policy.json'


class Boom(BaseException):
    """A fault that is not an Exception, to prove the cleanup path catches BaseException."""


class FakeWin32:
    def __init__(self):
        self.calls = []
        self.handle_seq = 100
        self.policy_path = POLICY_PATH
        self.pipes = []
        self.created = 2222
        self.in_job_answer = True
        self.resume_answer = 1
        self.resumes = []
        self.terminated = []
        self.closed = []
        self.removed = []
        self.deleted = []
        self.create_kw = None

    def _handle(self):
        self.handle_seq += 1
        return self.handle_seq

    def protected_policy(self, data):
        self.calls.append('protected_policy')
        handle = self._handle()
        return self.policy_path, handle

    def remove_policy(self, path, handle):
        self.removed.append((path, handle))

    def pipe(self, *, parent_reads):
        self.calls.append('pipe')
        parent, inherited = self._handle(), self._handle()
        self.pipes.append((parent_reads, parent, inherited))
        return parent, inherited

    def attribute_list(self, handles):
        self.calls.append('attribute_list')
        return ('attributes', tuple(handles))

    def delete_attribute_list(self, attributes):
        self.deleted.append(attributes)

    def create_process_w(self, **kw):
        self.calls.append('create')
        self.create_kw = kw
        return 'proc', 'thread', 4321

    def creation_time(self, process):
        return self.created

    def in_job(self, job, process):
        return self.in_job_answer

    def resume_thread(self, thread):
        self.resumes.append(thread)
        return self.resume_answer

    def terminate_process(self, process):
        self.terminated.append(process)

    def close_handle(self, handle):
        self.closed.append(handle)

    def poll(self, process):
        return None

    def read(self, handle, size):
        return None

    def write(self, handle, data):
        return len(data)


class FakeBoundary:
    def __init__(self):
        self.assigned = []

    def assign_job(self, job, process):
        self.assigned.append((job, process))


def _policy():
    return SimpleNamespace(raw={'process': {'cwd': 'C:\\Archeus\\work', 'timeout': 5000}})


def _staged(api=None):
    api = api or FakeWin32()
    boundary = FakeBoundary()
    transport = native.Transport(api, boundary)
    policy = _policy()
    path = transport.stage_policy(policy.raw)
    return api, boundary, transport, policy, path


def test_start_without_a_job_creates_nothing(monkeypatch):
    api, _boundary, transport, policy, path = _staged()
    before = list(api.calls)
    with pytest.raises(mxc.MxcUnavailable, match='Core-held Job required'):
        transport.start(None, [APP, path], policy=policy, policy_path=path)
    assert api.calls == before


@pytest.mark.parametrize('answer', [1, 'yes', None], ids=['one', 'string', 'none'])
def test_membership_must_be_exactly_true(answer):
    api, _boundary, transport, policy, path = _staged()
    api.in_job_answer = answer
    with pytest.raises(mxc.MxcUnavailable, match='membership unverified'):
        transport.start('job', [APP, path], policy=policy, policy_path=path)
    assert api.terminated == ['proc']
    assert api.resumes == []


def test_before_resume_fault_terminates_and_never_resumes():
    api, boundary, transport, policy, path = _staged()
    seen = []

    def hook(child):
        seen.append(child.pid)
        raise Boom('ledger refused')
    with pytest.raises(Boom, match='ledger refused'):
        transport.start('job', [APP, path], policy=policy, policy_path=path,
                        before_resume=hook)
    assert seen == [4321]
    assert len(boundary.assigned) == 1
    assert api.terminated == ['proc']
    assert api.resumes == []
    assert [entry[0] for entry in api.removed] == [path]


def test_stage_policy_relative_path_is_removed_and_refused():
    api = FakeWin32()
    api.policy_path = 'policy.json'
    transport = native.Transport(api, FakeBoundary())
    with pytest.raises(mxc.MxcUnavailable, match='absolute protected policy path required'):
        transport.stage_policy({'process': {}})
    assert api.removed == [('policy.json', 101)]
    assert transport._policies == {}


def test_transport_bounds_default_and_refusals():
    api = FakeWin32()
    transport = native.Transport(api, FakeBoundary())
    assert transport.output_limit == 256 * 1024
    assert transport.total_limit == 2 * 256 * 1024
    assert native.Transport(api, FakeBoundary(), output_limit=10).total_limit == 20
    assert native.Transport(api, FakeBoundary(), output_limit=10, total_limit=5).total_limit == 5
    for kwargs in ({'output_limit': True}, {'output_limit': 0}, {'output_limit': -1},
                   {'output_limit': 1.5}, {'output_limit': 10, 'total_limit': 0},
                   {'output_limit': 10, 'total_limit': False},
                   {'output_limit': 10, 'total_limit': 2.0}):
        with pytest.raises(ValueError, match='positive output bound required'):
            native.Transport(api, FakeBoundary(), **kwargs)


def test_create_suspended_refuses_before_any_handle_and_releases_the_lease():
    api, _boundary, transport, policy, path = _staged()
    lease = transport._policies[path]
    with pytest.raises(mxc.MxcUnavailable, match='absolute Windows application path required'):
        transport.create_suspended(['launcher.exe', path], policy=policy, policy_path=path)
    assert 'pipe' not in api.calls and 'create' not in api.calls
    assert api.removed == [(path, lease)]


def test_create_suspended_refuses_a_nul_in_any_argument_before_any_handle():
    api, _boundary, transport, policy, path = _staged()
    with pytest.raises(mxc.MxcUnavailable, match='NUL in launcher arguments'):
        transport.create_suspended([APP, 'a\0b', path], policy=policy, policy_path=path)
    assert 'pipe' not in api.calls and 'create' not in api.calls


def test_three_pipe_pairs_in_order():
    api, _boundary, transport, policy, path = _staged()
    child = transport.create_suspended([APP, path], policy=policy, policy_path=path)
    assert [parent_reads for parent_reads, _p, _i in api.pipes] == [False, True, True]
    assert child._pipes == [parent for _r, parent, _i in api.pipes]


def test_success_closes_inherited_ends_and_keeps_parent_ends():
    api, _boundary, transport, policy, path = _staged()
    child = transport.create_suspended([APP, path], policy=policy, policy_path=path)
    inherited = [inh for _r, _p, inh in api.pipes]
    parents = [par for _r, par, _i in api.pipes]
    assert child.process_handle == 'proc' and child.thread_handle == 'thread'
    assert child.pid == 4321 and child.create_time == 2222
    assert all(api.closed.count(handle) == 1 for handle in inherited)
    assert not any(handle in api.closed for handle in parents)
    assert api.deleted == [('attributes', tuple(inherited))]
    assert api.create_kw['std_handles'] == tuple(inherited)
    assert api.create_kw['inherit_handles'] is True


@pytest.mark.parametrize('created', [0, -1, True, 1.5, '7'],
                         ids=['zero', 'negative', 'bool', 'float', 'string'])
def test_invalid_creation_time_terminates_process(created):
    api, _boundary, transport, policy, path = _staged()
    api.created = created
    with pytest.raises(mxc.MxcUnavailable, match='invalid launcher creation time'):
        transport.create_suspended([APP, path], policy=policy, policy_path=path)
    assert api.terminated == ['proc']
    every = {handle for _r, parent, inherited in api.pipes for handle in (parent, inherited)}
    assert every <= set(api.closed)
    assert {'proc', 'thread'} <= set(api.closed)
    assert api.removed and api.removed[-1][0] == path
