"""p17-design-gate §7 and T07: when Core restarts on another port, the running TUI
stream rediscovers the local Core and reconnects there, without the test
replacing the client."""

import queue
import time

from archeus.cli.tui import client as C
from v1.judge.http import TempCore, free_port


def test_a_restarted_core_on_another_port_is_reached_by_the_running_stream(monkeypatch, tmp_path):
    home = tmp_path / 'archeus-home'
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)

    first = TempCore(home).start()
    core = C.Core(first.port, first.token)
    out = queue.Queue()
    stream = C.Stream(core, out)
    stream.start()
    try:
        _until(out, 'stream_open')
        first.stop(kill=True)
        second = TempCore(home, port=free_port()).start()
        assert second.port != first.port
        _until(out, 'stream_open', timeout=30)
        assert core.base == second.base_url
    finally:
        stream.stop()
        second.stop(kill=True)


def _until(out, signal, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            kind, name = out.get(timeout=0.2)
        except queue.Empty:
            continue
        if (kind, name) == ('signal', signal):
            return
    raise AssertionError('no %s signal' % signal)
