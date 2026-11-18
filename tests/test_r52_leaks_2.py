"""Unclosed-handle sweep, part 2: the upstream and probe responses in
claude_sessions/gateway.py, claude_sessions/plan_execute.py, tools/audit_site.py,
tools/claude_tool_drift.py and the descriptor handling in claude_sessions/config.py
write_atomic. Every network and process call is faked; the fakes record close().

Sites left out on purpose, see the sweep report: transcripts.iter_json (pinned by
tests/test_gaps6_claude_sessions_transcripts.py test_close_stops_reads) and
tools/check_wheel.py:34 (inside an embedded child-process script that exits).
"""

import importlib.util
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from claude_sessions import config, gateway, plan_execute

ROOT = Path(__file__).resolve().parent.parent


def _load_tool(name):
    spec = importlib.util.spec_from_file_location(name + '_r52_leaks_2', ROOT / 'tools' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Resp:
    def __init__(self, lines=(), data=b'', fail_read=None):
        self.lines = list(lines)
        self.data = data
        self.fail_read = fail_read
        self.closes = 0

    def __iter__(self):
        return iter(self.lines)

    def read(self, n=-1):
        if self.fail_read is not None:
            raise self.fail_read
        return self.data

    def close(self):
        self.closes += 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class _Wfile:
    def write(self, data):
        return len(data)

    def flush(self):
        pass


class _Handler:
    _upstream_call = gateway._Handler._upstream_call
    _once = gateway._Handler._once
    _stream = gateway._Handler._stream

    def __init__(self, resp, header_error=None):
        self.resp = resp
        self.header_error = header_error
        self.wfile = _Wfile()

    def send_response(self, code):
        if self.header_error is not None:
            raise self.header_error

    def send_header(self, *a):
        pass

    def end_headers(self):
        pass


PROF = {'gateway_target_base_url': 'https://models.invalid/v1', 'gateway_target_api_key': 'k'}
BODY = {'model': 'm', 'max_tokens': 8, 'messages': [{'role': 'user', 'content': 'hi'}]}


def _http_error(resp):
    return urllib.error.HTTPError('https://models.invalid/v1/chat/completions', 500, 'boom', {}, resp)


def test_once_closes_the_upstream_response_on_success(monkeypatch):
    resp = _Resp(data=b'{}')
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: resp)
    monkeypatch.setattr(gateway._proxy, 'write_json', lambda *a, **k: None)
    _Handler(resp)._once(BODY, PROF)
    assert resp.closes == 1


@pytest.mark.xfail(strict=True, reason="gateway.py:538 and :542-552: _once answers a 502 on an HTTPError from urlopen and never closes its fp (the upstream response)")
def test_once_closes_the_upstream_error_response(monkeypatch):
    resp = _Resp()
    err = _http_error(resp)

    def refuse(req, timeout=None):
        raise err

    monkeypatch.setattr(urllib.request, 'urlopen', refuse)
    sent = []
    monkeypatch.setattr(gateway._proxy, 'write_json', lambda h, code, obj: sent.append(code))
    _Handler(resp)._once(BODY, PROF)
    assert sent == [502]
    assert resp.closes == 1


def test_stream_closes_the_upstream_response_on_success(monkeypatch):
    resp = _Resp(lines=[b'data: [DONE]\n'])
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: resp)
    _Handler(resp)._stream(dict(BODY, stream=True), PROF)
    assert resp.closes == 1


@pytest.mark.xfail(strict=True, reason="gateway.py:552-594: the response is opened at :552 but the try/finally that closes it starts at :594, so a failed send_response/end_headers leaves it open")
def test_stream_closes_the_upstream_response_when_the_client_is_gone(monkeypatch):
    resp = _Resp(lines=[b'data: [DONE]\n'])
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: resp)
    handler = _Handler(resp, header_error=BrokenPipeError('client went away'))
    with pytest.raises(BrokenPipeError):
        handler._stream(dict(BODY, stream=True), PROF)
    assert resp.closes == 1


@pytest.fixture
def endpoint(monkeypatch):
    from claude_sessions import netsafe
    monkeypatch.setattr(netsafe, 'install', lambda: None)


@pytest.mark.xfail(strict=True, reason="plan_execute.py:57: check_endpoint discards the urlopen response on success without closing it")
def test_endpoint_check_closes_the_response_when_the_port_answers(monkeypatch, endpoint):
    resp = _Resp()
    monkeypatch.setattr(urllib.request, 'urlopen', lambda url, timeout=None: resp)
    plan_execute.check_endpoint('https://endpoint.invalid')
    assert resp.closes == 1


@pytest.mark.xfail(strict=True, reason="plan_execute.py:57-59: an HTTPError status is accepted as alive but its fp (the response) is never closed")
def test_endpoint_check_closes_the_response_on_an_http_status(monkeypatch, endpoint):
    resp = _Resp()
    err = _http_error(resp)

    def status(url, timeout=None):
        raise err

    monkeypatch.setattr(urllib.request, 'urlopen', status)
    plan_execute.check_endpoint('https://endpoint.invalid')
    assert resp.closes == 1


class _Proc:
    def __init__(self, *a, **k):
        pass

    def poll(self):
        return None

    def kill(self):
        pass


class _Sock:
    def __init__(self, *a, **k):
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def bind(self, addr):
        pass

    def getsockname(self):
        return ('127.0.0.1', 4321)

    def close(self):
        self.closed = True


@pytest.fixture
def www(tmp_path, monkeypatch):
    audit = _load_tool('audit_site')
    (tmp_path / '.next').mkdir()
    monkeypatch.setattr(audit, 'WWW', str(tmp_path))
    monkeypatch.setattr(subprocess, 'Popen', _Proc)
    monkeypatch.setattr(socket, 'socket', _Sock)
    monkeypatch.setattr(time, 'sleep', lambda s: None)
    return audit


@pytest.mark.xfail(strict=True, reason="tools/audit_site.py:239: the readiness probe urlopen(...).read(1) discards the response without close")
def test_serve_www_closes_the_probe_response_once_it_answers(monkeypatch, www):
    resp = _Resp(data=b'<')
    monkeypatch.setattr(urllib.request, 'urlopen', lambda url, timeout=None: resp)
    proc, base = www._serve_www()
    assert base.startswith('http://127.0.0.1:') and resp.closes == 1


@pytest.mark.xfail(strict=True, reason="tools/audit_site.py:239: a probe whose read(1) raises is retried and its response stays open")
def test_serve_www_closes_the_probe_response_when_its_read_fails(monkeypatch, www):
    first = _Resp(fail_read=ConnectionResetError('reset'))
    second = _Resp(data=b'<')
    answers = iter([first, second])
    monkeypatch.setattr(urllib.request, 'urlopen', lambda url, timeout=None: next(answers))
    www._serve_www()
    assert first.closes == 1


class _ToolSock(_Sock):
    fail_bind = False

    def bind(self, addr):
        if self.fail_bind:
            raise OSError('no port')


@pytest.mark.xfail(strict=True, reason="tools/claude_tool_drift.py:89-90: dead.bind sits outside the try/finally that closes the socket, so a failed bind leaks it")
def test_tool_drift_closes_the_dead_socket_when_bind_fails(monkeypatch, tmp_path):
    drift = _load_tool('claude_tool_drift')
    made = []

    def factory(*a, **k):
        s = _ToolSock()
        s.fail_bind = True
        made.append(s)
        return s

    monkeypatch.setattr(socket, 'socket', factory)
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: type('R', (), {'stdout': '1.0.0 (Claude Code)\n'})())
    with pytest.raises(OSError):
        drift.check(exe='claude', home=str(tmp_path))
    assert made and made[0].closed


def test_tool_drift_closes_the_dead_socket_after_the_runs(monkeypatch, tmp_path):
    drift = _load_tool('claude_tool_drift')
    made = []

    def factory(*a, **k):
        s = _ToolSock()
        made.append(s)
        return s

    monkeypatch.setattr(socket, 'socket', factory)
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: type('R', (), {'stdout': '1.0.0 (Claude Code)\n'})())
    monkeypatch.setattr(drift, '_init', lambda *a, **k: None)
    result = drift.check(exe='claude', home=str(tmp_path))
    assert 'error' in result and made[0].closed


def test_write_atomic_leaves_no_descriptor_open_when_fdopen_fails(monkeypatch, tmp_path):
    opened = []
    real_open = os.open

    def record_open(*a, **k):
        fd = real_open(*a, **k)
        opened.append(fd)
        return fd

    def refuse(*a, **k):
        raise OSError('no fdopen')

    monkeypatch.setattr(os, 'open', record_open)
    monkeypatch.setattr(os, 'fdopen', refuse)
    target = tmp_path / 'out.json'
    assert config.write_atomic(str(target), '{}') is False
    assert len(opened) == 1
    with pytest.raises(OSError):
        os.fstat(opened[0])


def test_write_atomic_closes_its_descriptor_on_success(monkeypatch, tmp_path):
    opened = []
    real_open = os.open

    def record_open(*a, **k):
        fd = real_open(*a, **k)
        opened.append(fd)
        return fd

    monkeypatch.setattr(os, 'open', record_open)
    assert config.write_atomic(str(tmp_path / 'out.json'), '{}') is True
    with pytest.raises(OSError):
        os.fstat(opened[0])
