"""Triage r54 fixes on the archeus worktree (fyq338): one section per row.

Seams: the proxy handler is a plain class, the process layer's Popen is replaced
by a fake whose communicate never returns, the latch and style files live under
tmp_path. The only socket is 127.0.0.1 port 0.
"""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as _c
from claude_sessions import proc
from claude_sessions import proxy_base


class _Idle(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass


# ── row 2: proxy server threads and handler timeout ──

def test_proxy_server_threads_are_daemons_that_do_not_block_close():
    assert proxy_base.Server.daemon_threads is True
    assert proxy_base.Server.block_on_close is False


def test_proxy_handlers_get_a_read_timeout_so_an_idle_connection_cannot_pin_a_thread():
    srv = proxy_base.make_server(0, _Idle, 'idle')
    try:
        assert 0 < srv.RequestHandlerClass.timeout <= 60
    finally:
        srv.server_close()


# ── row 3: proc.run closes all three pipes when it abandons the pump ──

class _Pipe:
    def __init__(self):
        self.closed = threading.Event()

    def close(self):
        self.closed.set()


class _HangingPopen:
    """communicate() never returns, as when a grandchild holds the pipes."""

    def __init__(self, args, **kw):
        self.pid = 4242
        self.returncode = None
        self.stdin, self.stdout, self.stderr = _Pipe(), _Pipe(), _Pipe()

    def communicate(self, inp=None, timeout=None):
        threading.Event().wait()

    def poll(self):
        return None

    def wait(self, timeout=None):
        raise subprocess.TimeoutExpired('hanging', timeout)


def test_run_closes_stdin_stdout_and_stderr_when_the_pump_is_abandoned(monkeypatch):
    made = []

    def fake_popen(args, **kw):
        made.append(_HangingPopen(args, **kw))
        return made[-1]

    monkeypatch.setattr(proc.subprocess, 'Popen', fake_popen)
    monkeypatch.setattr(proc, 'kill_group', lambda p: None)
    assert proc.run([sys.executable], timeout=0.05, stdin='x') is None
    p = made[0]
    for f in (p.stdin, p.stdout, p.stderr):
        assert f.closed.wait(10), 'a pipe of an abandoned run stayed open'


# ── row 4: quota latch read-modify-write is serialised ──

def test_concurrent_note_limit_calls_keep_both_accounts_latches(monkeypatch, tmp_path):
    from claude_sessions import quota
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    real_write = _c.write_json_atomic

    def slow_write(path, data, *a, **k):
        time.sleep(0.3)     # the second caller reads the latch file while this write is pending
        return real_write(path, data, *a, **k)

    monkeypatch.setattr(_c, 'write_json_atomic', slow_write)
    accounts = [str(tmp_path / 'acct-a'), str(tmp_path / 'acct-b')]
    threads = [threading.Thread(target=quota.note_limit, args=(accounts[0],))]
    threads.append(threading.Thread(target=quota.note_limit, args=(accounts[1],)))
    threads[0].start()
    time.sleep(0.1)
    threads[1].start()
    for t in threads:
        t.join(10)
    with open(quota.latch_file(), encoding='utf-8') as fh:
        latches = json.load(fh)
    for cfg in accounts:
        assert quota._key(cfg) in latches, 'a concurrent latch write erased %s' % cfg


# ── row 5: claim_spawn reports a lost claim as a loss ──

def test_claim_spawn_reports_a_lost_claim_when_the_winner_payload_is_not_readable(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    d = proxy_base.Daemon('mine', '--mine')
    real_open = os.open

    def contended_open(path, flags, *a, **k):
        if flags & os.O_EXCL:
            raise FileExistsError(path)      # another spawner holds the claim
        return real_open(path, flags, *a, **k)

    monkeypatch.setattr(proxy_base.os, 'open', contended_open)
    monkeypatch.setattr(d, 'read_lock', lambda: None)    # its payload is not readable yet
    monkeypatch.setattr(d, 'clear_lock', lambda: None)
    assert d.claim_spawn(12345) is False


# ── row 9: output-style files are read up to a cap ──

def test_parse_reads_only_a_capped_prefix_of_a_large_style_file(tmp_path):
    from claude_sessions import outputstyles
    path = tmp_path / 'huge.md'
    path.write_text('---\nname: huge\n---\n' + 'x' * (5 * 1024 * 1024), encoding='utf-8')
    style = outputstyles._parse(str(path))
    assert style['name'] == 'huge'
    assert len(style['body']) <= 256 * 1024


# ── row 10: concurrent agent copies use distinct temp files ──

def test_overlapping_agent_provisions_do_not_share_one_temp_file(monkeypatch, tmp_path):
    import shutil
    from claude_sessions import hooks as h
    from claude_sessions import provision
    src = tmp_path / 'src' / 'reviewer.md'
    src.parent.mkdir()
    src.write_text('agent body', encoding='utf-8')
    cfgdir = str(tmp_path / 'acct-b')
    monkeypatch.setattr(h, 'account_dirs', lambda: [('acct-b', cfgdir)])
    monkeypatch.setattr(provision, '_state', lambda name, cdir, quarantine=True: {
        'marketplaces': {}, 'hooks': {}, 'agents': {'reviewer.md': str(src)}, 'skills': {}})
    row = {'name': 'acct-b', 'dir': cfgdir, 'have': {'claude_md': False},
           'missing': {'agents': ['reviewer.md']}}
    real_copy = shutil.copyfile
    temps = []

    def slow_copy(s, dst, *a, **k):
        temps.append(dst)
        time.sleep(0.2)     # the second provision starts its copy while this one is pending
        return real_copy(s, dst, *a, **k)

    monkeypatch.setattr(shutil, 'copyfile', slow_copy)
    threads = [threading.Thread(target=provision.apply,
                                kwargs={'d': {'accounts': [row]}, 'kinds': ('agents',)})
               for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert len(temps) == 2
    assert len(set(temps)) == 2, 'two provisions wrote the same temp file: %r' % temps
