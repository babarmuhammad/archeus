"""Gap probes for claude_sessions/proxy_base.py (T-1680).

Probes: is_ready refuses another daemon's marker on a real loopback port; make_server
binds 127.0.0.1 with its label; read_lock treats non-object and unparseable lock files
as absent; serves_marker refuses other paths; ensure answers from a live daemon without
spawning, passes extra_args after the port, and reports a start that never comes up.
Seams: subprocess.Popen faked, settings file under tmp_path, is_ready replaced per
instance. The only socket is 127.0.0.1 port 0.
"""

import io
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as _c
from claude_sessions import proxy_base


class _OtherDaemon(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'archeus-other'
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class _FakeHandler:
    def __init__(self, path):
        self.path = path
        self.sent = []
        self.wfile = io.BytesIO()

    def send_response(self, code):
        self.sent.append(code)

    def send_header(self, *a):
        pass

    def end_headers(self):
        pass


def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    return proxy_base.Daemon('mine', '--mine')


def test_is_ready_refuses_another_daemons_marker(tmp_path):
    srv = proxy_base.make_server(0, _OtherDaemon, 'other')
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        d = proxy_base.Daemon('mine', '--mine')
        assert d.is_ready(srv.server_address[1], timeout=2) is False
    finally:
        srv.shutdown()
        srv.server_close()


def test_make_server_binds_loopback_on_an_ephemeral_port_with_its_label():
    srv = proxy_base.make_server(0, _OtherDaemon, 'lbl')
    try:
        host, port = srv.server_address[:2]
        assert host == '127.0.0.1' and port > 0
        assert srv.label == 'lbl'
    finally:
        srv.server_close()


@pytest.mark.parametrize('payload', ['[1, 2]', '"pid"', '{not json', ''])
def test_read_lock_treats_non_object_and_unparseable_files_as_absent(monkeypatch, tmp_path, payload):
    d = _isolate(monkeypatch, tmp_path)
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        f.write(payload)

    assert d.read_lock() is None


def test_serves_marker_ignores_other_paths_and_answers_only_its_own(tmp_path):
    d = proxy_base.Daemon('mine', '--mine')

    other = _FakeHandler('/v1/messages')
    assert d.serves_marker(other) is False
    assert other.sent == [] and other.wfile.getvalue() == b''

    marker = _FakeHandler(d.marker_path)
    assert d.serves_marker(marker) is True
    assert marker.sent == [200] and marker.wfile.getvalue() == b'archeus-mine'


def test_ensure_reports_a_live_daemon_without_spawning(monkeypatch, tmp_path):
    d = _isolate(monkeypatch, tmp_path)
    monkeypatch.setattr(d, 'is_ready', lambda port, timeout=2: True)

    def refuse(*a, **k):
        raise AssertionError('spawned a daemon that is already up')

    monkeypatch.setattr(subprocess, 'Popen', refuse)

    assert d.ensure(4321, on_ready=lambda: 'up') == (True, 'up')
    assert not os.path.exists(d.lock_path())


def test_ensure_appends_extra_args_after_the_port_and_waits_for_the_marker(monkeypatch, tmp_path):
    d = _isolate(monkeypatch, tmp_path)
    answers = iter([False, True])
    monkeypatch.setattr(d, 'is_ready', lambda port, timeout=2: next(answers))
    spawned = []
    monkeypatch.setattr(subprocess, 'Popen', lambda cmd, **kw: spawned.append(cmd))

    assert d.ensure(4321, extra_args=('prov-a', 'x')) == (True, 'running')
    # macOS has no /proc, so a liveness check there runs `ps` through this Popen too
    started = [cmd for cmd in spawned if cmd[0] != 'ps']
    assert started[0][-4:] == ['--mine', '4321', 'prov-a', 'x']


def test_ensure_reports_a_start_that_never_comes_up(monkeypatch, tmp_path):
    d = _isolate(monkeypatch, tmp_path)
    monkeypatch.setattr(proxy_base, 'READY_TIMEOUT', 0)
    monkeypatch.setattr(d, 'is_ready', lambda port, timeout=2: False)
    monkeypatch.setattr(subprocess, 'Popen', lambda cmd, **kw: None)

    ok, msg = d.ensure(4321)

    assert ok is False
    assert msg.startswith('mine did not come up on port 4321')
    assert 'in use' in msg
