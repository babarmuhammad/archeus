"""T-1794: bridge-side probes for archeus/node/broker_bridge.py read_request and frame, the
branches no existing broker test pins (checked by grep over tests/v1/unit/*broker* and the
test_gaps*node_broker* files). Each probe names its source line.

P1 broker_bridge.py:140  a header value with an obs-text byte is decoded latin-1, relayed
                         byte-identical by frame (:180).
P2 broker_bridge.py:103  an obs-text byte inside the broker token is refused by the admit
                         regex; the same token in ASCII is admitted.
P3 broker_bridge.py:163-165  a Content-Length with leading zeros is the number it spells,
                         and frame writes the canonical length once.
P4 broker_bridge.py:140  OWS (tab and space) around a Content-Length value is stripped.
P5 broker_bridge.py:152  any Transfer-Encoding header, even an empty or identity value, is
                         refused on a body-less GET.
P6 broker_bridge.py:126  a query on a path the bridge does not broker is split off and kept
                         verbatim; the bridge routes nothing (module docstring: decides nothing).

Seams: io.BytesIO only. No socket, pipe, process or network is opened.
"""

import io

import pytest

from archeus.node import broker_bridge as W


def raw(*lines, body=b''):
    return ('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1') + body


def test_an_obs_text_header_value_is_decoded_latin1_and_relayed_byte_identical():
    data = raw('GET /v1/models HTTP/1.1', 'X-Note: caf\xe9')
    req = W.read_request(io.BytesIO(data))
    assert req.header('x-note') == 'caf\xe9'
    assert b'X-Note: caf\xe9\r\n' in W.frame(req)


def test_an_obs_text_byte_in_the_broker_token_is_refused_and_the_ascii_token_is_admitted():
    obs = raw('POST /v1/messages HTTP/1.1', 'Authorization: Bearer brk_\xe9', 'Content-Length: 0')
    with pytest.raises(W.Unauthorized) as refused:
        W.read_request(io.BytesIO(obs), admit=W._admit_bridge)
    assert refused.value.status == 401
    ascii_ok = raw('POST /v1/messages HTTP/1.1', 'Authorization: Bearer brk_e', 'Content-Length: 0')
    assert W.read_request(io.BytesIO(ascii_ok), admit=W._admit_bridge).method == 'POST'


@pytest.mark.parametrize('length,body', [('0005', b'hello'), ('000', b'')])
def test_a_content_length_with_leading_zeros_is_the_number_it_spells(length, body):
    data = raw('POST /v1/messages HTTP/1.1', 'Authorization: Bearer brk_x',
               'Content-Length: ' + length, body=body)
    req = W.read_request(io.BytesIO(data), admit=W._admit_bridge)
    assert req.body == body
    relayed = W.frame(req)
    assert relayed.count(b'Content-Length') == 1
    assert b'\r\nContent-Length: %d\r\n\r\n' % len(body) in relayed


def test_tab_and_space_around_a_content_length_value_are_stripped():
    data = raw('POST /v1/messages HTTP/1.1', 'Content-Length:\t 5 \t', body=b'hello')
    assert W.read_request(io.BytesIO(data)).body == b'hello'


@pytest.mark.parametrize('value', ['', 'identity', 'gzip, chunked'])
def test_any_transfer_encoding_header_is_refused_even_on_a_body_less_get(value):
    data = raw('GET /v1/models HTTP/1.1', 'Transfer-Encoding: ' + value)
    with pytest.raises(W.BadRequest, match='a chunked or transfer-encoded request body is refused'):
        W.read_request(io.BytesIO(data))


@pytest.mark.parametrize('target', ['/admin?x=1&y=2', '/v1/messages?', '/v1/models?next=1'])
def test_a_query_on_a_path_the_bridge_does_not_broker_is_kept_verbatim(target):
    req = W.read_request(io.BytesIO(raw('GET %s HTTP/1.1' % target)))
    assert req.path == target.partition('?')[0]
    assert req.query == target.partition('?')[2]
    assert W.frame(req).startswith(b'GET ' + target.encode('ascii') + b' HTTP/1.1\r\n')
