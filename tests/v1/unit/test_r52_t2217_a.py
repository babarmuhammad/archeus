"""T-2217 (Qwen review of the broker and isolation code): strict xfail probes for F1, F4,
F5 and F6. Each marker names the defect; a fixing commit removes the marker it earns.
Windows-only probes skip off Windows, as the neighbouring isolation tests do. The fakes are
copied from test_broker_gaps.py; F6 reuses the authority helper of test_gaps5_node_isolation_a.py."""

import ctypes as C
import importlib.util
import os
import sys

import pytest

from archeus.core.domain import ids
from archeus.node import broker as B
from archeus.node import isolation as iso

WINDOWS_ONLY = pytest.mark.skipif(sys.platform != 'win32', reason='Windows handle and token reads')


class _Transport:
    def create(self, name, principal):
        return 'ep1'

    def cancel(self):
        pass

    def launch_bridge(self, endpoint, binding):
        return 4321

    def close(self, endpoint):
        pass


def _broker(limits):
    return B.Broker(core_instance='core1', live=lambda bd, d: True,
                    credentials=lambda bd: {'x-api-key': 'k'},
                    upstream_of=lambda a: B.Upstream('https://api.example.com'),
                    limits=limits, transport=_Transport(),
                    resolve=lambda host, port: ['93.184.216.34'], send=lambda *a, **k: None)


@pytest.mark.xfail(strict=True, reason='F1: issue() checks only that Core policy and the '
                   'binding each name a request ceiling; a binding limit above Core policy '
                   '(max_requests 10**9 against 3) is issued')
def test_a_binding_limit_above_core_policy_is_refused_at_issue():
    b = _broker(B.BrokerLimits(max_requests=3))
    bd = B.BrokerBinding(
        core_instance='core1', execution_id=ids.new_id('execution'), process_seq=1,
        principal='archeus.x', route_decision_id='rte_1', account_id='acc_1',
        harness_id='claude_code', model='claude-x', upstream=B.Upstream('https://api.example.com'),
        limits=B.BrokerLimits(max_requests=10 ** 9, max_body=1024, concurrent=2, deadline_s=5.0))
    with pytest.raises(B.Refused) as raised:
        b.issue(bd)
    assert raised.value.status == 403


@WINDOWS_ONLY
@pytest.mark.xfail(strict=True, reason='F4: job_handles_of duplicates each handle with access 0 '
                   'and bInheritHandle False, so an inheritable Job reads as inheritable False')
def test_job_handles_of_reports_an_inheritable_job_as_inheritable():
    k32 = C.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = C.c_void_p
    k32.CreateJobObjectW.argtypes = [C.c_void_p, C.c_void_p]
    job = k32.CreateJobObjectW(None, None)
    assert job
    try:
        assert k32.SetHandleInformation(C.c_void_p(job), 1, 1)     # HANDLE_FLAG_INHERIT
        jobs = [h for h in iso.WindowsBoundary().job_handles_of(os.getpid())
                if h['type'] == 'Job' and not h['name']]
        assert any(h['inheritable'] for h in jobs)
    finally:
        k32.CloseHandle(C.c_void_p(job))


@WINDOWS_ONLY
@pytest.mark.xfail(strict=True, reason='F5: a GetTokenInformation read that fails answers an '
                   'empty list, so an unread capability list is stored as held-empty')
def test_a_failed_capability_read_is_not_an_empty_capability_list(monkeypatch):
    monkeypatch.setattr(iso, '_GetTokenInformation', lambda *a: 0)
    monkeypatch.setattr(iso, '_err', lambda: 5)
    with pytest.raises(iso.IsolationUnavailable):
        iso.WindowsBoundary()._token_groups(C.c_void_p(1), iso.TOKEN_CAPABILITIES)


@WINDOWS_ONLY
@pytest.mark.xfail(strict=True, reason='F5: an integrity SID with SubAuthorityCount 0 is read '
                   'at index -1 and reported as a plausible 0x... integrity level')
def test_a_zero_subauthority_integrity_sid_has_no_integrity_level(monkeypatch):
    sid = C.create_string_buffer(bytes([1, 0]) + bytes(6))         # revision 1, count 0
    holder = (C.c_void_p * 1)(C.addressof(sid))
    monkeypatch.setattr(iso.WindowsBoundary, '_token_buffer',
                        lambda self, tok, cls: (holder, None))
    assert iso.WindowsBoundary()._token_integrity(None) is None


@pytest.mark.xfail(strict=True, reason='F6: _settle gates A4 on switches.a4 and calls '
                   'a4_eligibility while A4_ENFORCED is False, which a4_enforced() forbids')
def test_a4_is_not_asked_on_the_dispatch_path_while_it_is_not_enforced(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        'gaps5_helpers', os.path.join(os.path.dirname(__file__), 'test_gaps5_node_isolation_a.py'))
    helpers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helpers)
    assert iso.a4_enforced() is False
    a, _b, _req, _node = helpers.authority(
        tmp_path, switches=helpers.Pv20Switches(*[True] * 10))
    asked = []
    real = iso.a4_eligibility
    monkeypatch.setattr(iso, 'a4_eligibility', lambda **kw: asked.append(kw) or real(**kw))
    try:
        a.establish(helpers.make_exec_request(helpers.new_execution_id(), str(tmp_path / 'e')))
    except iso.IsolationUnavailable:
        pass
    assert asked == []
