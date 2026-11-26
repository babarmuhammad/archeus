"""T-1688: uncovered branch of `archeus/node/broker_listener.py` `_Listener.handle`: a peer whose
connection resets while its request is read (a non-timeout OSError inside `_Raw.readinto`) is
refused as 'error'. Fail closed: the broker never sees a request, nothing is sent back, the
connection is closed and it leaves the open set.

Seams: origin validation and attestation are replaced on the origin module with fakes; the
connection is a fake socket and the broker a fake with the `serve` and `audit` shape `handle`
uses. No real socket and no process is involved.
"""

import types

from archeus.node import broker_listener as L

PORT = 40123


class _ResetFile:
    def readinto(self, b):
        raise ConnectionResetError('peer reset')


class _Conn:
    def __init__(self):
        self.sent = b''
        self.closed = False

    def getsockname(self):
        return ('127.0.0.1', PORT)

    def getpeername(self):
        return ('127.0.0.1', 50000)

    def makefile(self, mode, buffering=None):
        return _ResetFile()

    def settimeout(self, seconds):
        pass

    def sendall(self, data):
        self.sent += data

    def shutdown(self, how):
        self.closed = True

    def recv(self, size):
        return b''

    def close(self):
        self.closed = True


class _Broker:
    def __init__(self):
        self._clock = lambda: 0.0
        self.audit = []
        self.seen = []

    def serve(self, reader, send, principal, listener):
        self.seen.append(reader.readline(100))


class _Backend:
    def attest(self, ctx):
        return types.SimpleNamespace(origin=L.OriginClass.EXECUTION)

    def release(self, ctx, evidence):
        pass

    def valid(self, ctx, evidence):
        return True


def test_a_peer_that_resets_mid_request_is_refused_and_nothing_reaches_the_broker(monkeypatch):
    monkeypatch.setattr(L.origin, 'validate_evidence', lambda ctx, ev: True)
    monkeypatch.setattr(L.origin, 'direct_loopback', lambda ctx: True)
    broker = _Broker()
    lst = L._Listener(None, PORT, _Backend(), lambda ev: 'archeus.x',
                      types.SimpleNamespace(broker=broker))
    lst.binding = types.SimpleNamespace(execution_id='e1', model='m')
    conn = _Conn()

    lst.handle(conn)

    assert broker.seen == []
    assert conn.sent == b''
    assert conn.closed
    assert lst._conns == set()
    assert broker.audit == [{'execution_id': 'e1', 'model': 'm', 'endpoint': 'accept:error',
                             'status': 403, 'bytes_in': 0, 'bytes_out': 0, 'duration_ms': 0}]
