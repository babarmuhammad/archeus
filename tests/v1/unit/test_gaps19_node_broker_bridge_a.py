"""T-1622 · the uncovered probes of archeus/node/broker_bridge.py lines 102-200.

Already asserted: the bearer token shape and the missing header (test_gaps_node_broker_bridge.py,
test_broker_bridge.py), the HTTP/1.0 and extra-space request line, the CONNECT and folded-line
refusals, the origin-form target and its %2e and backslash cases (test_broker_bridge.py:37-50,
380), the header count bound and the malformed header line (test_gaps2_node_broker_bridge.py),
the body limit before the read and the Content-Length digit boundaries (test_broker_bridge.py,
test_gaps_node_broker_bridge.py). This file writes the gaps those leave open: the body read in
bounded chunks, a body method without a Content-Length, a repeated single-value header, a line
that is not CRLF-terminated or is over budget, and a lower-case method.
"""

import io

import pytest

from archeus.node import broker_bridge as W


class Reads(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.sizes = []

    def read(self, n=-1):
        self.sizes.append(n)
        return super().read(n)


def test_the_body_is_read_in_chunks_of_at_most_body_chunk(monkeypatch):
    monkeypatch.setattr(W, 'BODY_CHUNK', 4)
    stream = Reads(b'POST /v1/x HTTP/1.1\r\nContent-Length: 10\r\n\r\n0123456789')
    req = W.read_request(stream)
    assert req.body == b'0123456789'
    assert stream.sizes == [4, 4, 2]


@pytest.mark.parametrize('method', ['POST', 'PUT', 'PATCH'])
def test_a_body_method_without_content_length_is_refused(method):
    with pytest.raises(W.BadRequest, match='a request body needs a Content-Length'):
        W.read_request(io.BytesIO(b'%s / HTTP/1.1\r\nHost: x\r\n\r\n' % method.encode()))


def test_a_get_without_content_length_has_an_empty_body():
    assert W.read_request(io.BytesIO(b'GET / HTTP/1.1\r\nHost: x\r\n\r\n')).body == b''


@pytest.mark.parametrize('name,value', [(b'Host', b'x'), (b'Content-Length', b'1'),
                                        (b'Authorization', b'Bearer brk_x'),
                                        (b'X-Api-Key', b'x')], ids=str)
def test_a_repeated_single_value_header_is_refused(name, value):
    line = b'%s: %s\r\n' % (name, value)
    with pytest.raises(W.BadRequest, match='appears more than once'):
        W.read_request(io.BytesIO(b'GET / HTTP/1.1\r\n' + line + line + b'\r\n'))


def test_a_line_that_is_not_crlf_terminated_or_is_over_budget_is_refused():
    with pytest.raises(W.BadRequest, match='too long or not CRLF'):
        W.read_request(io.BytesIO(b'GET / HTTP/1.1\n\r\n'))
    with pytest.raises(W.BadRequest, match='too long or not CRLF'):
        W.read_request(io.BytesIO(b'GET /' + b'a' * 100 + b' HTTP/1.1\r\n\r\n'),
                       max_header_bytes=50)


@pytest.mark.parametrize('method', ['get', 'connect'])
def test_a_lower_case_or_connect_method_is_not_relayed(method):
    with pytest.raises(W.BadRequest, match='is not relayed'):
        W.read_request(io.BytesIO(b'%s / HTTP/1.1\r\n\r\n' % method.encode()))
