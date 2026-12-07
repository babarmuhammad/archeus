import types

import pytest

from claude_sessions import config as c
from claude_sessions import gateway as g
from claude_sessions import omniroute as o

SECRET = 'QQSECRET777'
URL = 'https://user:pw@host.example:8443/v1?api_key=' + SECRET + '&x=1#frag'


def test_gateway_banner_drops_query_string_and_fragment(monkeypatch, capsys):
    prof = {'id': 'g1', 'name': 'gw', 'gateway_target_base_url': URL, 'api_key': 'k'}
    monkeypatch.setattr(c, 'provider_profile', lambda pid, s=None: prof)
    monkeypatch.setattr(g, 'target_error', lambda url: '')
    monkeypatch.setattr(g, 'make_server', lambda port: types.SimpleNamespace(
        serve_forever=lambda: (_ for _ in ()).throw(KeyboardInterrupt()),
        server_close=lambda: None))
    monkeypatch.setattr(g, '_daemon', lambda p: types.SimpleNamespace(
        write_lock=lambda port: None, clear_lock=lambda: None))
    assert g.serve_cli('0', 'g1') == 0
    out = capsys.readouterr().out
    assert 'host.example:8443/v1' in out
    assert SECRET not in out
    assert '#frag' not in out


def test_unreachable_refusal_drops_query_string(monkeypatch):
    monkeypatch.setattr(o, 'is_reachable', lambda base_url, api_key: False)
    with pytest.raises(RuntimeError) as err:
        o.prepare_launch('m', {'kind': 'generic', 'base_url': URL, 'api_key': 'k'})
    assert SECRET not in str(err.value)
    assert 'host.example:8443/v1' in str(err.value)
