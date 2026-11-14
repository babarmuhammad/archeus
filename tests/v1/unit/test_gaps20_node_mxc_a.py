"""Round-23 gaps: mxc._capabilities treats None by the proxy, returns a new list, and
compile_policy checks the capability pairing before it reads the environment. The
pairing refusals and the bare-string refusal are already pinned in
test_pv20_mxc_policy_b4.py."""

import pytest

from archeus.node import mxc

PROXY = 'http://127.0.0.1:18080'
ENV = {'SYSTEMROOT': 'C:\\Windows', 'LOCALAPPDATA': 'C:\\fixture\\LocalAppData'}


def test_none_follows_the_proxy():
    assert mxc._capabilities(None, PROXY) == list(mxc.CAPABILITIES)
    assert mxc._capabilities(None, None) == []


def test_a_named_set_comes_back_as_a_new_list():
    named = list(mxc.CAPABILITIES)
    out = mxc._capabilities(named, PROXY)
    assert out == named and out is not named
    out.append('extra')
    assert named == list(mxc.CAPABILITIES)


def test_compile_policy_checks_capabilities_before_the_environment(tmp_path):
    base = dict(workspace=str(tmp_path), cwd=str(tmp_path), command_line='fixture',
                timeout_ms=1000)
    with pytest.raises(mxc.MxcUnavailable, match='only with a proxy'):
        mxc.compile_policy(capabilities=mxc.CAPABILITIES, **base)
    with pytest.raises(mxc.MxcUnavailable, match='reviewed set'):
        mxc.compile_policy(proxy_url=PROXY, capabilities=['runAllTasks'], **base)
    with pytest.raises(mxc.MxcUnavailable, match='explicit SYSTEMROOT'):
        mxc.compile_policy(proxy_url=PROXY, capabilities=mxc.CAPABILITIES, **base)
    assert mxc.compile_policy(proxy_url=PROXY, capabilities=mxc.CAPABILITIES,
                              env=dict(ENV), **base).raw['processContainer'] == {
        'capabilities': list(mxc.CAPABILITIES)}
