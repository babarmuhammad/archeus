"""Q276: an SSE stream write is bounded, so a reader that stops reading cannot hold
its stream thread for ever (archeus/api/sse.py start_stream, owner answer (a))."""

from archeus.api import server


class _Conn:
    def __init__(self):
        self.timeouts = []

    def settimeout(self, t):
        self.timeouts.append(t)


class _Wfile:
    def flush(self):
        pass


class _Stub:
    def __init__(self):
        self.connection = _Conn()
        self.wfile = _Wfile()

    def send_response(self, code):
        pass

    def send_header(self, k, v):
        pass

    def end_headers(self):
        pass


def test_q276_a_stream_write_has_a_timeout():
    stub = _Stub()
    server.Handler.start_stream(stub)
    (t,) = stub.connection.timeouts
    assert t is not None and 0 < t <= 60
    assert t == server.STREAM_WRITE_TIMEOUT_S
