"""Gap probes for archeus/node/mxc.py (T-1726).

Covers the native seam's resume contract, the capability set and the identity
refusals that no existing test pins. Every OS-level call is faked: the transport
is a plain object, the child is a plain object, and no process, job or sandbox is
created or killed. Path handling runs on any platform through tmp_path.
"""

import pytest

from archeus.node import mxc

ENV = {'SYSTEMROOT': 'C:\\Windows', 'LOCALAPPDATA': 'C:\\Local'}
PROXY = 'http://127.0.0.1:8080'


def _policy(tmp_path, **overrides):
    base = dict(workspace=tmp_path, cwd=tmp_path, command_line='tool', env=dict(ENV),
                timeout_ms=1000)
    base.update(overrides)
    return mxc.compile_policy(**base)


class _Child:
    def __init__(self):
        self.pid, self.create_time = 7, 700
        self.terminated, self.waited = False, None

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        self.waited = timeout
        return 0


class _Transport:
    def __init__(self, resume_result=1):
        self.resume_result = resume_result
        self.child = _Child()

    def stage_policy(self, raw):
        return 'policy.json'

    def create_suspended(self, argv, *, policy):
        return self.child

    def assign_job(self, job, child):
        pass

    def in_job(self, job, child):
        return True

    def resume(self, child):
        return self.resume_result


def test_native_spawn_refuses_a_launcher_that_does_not_resume_exactly_once(tmp_path, monkeypatch):
    monkeypatch.setattr(mxc, 'NATIVE_RUN_ENABLED', True)
    transport = _Transport(resume_result=2)
    api = mxc.NativeMxc(transport, lambda raw: True)
    with pytest.raises(mxc.MxcUnavailable, match='resume exactly once') as info:
        api.spawn(_policy(tmp_path), exe=str(tmp_path / 'launcher.exe'), job=object())
    assert info.value.child is transport.child
    assert transport.child.terminated and transport.child.waited == 5


@pytest.mark.parametrize('capabilities', [
    ['internetClient', 'internetClient'],
    'internetClient',
])
def test_a_proxy_route_refuses_duplicated_or_bare_string_capabilities(tmp_path, capabilities):
    with pytest.raises(mxc.MxcUnavailable):
        _policy(tmp_path, proxy_url=PROXY, capabilities=capabilities)


def test_a_proxy_route_with_the_reviewed_capability_compiles(tmp_path):
    policy = _policy(tmp_path, proxy_url=PROXY, capabilities=['internetClient'])
    assert policy.raw['processContainer'] == {'capabilities': ['internetClient']}


@pytest.mark.parametrize('env', [
    {'SYSTEMROOT': ENV['SYSTEMROOT'], 'LOCALAPPDATA': ENV['LOCALAPPDATA'], 'A=B': 'x'},
    {'SYSTEMROOT': ENV['SYSTEMROOT'], 'LOCALAPPDATA': ENV['LOCALAPPDATA'], 'X': 1},
    {'SYSTEMROOT': ENV['SYSTEMROOT'], 'LOCALAPPDATA': ENV['LOCALAPPDATA'], 'X': 'a\0b'},
])
def test_compile_refuses_an_environment_entry_that_cannot_be_a_pair(tmp_path, env):
    with pytest.raises(mxc.MxcUnavailable, match='invalid explicit environment'):
        _policy(tmp_path, env=env)


class _Proc:
    pid, create_time = 7, 700

    def __init__(self, report):
        self._report = report

    def is_alive(self):
        return True

    def identity_reader(self, proc):
        return self._report


def _report(**overrides):
    base = dict(pid=7, create_time=700, user_sid='S-1-5-21-fake', is_appcontainer=False,
                ac_sid=None, integrity='0x2000', backend='processcontainer',
                tier='base-container')
    base.update(overrides)
    return mxc.IdentityReport(**base)


def test_identity_with_an_appcontainer_sid_is_refused_and_the_plain_one_is_accepted():
    plain = _report()
    assert mxc.effective_identity(_Proc(plain)) is plain
    with pytest.raises(mxc.MxcUnavailable, match='unverified process identity'):
        mxc.effective_identity(_Proc(_report(is_appcontainer=True, ac_sid='S-1-15-2-1')))
