"""Codex finding (hunt-infra): archeus/infra/db/writer.py `Writer.close` drops the stop
marker when the queue stays full past the timeout, and the writer thread then blocks
forever on `self._q.get()` holding its SQLite connection. The probe fills the queue
behind a command held on an Event, closes with a tiny timeout, releases the command,
and checks the thread exits and closes its connection."""

import threading

import pytest

from archeus.infra.db import connection, migrate, writer

WAIT = 5


class _Tracked:
    def __init__(self, conn, closed):
        self._conn, self._closed = conn, closed

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        self._closed.set()
        self._conn.close()


@pytest.mark.xfail(strict=True, reason='writer.py Writer.close: the stop marker is dropped on '
                   'queue.Full (~:425) and the worker loop (~:441) blocks on an empty queue')
def test_close_over_a_full_queue_still_lets_the_writer_thread_exit(tmp_path):
    closed = threading.Event()

    def open_conn():
        c = connection.connect(str(tmp_path / 'w.db'))
        migrate.migrate(c)
        return _Tracked(c, closed)

    w = writer.Writer(open_conn, max_pending=1)
    gate, started = threading.Event(), threading.Event()

    def hold(tx):
        started.set()
        gate.wait(WAIT)

    running = w.submit(hold)
    assert started.wait(WAIT)
    queued = w.submit(lambda tx: None)
    w.close(timeout=0.05)
    gate.set()
    running.result(WAIT)
    queued.result(WAIT)
    w._thread.join(WAIT)
    assert not w._thread.is_alive()
    assert closed.is_set()
