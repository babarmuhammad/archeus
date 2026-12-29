"""Audit rows T-2299 to T-2304 (triage r55): one red test per confirmed defect."""

import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / 'claude_sessions' / 'guard_hook.py'


def _load_guard():
    spec = importlib.util.spec_from_file_location('guard_hook_under_test', GUARD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_guard(payload, field, pattern, msg='blocked'):
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode('utf-8')
    return subprocess.run(
        [sys.executable, str(GUARD), field, pattern, msg],
        input=raw, capture_output=True, timeout=60,
    ).returncode


# T-2299-1: list tool_input must match multi-token patterns
def test_2299_1_list_tool_input_matches_multi_token_pattern():
    assert _run_guard({'tool_input': ['git', 'reset', '--hard']}, 'command', r'git\s+reset\s+--hard') == 2


def test_2299_1_list_field_value_matches_multi_token_pattern():
    assert _run_guard({'tool_input': {'command': ['rm', '-rf', '/']}}, 'command', r'rm\s+-rf') == 2


# T-2299-9: falsy non-object tool_input must still be scanned
def test_2299_9_zero_tool_input_is_scanned_not_replaced_by_empty_dict():
    assert _run_guard({'tool_input': 0}, 'command', r'^0$') == 2


def test_2299_9_false_tool_input_is_scanned_not_replaced_by_empty_dict():
    assert _run_guard({'tool_input': False}, 'command', r'False') == 2


def test_2299_9_non_dict_top_level_json_is_scanned():
    assert _run_guard(['git', 'reset', '--hard'], 'command', r'git\s+reset\s+--hard') == 2


# T-2299-10: any failure of the matcher must block, not only re.error
def test_2299_10_matcher_runtime_error_blocks(monkeypatch):
    guard = _load_guard()
    payload = json.dumps({'tool_input': {'command': 'ls'}}).encode('utf-8')
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(payload)))
    monkeypatch.setattr(sys, 'argv', ['guard_hook.py', 'command', 'ls', 'blocked'])

    def boom(*_a, **_k):
        raise RuntimeError('matcher failed')

    monkeypatch.setattr(guard.re, 'search', boom)
    assert guard.main() == 2


# T-2299-3: an unreadable, unremovable claim must not stop the spawn forever
def test_2299_3_unreadable_undeletable_claim_lets_the_spawn_proceed(tmp_path, monkeypatch):
    import os
    import time
    from claude_sessions import config, proxy_base
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'settings.json'))
    daemon = proxy_base.Daemon('fyq365probe', '--serve')
    lock = tmp_path / 'fyq365probe.lock'
    lock.write_bytes(b'\xff\xfe not json')
    old = time.time() - 3 * proxy_base.READY_TIMEOUT
    os.utime(lock, (old, old))
    monkeypatch.setattr(daemon, 'clear_lock', lambda: None)
    assert daemon.claim_spawn(40123) is True


# T-2299-4: a handler's own timeout is kept, not overwritten by the server default
def test_2299_4_make_server_keeps_a_handler_timeout_of_its_own():
    from http.server import BaseHTTPRequestHandler
    from claude_sessions import proxy_base

    class Slow(BaseHTTPRequestHandler):
        timeout = 300

    srv = proxy_base.make_server(0, Slow, 'fyq365')
    try:
        assert srv.RequestHandlerClass.timeout == 300
    finally:
        srv.server_close()


# T-2299-6: a stalled request body gets a 408 and the connection is closed
def test_2299_6_stalled_body_gets_408_and_close():
    from claude_sessions import proxy_base

    class Stalled:
        def __init__(self):
            self.headers = {'Content-Length': '100'}
            self.rfile = self
            self.wfile = io.BytesIO()
            self.close_connection = False
            self.status = None

        def read(self, n):
            raise TimeoutError('stalled')

        def send_response(self, code):
            self.status = code

        def send_header(self, *_a):
            pass

        def end_headers(self):
            pass

    h = Stalled()
    assert proxy_base.read_body(h, 'fyq365') is None
    assert h.status == 408
    assert h.close_connection is True


# T-2299-7: the daemon servers carry no inert shutdown flags
def test_2299_7_server_has_no_inert_block_on_close_flag():
    from claude_sessions import proxy_base
    assert 'block_on_close' not in vars(proxy_base.Server)
    assert 'daemon_threads' not in vars(proxy_base.Server)


class _FakeConn:
    def getsockname(self):
        return ('127.0.0.1', 1)

    def getpeername(self):
        return ('127.0.0.1', 2)


# T-2296-F6: an unexpected error in the post-refusal drain must not skip the close
def test_2296_f6_a_drain_error_still_closes_the_refused_connection(monkeypatch):
    from types import SimpleNamespace
    from archeus.node import broker_listener as BL
    order = []

    def broken_drain(sock):
        raise AttributeError('synthetic drain failure')

    monkeypatch.setattr(BL.wire, '_drain', broken_drain)
    monkeypatch.setattr(BL, '_close', lambda sock: order.append('close'))
    backend = SimpleNamespace(attest=lambda ctx: 'evidence', release=lambda ctx, ev: None)
    listener = BL._Listener(None, 0, backend, None, None)
    listener._admit = lambda ctx, evidence: (None, 'origin_user')
    listener._refused = lambda why: order.append('refused')
    listener.handle(_FakeConn())
    assert order == ['refused', 'close']


# T-2302-F4: a store links back to a tree only through [core] worktree, any key case
def _store_naming(tmp_path, section_text):
    root = tmp_path / 'tree'
    (root / '.git').mkdir(parents=True)
    gd = tmp_path / 'store'
    gd.mkdir()
    (gd / 'config').write_text(section_text % str(root).replace('\\', '/'), encoding='utf-8')
    return str(root), str(gd)


def test_2302_f4_worktree_key_under_another_section_is_not_a_link(tmp_path):
    from claude_sessions import repos
    root, gd = _store_naming(tmp_path, '[alias]\n\tworktree = %s\n')
    assert repos._linked_back(root, gd) is False


def test_2302_f4_worktree_key_under_core_in_any_case_is_a_link(tmp_path):
    from claude_sessions import repos
    root, gd = _store_naming(tmp_path, '[Core]\n\tWorktree = %s\n')
    assert repos._linked_back(root, gd) is True


# T-2302-F2 / F3: a grandchild that holds stdout open is killed and yields no result
class _Pipe:
    def __init__(self, data=b'', gate=None):
        self._data, self._gate = data, gate

    def read(self, *_a):
        if self._gate is not None:
            self._gate.wait(10)
        return self._data

    def write(self, *_a):
        pass

    def close(self):
        pass


class _Child:
    returncode = 0
    pid = 4242

    def __init__(self, gate):
        self.stdout = _Pipe(b'partial', gate)
        self.stderr = _Pipe()
        self.stdin = _Pipe()

    def poll(self):
        return 0


def _progress_rig(monkeypatch):
    import threading
    from claude_sessions import proc as proc_mod, quota, ui
    gate = threading.Event()
    killed = []

    def terminate_tree(child, group=None):
        killed.append(child)
        gate.set()

    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: _Child(gate))
    monkeypatch.setattr(proc_mod, 'terminate_tree', terminate_tree)
    monkeypatch.setattr(quota, 'preflight', lambda args, env=None: (env, None))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'poll_event', lambda: None)
    monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
    monkeypatch.setattr(ui, '_note_failure', lambda *a, **k: None)
    return ui, killed


def test_2302_f3_a_live_stdout_reader_after_exit_kills_the_tree(monkeypatch):
    ui, killed = _progress_rig(monkeypatch)
    result = ui.run_with_progress(['x'], [], 'label', timeout=5)
    assert result == (None, False)
    assert len(killed) == 1


def test_2302_f2_stdin_variant_with_a_live_stdout_reader_yields_no_result(monkeypatch):
    ui, killed = _progress_rig(monkeypatch)
    result = ui.run_with_progress_stdin(['x'], 'prompt', [], 'label', timeout=5)
    assert result == (None, False)
    assert len(killed) == 1


# T-2301-8: a read-only inspect whose PRAGMA fails must not leak its connection
def test_2301_8_failed_pragma_closes_the_inspect_connection(monkeypatch, tmp_path):
    import sqlite3
    from archeus.infra.db import connection
    closed = []

    class Conn:
        def execute(self, sql):
            raise sqlite3.OperationalError('synthetic pragma failure')

        def close(self):
            closed.append(True)

    db = tmp_path / 'archeus.db'
    db.write_bytes(b'')
    monkeypatch.setattr(connection.sqlite3, 'connect', lambda *a, **k: Conn())
    with pytest.raises(sqlite3.OperationalError):
        connection.inspect(str(db))
    assert closed == [True]


# T-2302-F8: a failed mutant write leaves no temp file beside the tracked source
def test_2302_f8_failed_mutant_write_leaves_no_temp_file(tmp_path, monkeypatch):
    from tools import mutate_p11
    target = tmp_path / 'mod.py'
    target.write_text('old\n', encoding='utf-8')

    def refuse(src, dst):
        raise OSError('synthetic replace failure')

    monkeypatch.setattr(mutate_p11.os, 'replace', refuse)
    with pytest.raises(OSError):
        mutate_p11._write(str(target), 'new\n')
    assert not (tmp_path / 'mod.py.mutant-tmp').exists()
