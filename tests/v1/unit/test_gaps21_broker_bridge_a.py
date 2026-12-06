"""T-1687: uncovered branches of `archeus/node/broker_bridge.py`: `clean()` (no test names it),
an empty header name (`: x`, refused by `read_request`), and the local 400 that `_serve` answers
when reading the client's bytes raises OSError, which must never open the pipe.

Seams: the client socket is a fake; the bridge binds only its own 127.0.0.1 port 0 listener and
its connect callable is a recording lambda. No process, pipe or job object is touched.
"""

import io

import pytest

from archeus.node import broker_bridge as W


@pytest.mark.parametrize('text', ['a\rb', 'a\nb', 'a\x00b', 'a\x1bb', 'a\x7fb'])
def test_a_control_character_in_a_value_relayed_back_is_not_clean(text):
    assert not W.clean(text)


@pytest.mark.parametrize('text', ['tab\there', 'plain value', 'café'])
def test_tab_and_printable_values_are_clean(text):
    assert W.clean(text)


@pytest.mark.parametrize('text', ['Ā', 'a€b', 'a\ud800b'])
def test_a_value_the_latin1_writer_cannot_encode_is_not_clean(text):
    assert not W.clean(text)


def test_every_value_clean_accepts_encodes_as_latin1_in_the_writer():
    for cp in range(0x10000):
        text = 'v%cv' % cp
        if W.clean(text):
            ('X-Value: %s\r\n' % text).encode('latin-1')


def test_a_header_line_with_an_empty_name_is_refused_before_it_is_kept():
    data = b'POST /v1/messages HTTP/1.1\r\n: x\r\nContent-Length: 0\r\n\r\n'
    with pytest.raises(W.BadRequest, match='malformed header line'):
        W.read_request(io.BytesIO(data))


class _ResetClient:
    def readline(self, n):
        raise ConnectionResetError('client reset')

    def read(self, n):
        raise ConnectionResetError('client reset')


class _Client:
    def __init__(self):
        self.sent = b''

    def settimeout(self, seconds):
        pass

    def makefile(self, mode, *args, **kwargs):
        return _ResetClient()

    def sendall(self, data):
        self.sent += data

    def shutdown(self, how):
        pass


class _Timer:
    def __init__(self, delay, fn, args):
        pass

    def start(self):
        pass

    def cancel(self):
        pass


def test_a_client_whose_bytes_cannot_be_read_gets_a_local_400_and_never_opens_the_pipe():
    opened = []
    bridge = W.Bridge(lambda: opened.append(True), timer=_Timer)
    try:
        client = _Client()
        bridge.serve(client)
        assert client.sent == b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n'\
                              b'Connection: close\r\n\r\n'
        assert opened == []
        assert bridge.busy_refused == 0
        assert bridge._slots.acquire(blocking=False)
        bridge._slots.release()
    finally:
        bridge.close()
