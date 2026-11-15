"""T-2047 (P20 probe, round 2): request parsing and schema validation on the local HTTP API,
called in-process through the same seams the existing server and auth suites use: the
Handler methods on fake receivers, `auth.Origin` over parsed header blocks, and
`schemas.validate`. No socket, no process, no real home.

Passing probes pin edge behaviour that is correct. Strict xfails name source defects:
auth.py:130 and auth.py:133 (fetch metadata reads only the first of repeated headers)
and server.py:400 (a zero-padded Content-Length is counted as too long).

Not repeated here: duplicate Host (test_gaps26_server_a), negative Content-Length
(test_gaps18_api_server_f documents it as an open keep-alive question; test_broker_bridge
pins -1), query repetition and cursor digits (test_pins_api_routes), path segments
(test_gaps27_api_routes_a).
"""

import http.client
import io
import json
from types import SimpleNamespace

import pytest

from archeus.api import auth, schemas, server

PORT = 8777
HOST = '127.0.0.1:%d' % PORT


def _headers(*lines):
    raw = ''.join(line + '\r\n' for line in lines) + '\r\n'
    return http.client.parse_headers(io.BytesIO(raw.encode('latin-1')))


def _origin():
    return auth.Origin(PORT)


def _route(schema=schemas.REPRIORITIZE, idempotent='required'):
    return SimpleNamespace(request_schema=schema, idempotent=idempotent)


def _body(raw, route=None):
    return server.Handler._body(None, route or _route(), raw)


def _length(*lines):
    return server.Handler._length(SimpleNamespace(headers=_headers(*lines)))


# ── fetch metadata and Origin with odd header values ──

@pytest.mark.xfail(strict=True, reason='archeus/api/auth.py:130 headers.get reads only the first '
                   'Sec-Fetch-Site; a second cross-site value is ignored (server.py:439 passes '
                   'the whole header block)')
def test_a_second_cross_site_fetch_metadata_header_refuses_the_request():
    h = _headers('Host: ' + HOST, 'Sec-Fetch-Site: same-origin', 'Sec-Fetch-Site: cross-site')
    assert _origin().fetch_ok(h) is False


@pytest.mark.xfail(strict=True, reason='archeus/api/auth.py:133 headers.get reads only the first '
                   'Origin; a second foreign Origin is ignored and the request is accepted')
def test_a_second_foreign_origin_header_refuses_the_request():
    h = _headers('Host: ' + HOST, 'Origin: http://' + HOST, 'Origin: https://evil.example')
    assert _origin().fetch_ok(h) is False


@pytest.mark.parametrize('extra', ['Origin:', 'Origin: null', 'Origin: http://127.0.0.1:8777\x00'])
def test_an_empty_null_or_nul_origin_is_refused(extra):
    h = _headers('Host: ' + HOST, extra)
    assert _origin().fetch_ok(h) is False


@pytest.mark.parametrize('value', ['', 'same-site', 'cross-site', 'same-origin\x00'])
def test_an_empty_or_unknown_fetch_site_is_refused(value):
    h = _headers('Host: ' + HOST, 'Sec-Fetch-Site: ' + value)
    assert _origin().fetch_ok(h) is False


@pytest.mark.parametrize('host', [HOST + '.', HOST + '\x00', '127.0.0.1:%05d' % PORT,
                                  '127.0.0.1:%d ' % PORT, 'LOCALHOST:%d' % PORT, ''])
def test_a_host_that_is_not_the_exact_loopback_name_is_refused(host):
    assert _origin().host_ok(host or None) is False


# ── Content-Length framing ──

@pytest.mark.parametrize('value', ['²', 'é', '+5', '5 5', '5\x00', '0x10', '1_000'])
def test_a_content_length_with_non_ascii_digits_or_signs_is_unframed(value):
    assert _length('Content-Length: ' + value) is None


def test_a_content_length_padded_to_19_digits_is_the_too_large_marker_not_a_500():
    assert _length('Content-Length: ' + '9' * 19) == server.MAX_BODY + 1


def test_an_empty_content_length_is_no_body():
    assert _length('Content-Length:') == 0


@pytest.mark.xfail(strict=True, reason='archeus/api/server.py:400 counts leading zeros as digits '
                   '(len(text.lstrip("-")) > 18), so a 5-byte length padded to 25 digits is '
                   'answered 413 as if it were huge')
def test_a_zero_padded_content_length_is_the_length_it_names():
    assert _length('Content-Length: ' + '0' * 20 + '5') == 5


# ── JSON body against the declared shape ──

@pytest.mark.parametrize('priority', ['NaN', 'Infinity', '-Infinity', '1e400', 'true', '1.5',
                                      '9223372036854775808', '-9223372036854775809', '"3"', 'null'])
def test_a_non_integer_priority_is_refused_as_invalid_request(priority):
    raw = ('{"idempotency_key": "k", "priority": %s}' % priority).encode()
    with pytest.raises(schemas.Invalid):
        _body(raw)


def test_an_integer_at_the_64_bit_edge_is_taken():
    raw = b'{"idempotency_key": "k", "priority": 9223372036854775807}'
    assert _body(raw)['priority'] == 2 ** 63 - 1


def test_a_five_thousand_digit_integer_literal_is_invalid_not_a_crash():
    raw = b'{"idempotency_key": "k", "priority": ' + b'9' * 5000 + b'}'
    with pytest.raises(schemas.Invalid):
        _body(raw)


def test_a_bom_or_undecodable_body_is_refused_as_not_json():
    for raw in (b'\xef\xbb\xbf{"idempotency_key": "k", "priority": 1}', b'\xff\xfe{}'):
        with pytest.raises(schemas.Invalid) as e:
            _body(raw)
        assert e.value.field is None


def test_a_duplicate_json_key_is_refused_not_last_wins():
    with pytest.raises(schemas.Invalid):
        _body(b'{"idempotency_key": "k", "priority": 1, "priority": 2}')


def test_a_lone_surrogate_escape_in_a_string_field_is_refused():
    route = _route(schemas.REDEEM, idempotent=None)
    with pytest.raises(schemas.Invalid):
        _body(b'{"code": "\\ud800", "platform": "web"}', route)


def test_a_blank_idempotency_key_is_refused_before_the_schema():
    with pytest.raises(schemas.Invalid) as e:
        _body(b'{"idempotency_key": "   ", "priority": 1}')
    assert e.value.field == 'idempotency_key'


def test_a_nan_inside_an_open_object_is_refused():
    schema = {'type': 'object', 'open': True, 'properties': {'a': {'type': 'string'}},
              'required': ['a']}
    with pytest.raises(schemas.Invalid):
        schemas.validate({'a': 'x', 'extra': {'deep': [float('nan')]}}, schema)


# ── the error body never carries a secret or raw exception text ──

def test_an_unexpected_exception_answers_a_reference_and_never_its_message():
    status, code, detail, _ = server.translate(RuntimeError('boom dev_' + 'A' * 43))
    assert (status, code) == (500, 'internal')
    assert 'dev_' not in json.dumps(detail)
    assert 'boom' not in json.dumps(detail)


def test_a_bearer_token_that_is_only_separator_space_is_no_credential():
    assert auth.bearer('Bearer    ') is None
    assert auth.bearer('Bearer') is None
