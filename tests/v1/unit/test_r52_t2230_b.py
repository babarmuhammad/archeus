"""T-2230 findings F7-F11 (qwen review of archeus/node): probes and pins.

Each probe is a strict xfail that fails for the stated reason, or a passing pin for a
claim the code refutes. Fakes only: no Win32 call, no process, no native pipe. The
bridge probe uses a loopback socket pair. A probe that a fix makes pass is changed to a
plain test in the fix commit.
"""

import os
import socket
import stat
import threading
import time
from types import SimpleNamespace

import pytest

from archeus.node import broker_bridge as W
from archeus.node import linkscan
from archeus.node import mxc_cancel as cancel_mod
from archeus.node import mxc_heartbeat as H
from archeus.node import mxc_watchdog as wd
from archeus.node import staging
from archeus.node import win32_mxc as w


class StalledPipe:
    def __init__(self):
        self.sent = []
        self.released = threading.Event()

    def sendall(self, data):
        self.sent.append(data)

    def recv(self, n):
        self.released.wait()
        return b''

    def close(self):
        self.released.set()


class FakeTimer:
    made = []

    def __init__(self, interval, fn, args):
        self.fn, self.args, self.live = fn, args, True
        FakeTimer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.live = False

    def fire(self):
        if self.live:
            self.fn(*self.args)


@pytest.mark.xfail(strict=True, reason='F8: the relay to Core has no deadline, so a stalled '
                   'pipe holds the only slot after the request is read')
def test_a_request_relayed_to_a_stalled_core_pipe_is_cut_at_the_deadline():
    FakeTimer.made = []
    pipe = StalledPipe()
    bridge = W.Bridge(lambda: pipe, concurrent=1, idle_s=5.0, deadline_s=1.0, timer=FakeTimer)
    client, server = socket.socketpair()
    done = threading.Event()
    try:
        client.sendall(b'POST /v1/messages HTTP/1.1\r\nHost: x\r\n'
                       b'Authorization: Bearer brk_abc\r\nContent-Length: 2\r\n\r\nok')
        threading.Thread(target=lambda: (bridge.serve(server), done.set()),
                         daemon=True).start()
        start = time.monotonic()
        while not pipe.sent and time.monotonic() - start < 3:
            time.sleep(0.01)
        assert pipe.sent, 'the request never reached the pipe'
        for timer in FakeTimer.made:
            timer.fire()
        assert done.wait(1.0), 'the relay outlived its deadline and still holds the slot'
    finally:
        pipe.released.set()
        client.close()
        bridge.close()


def test_a_path_linked_only_through_an_alias_is_refused_by_the_grant_walk(tmp_path, monkeypatch):
    root = tmp_path / 'grant'
    sub = root / 'sub'
    sub.mkdir(parents=True)
    (root / 'plain.txt').write_text('x')
    original = os.lstat

    def lstat(path):
        if os.fspath(path) == str(sub):
            return SimpleNamespace(st_mode=stat.S_IFLNK, st_nlink=1, st_file_attributes=0x400)
        return original(path)

    monkeypatch.setattr(linkscan.os, 'lstat', lstat)
    assert linkscan.multi_linked_files(root) == []
    with pytest.raises(staging.StageError, match='an alias, never followed'):
        staging.scan_grants((str(root),))


def test_a_bytes_grant_root_is_refused_as_a_failed_scan(tmp_path):
    class Refused(Exception):
        pass

    with pytest.raises(Refused, match='hardlink scan failed; grant refused'):
        linkscan.check_grants([os.fsencode(str(tmp_path))], Refused)


def test_a_stand_down_for_an_execution_this_proxy_never_registered_is_refused(monkeypatch):
    monkeypatch.setattr(H, 'HEARTBEAT_ENABLED', True)
    appended = []

    class Channel:
        def read_status(self):
            return {'at': 100.0, 'state': wd.ARMED, 'recorded': ['someone-else-p1'],
                    'rejected': {}, 'reason': ''}

        def append(self, message):
            appended.append(message)

    proxy = H.WatchdogProxy(Channel(), lambda: 100.0, max_age_s=5.0)
    with pytest.raises(wd.WatchdogUnavailable):
        proxy.stand_down()
    assert appended == []


@pytest.mark.xfail(strict=True, reason='F10a: cancel skips the read-back once the bound has '
                   'elapsed, the case the read-back exists for')
def test_a_read_back_runs_even_when_the_quiescence_bound_has_elapsed():
    seen = []
    times = [0.0]

    def clock():
        return times.pop(0) if times else 5.0

    def wait(execution, deadline):
        seen.append('wait')
        return False

    def read_back(execution):
        seen.append('read_back')
        return True

    cancel_mod.cancel(SimpleNamespace(id='e'), lambda e: None, lambda e: None, wait,
                      read_back, lambda e, v, f: None, clock=clock, wait_s=5)
    assert 'read_back' in seen


@pytest.mark.xfail(strict=True, reason='F10b: a recorder that persists nothing leaves the '
                   'computed verdict reported as recorded')
def test_a_recorder_that_persists_nothing_does_not_yield_a_disposed_verdict():
    verdict = cancel_mod.cancel(
        SimpleNamespace(id='e'), lambda e: None, lambda e: None, lambda e, d: True,
        lambda e: True, lambda e, v, f: None, clock=lambda: 0.0, wait_s=5)
    assert verdict != cancel_mod.DISPOSED_VERIFIED


def test_a_pipe_that_fails_to_go_non_blocking_closes_both_handles(monkeypatch):
    monkeypatch.setattr(w.c, 'get_last_error', lambda: 5, raising=False)
    closed = []

    class Fn:
        def __init__(self, callback):
            self.callback = callback

        def __call__(self, *args):
            return self.callback(*args)

    def create_pipe(read, write, *_):
        read._obj.value, write._obj.value = 11, 12
        return 1

    def close(handle):
        closed.append(handle)
        return 0 if handle == 11 else 1

    api = object.__new__(w.Win32Api)
    api.functions = {name: Fn(lambda *a: 1) for name in w.SIGNATURES}
    api.functions['CreatePipe'] = Fn(create_pipe)
    api.functions['SetHandleInformation'] = Fn(lambda *a: 0)
    api.functions['CloseHandle'] = Fn(close)
    with pytest.raises(w.Win32Error):
        api.pipe(parent_reads=True)
    assert closed == [11, 12]


def test_a_process_that_fails_to_launch_closes_both_handles(monkeypatch):
    monkeypatch.setattr(w.c, 'get_last_error', lambda: 5, raising=False)
    closed = []

    def create_process(*args):
        info = args[-1]._obj
        info.process, info.thread = 201, 202
        return 0

    def close(handle):
        closed.append(handle)
        return 0 if handle == 202 else 1

    api = object.__new__(w.Win32Api)
    api.functions = {'CreateProcessW': create_process, 'CloseHandle': close}
    attributes = w.Attributes(w.c.create_string_buffer(128), (w.HANDLE * 3)(101, 102, 103))
    with pytest.raises(w.Win32Error):
        api.create_process_w(application='cmd.exe', command_line='cmd /c exit 7',
                             flags=0x80404, attributes=attributes, inherit_handles=True,
                             std_handles=(101, 102, 103), cwd='C:\\private', env={})
    assert closed == [202, 201]
