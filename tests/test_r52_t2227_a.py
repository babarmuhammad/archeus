"""T-2227 Qwen review, findings F1-F6: probes and pins.

Each probe is a strict xfail that fails for the reason in its marker. A fix
turns its probe into a plain test. No network: urlopen is replaced, and the
subprocess import runs against no server.
"""

import io
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

from claude_sessions import gateway, netsafe, plan_execute, quota

ROOT = Path(__file__).resolve().parent.parent


def _routed_env(cfgdir):
    return {'CLAUDE_CONFIG_DIR': cfgdir, 'ANTHROPIC_BASE_URL': 'http://127.0.0.1:9'}


def test_f1_routed_claude_call_limit_text_does_not_latch_the_claude_account(tmp_path, monkeypatch):
    monkeypatch.setattr(quota, '_observed', {})
    env = _routed_env(str(tmp_path / 'a'))
    quota.note_failure(['claude', '-p', 'x'], env, 'HTTP 429: too many requests')
    assert quota._observed == {}


def test_f1_pin_unrouted_claude_limit_still_latches(tmp_path):
    env = {'CLAUDE_CONFIG_DIR': str(tmp_path / 'a')}
    quota.note_failure(['claude', '-p', 'x'], env, 'rate limit, retry in 5s')
    assert quota._key(str(tmp_path / 'a')) in quota._observed


def test_f2_upstream_call_uses_the_read_timeout_for_the_stream(monkeypatch):
    seen = {}

    def fake_open(req, timeout=None):
        seen['timeout'] = timeout
        return object()

    monkeypatch.setattr(gateway._OPENER, 'open', fake_open)
    prof = {'gateway_target_base_url': 'http://127.0.0.1:9/v1', 'gateway_target_api_key': ''}
    gateway._Handler._upstream_call(object(), {'model': 'm', 'messages': []}, prof)
    assert seen['timeout'] == gateway._READ_TIMEOUT


_SYNTH_KEY = 'SYNTH-GATEWAY-KEY'


def test_f3_keyless_redirect_to_an_anthropic_host_is_refused():
    req = urllib.request.Request('https://a.example/v1/chat/completions')
    got = gateway._UpstreamRedirects().redirect_request(
        req, None, 302, 'Found', {}, 'https://api.anthropic.com/v1/messages')
    assert got is None


def test_f3_pin_a_redirect_never_carries_the_gateway_key_to_another_host():
    req = urllib.request.Request('https://a.example/v1/chat/completions',
                                 headers={'Authorization': 'Bearer ' + _SYNTH_KEY})
    for host in ('https://api.anthropic.com/v1/messages', 'https://evil.example/x'):
        assert netsafe.SameOriginRedirect().redirect_request(
            req, None, 302, 'Found', {}, host) is None


class _Started(BaseException):
    pass


def test_f4_gateway_daemon_refuses_to_start_unauthenticated(monkeypatch):
    from claude_sessions import config as _c
    prof = {'id': 'p1', 'name': 'gw', 'gateway_kind': 'openai', 'api_key': '',
            'gateway_target_api_key': _SYNTH_KEY,
            'gateway_target_base_url': 'http://127.0.0.1:9/v1'}
    monkeypatch.setattr(_c, 'provider_profile', lambda pid: prof)
    calls = []

    def fake_make_server(port):
        calls.append(port)
        raise _Started

    monkeypatch.setattr(gateway, 'make_server', fake_make_server)
    try:
        gateway.serve_cli(0, 'p1')
    except _Started:
        pass
    assert calls == []


class _Broken:
    def __iter__(self):
        yield b'data: {"choices":[{"delta":{"content":"hi"}}]}\n'
        raise OSError('connection reset')

    def close(self):
        pass


class _Client:
    class connection:   # the stream sets its write deadline on the client socket
        @staticmethod
        def settimeout(seconds):
            pass

    def __init__(self, resp):
        self.wfile = io.BytesIO()
        self._resp = resp

    def send_response(self, code):
        pass

    def send_header(self, key, value):
        pass

    def end_headers(self):
        pass

    def _upstream_call(self, body, prof):
        return self._resp


def test_f2_a_mid_stream_upstream_failure_ends_with_an_error_event_then_message_stop():
    client = _Client(_Broken())
    gateway._Handler._stream(client, {'model': 'm', 'messages': []}, {}, {})
    out = client.wfile.getvalue()
    assert b'event: error\n' in out, 'the client was not told the stream failed'
    assert out.index(b'event: error\n') < out.index(b'event: message_stop\n')
    assert out.endswith(b'event: message_stop\ndata: {"type":"message_stop"}\n\n')


def test_f5_count_tokens_estimate_survives_non_dict_entries():
    assert isinstance(gateway._estimate_tokens({'messages': ['hi']}), int)
    assert isinstance(gateway._estimate_tokens({'tools': [1]}), int)


def test_f6_a_bad_plan_timeout_env_does_not_break_the_import():
    env = dict(os.environ, ARCHEUS_PLAN_TIMEOUT='900s')
    r = subprocess.run([sys.executable, '-c', 'import claude_sessions.plan_execute'],
                       cwd=str(ROOT), env=env, capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')[-300:]
