"""The gaps in archeus/api/sse.py Streams: the supersede rule at a device's own cap
(the pool count and the pool cap are not touched by it) and which superseded streams
are hung up.

The db is a fake with a writer whose wake is recorded; the connections are fakes that
count shutdown calls. No socket, no network, no subprocess, no real home.

Already pinned by name, not repeated here: a full pool refusing a new device
(test_gaps_api_sse.py: test_a_full_pool_refuses_a_new_device_with_429_and_writes_nothing),
a superseded stream never being the last open one (test_fix_sse.py: test_a_superseded_stream_is_never_the_last_one_open),
the superseded stream's teardown (test_gaps3_api_sse.py: test_a_superseded_stream_in_flight_releases_nothing),
and the closing deadline (test_fix_sse.py: test_a_revoked_stream_that_never_finishes_is_hung_up_after_the_deadline).
"""

import socket
import types

import pytest

from archeus.api import sse


class _Conn:
    def __init__(self):
        self.shut = 0

    def shutdown(self, how):
        assert how == socket.SHUT_RDWR
        self.shut += 1


def _streams(wakes):
    db = types.SimpleNamespace(writer=types.SimpleNamespace(wake=lambda: wakes.append(1)))
    return sse.Streams(db)


def test_supersede_keeps_pool_count_and_skips_pool_cap(monkeypatch):
    monkeypatch.setattr(sse, 'MAX_STREAMS', 4)
    monkeypatch.setattr(sse, 'PER_DEVICE', 2)
    st = _streams([])
    for dev in ('dvc_a', 'dvc_b'):
        for _ in range(2):
            st._register(dev, _Conn())
    assert st.count() == sse.MAX_STREAMS
    newest, first = st._register('dvc_a', _Conn())
    assert first is False
    assert st.count() == sse.MAX_STREAMS
    assert newest.connection_id in st.connections('dvc_a')
    assert len(st.connections('dvc_a')) == sse.PER_DEVICE
    with pytest.raises(sse.TooManyStreams):
        st._register('dvc_c', _Conn())


def test_superseded_unstarted_is_not_hung_up_and_a_started_one_is(monkeypatch):
    monkeypatch.setattr(sse, 'PER_DEVICE', 2)
    wakes = []
    st = _streams(wakes)
    c1, c2 = _Conn(), _Conn()
    unstarted, _ = st._register('dvc_a', c1)
    started, _ = st._register('dvc_a', c2)
    started.started = True
    st._register('dvc_a', _Conn())
    assert unstarted.why == 'superseded' and unstarted.closing.is_set()
    assert c1.shut == 0 and wakes
    st._register('dvc_a', _Conn())
    assert started.why == 'superseded' and started.closing.is_set()
    assert c2.shut == 1
