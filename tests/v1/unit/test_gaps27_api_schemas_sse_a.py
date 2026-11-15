"""T-1967: probes for archeus/api/schemas.py request shapes and archeus/api/sse.py.

Passing probes pin edge behaviour that is already right: enum words in another case
or padded, unhashable values in enum fields, a huge int inside an open object, key
length counted in characters, the reconnect cursor grammar and its refusals, identities
framed with control and bidi characters, a frame that never carries a payload, and a
writer that dies with a non-OSError mid-stream still releasing its slot.

Strict xfails name a source defect: a declared `number` takes NaN and inf, an integer
field takes a value no SQLite INTEGER can hold, and a stream's teardown swallows only
socket errors, so any other failure leaks the stream's pool slot.

Everything is in-process: schemas.validate on literal bodies, routes.events_stream and
sse.frame on fake requests, Streams.serve on a fake db and writer. No socket, thread,
process, clock or filesystem is involved.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.api import routes, schemas, sse
from archeus.api.schemas import Invalid
from archeus.infra.eventlog import outbox

NUMBER_BODY = {'type': 'object', 'properties': {'x': {'type': 'number'}}, 'required': ['x']}


@pytest.mark.parametrize('scope', ['OBSERVE', 'Observe', ' observe', 'observe '])
def test_a_launch_scope_in_another_case_or_padded_is_refused(scope):
    with pytest.raises(Invalid) as e:
        schemas.validate({'scopes': [scope]}, schemas.LAUNCH_CODE)
    assert e.value.field == 'scopes[0]' and e.value.why.startswith('must be one of')


@pytest.mark.parametrize('slot', ['DESKTOP SHELL', 'Desktop shell', 'desktop-shell'])
def test_a_supersede_slot_in_another_case_is_refused(slot):
    with pytest.raises(Invalid) as e:
        schemas.validate({'supersede': slot}, schemas.LAUNCH_CODE)
    assert e.value.field == 'supersede' and e.value.why.startswith('must be one of')


@pytest.mark.parametrize('body', [
    {'scopes': [[]]},
    {'scopes': [{}]},
    {'scopes': [['observe']]},
    {'supersede': []},
    {'supersede': {'desktop shell': True}},
], ids=['list-item', 'dict-item', 'nested-scope', 'list-slot', 'dict-slot'])
def test_an_unhashable_value_in_an_enum_field_is_a_refusal_not_a_type_error(body):
    with pytest.raises(Invalid):
        schemas.validate(body, schemas.LAUNCH_CODE)


def test_a_huge_int_inside_an_open_object_is_walked_without_an_overflow():
    schemas.validate({'a': 10 ** 400, 'b': [-(10 ** 400)]}, {'type': 'object'})


def test_an_idempotency_key_is_counted_in_characters_not_bytes():
    body = dict(title='t', objective='o')
    schemas.validate(dict(body, idempotency_key='é' * 128), schemas.CREATE_MISSION)
    with pytest.raises(Invalid) as e:
        schemas.validate(dict(body, idempotency_key='é' * 129), schemas.CREATE_MISSION)
    assert e.value.field == 'idempotency_key'
    assert e.value.why == 'is longer than 128 characters'


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/domain/shapes.py:37-38 a declared 'number' field takes NaN and inf: only "
    "open or untyped objects get the finite check (_text, shapes.py:80), so a declared "
    "number is never refused for non-finite"))
@pytest.mark.parametrize('value', [float('nan'), float('inf'), float('-inf')],
                         ids=['nan', 'inf', 'neg-inf'])
def test_a_declared_number_field_refuses_a_non_finite_value(value):
    with pytest.raises(Invalid):
        schemas.validate({'x': value}, NUMBER_BODY)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/api/schemas.py:1265 REPRIORITIZE priority is an unbounded integer "
    "(shapes.py:37): 2**63 and 10**400 pass, reprioritise stores the value, and SQLite raises "
    "OverflowError above 64 bits, so the client gets a 500 instead of a refusal"))
@pytest.mark.parametrize('priority', [2 ** 63, 10 ** 400], ids=['2**63', '10**400'])
def test_a_priority_beyond_the_sqlite_integer_range_is_refused_at_the_boundary(priority):
    with pytest.raises(Invalid):
        schemas.validate({'idempotency_key': 'k', 'priority': priority}, schemas.REPRIORITIZE)


class _StreamReq:
    """The face routes.events_stream touches: headers, query and the sse seam."""

    def __init__(self, headers=None, query=None):
        self.headers, self.query, self.calls = headers or {}, query or {}, []
        self.api = SimpleNamespace(sse=SimpleNamespace(serve=self._serve))

    def _serve(self, req, cursor, keep):
        self.calls.append(cursor)


@pytest.mark.parametrize('raw', ['0', '42', '9' * 18], ids=['zero', 'plain', 'max-18-digits'])
def test_a_reconnect_header_of_plain_digits_is_the_cursor(raw):
    req = _StreamReq(headers={'Last-Event-ID': raw})
    routes.events_stream(req)
    assert req.calls == [int(raw)]


@pytest.mark.parametrize('raw', [' 42', '42 ', '+42', '-1', '4_2', '4.2', '0x2a', 'true',
                                 '٤٢', '9' * 19],
                         ids=['lead-space', 'trail-space', 'plus', 'minus', 'underscore',
                              'float', 'hex', 'word', 'arabic-digits', 'nineteen-digits'])
def test_a_reconnect_header_that_is_not_plain_digits_is_refused_before_any_stream(raw):
    req = _StreamReq(headers={'Last-Event-ID': raw})
    with pytest.raises(Invalid) as e:
        routes.events_stream(req)
    assert e.value.field == 'cursor' and req.calls == []


def test_a_refused_reconnect_header_never_falls_back_to_the_after_query():
    req = _StreamReq(headers={'Last-Event-ID': 'x'}, query={'after': ['7']})
    with pytest.raises(Invalid):
        routes.events_stream(req)
    assert req.calls == []


@pytest.mark.parametrize('raw', ['-1', 'abc', '1e3', ' 1'], ids=['minus', 'word', 'exp', 'space'])
def test_an_after_query_cursor_follows_the_same_grammar(raw):
    req = _StreamReq(query={'after': [raw]})
    with pytest.raises(Invalid) as e:
        routes.events_stream(req)
    assert e.value.field == 'cursor' and req.calls == []


def _event(id_='run-1', workspace='w1', type_='run.started', payload=None):
    return SimpleNamespace(seq=7, type=type_, subject=SimpleNamespace(kind='run', id=id_),
                           workspace=workspace, project='p1', payload=payload or {})


@pytest.mark.parametrize('ch', ['\x00', '\x1b', '\x7f', '‮', ' ', '\x85'],
                         ids=['nul', 'esc', 'del', 'rlo', 'line-sep', 'nel'])
def test_a_control_or_bidi_character_in_an_identity_stays_inside_one_json_data_line(ch):
    raw = sse.frame(_event(id_='a' + ch + 'b', workspace='w' + ch)).decode('utf-8')
    lines = raw[:-2].split('\n')
    assert [ln.split(':', 1)[0] for ln in lines] == ['id', 'event', 'data']
    payload = json.loads(lines[2][len('data: '):])
    assert payload['subject']['id'] == 'a' + ch + 'b'
    assert payload['scope'] == {'workspace': 'w' + ch, 'project': 'p1'}


def test_a_frame_never_carries_an_event_payload_so_a_secret_in_one_cannot_reach_the_stream():
    raw = sse.frame(_event(payload={'token': 'sk-test-TESTSECRET'}))
    assert b'TESTSECRET' not in raw and b'payload' not in raw


class _Ctx:
    def __enter__(self):
        return 'conn'

    def __exit__(self, *exc):
        return False


class _Writer:
    commit_count = 0

    def wake(self):
        pass

    def wait_commit(self, seen, timeout, until=None):
        return self.commit_count


class _Db:
    def __init__(self):
        self.writer = _Writer()

    def read(self):
        return _Ctx()


class _Conn:
    def __init__(self, err=None):
        self.err = err

    def shutdown(self, how):
        if self.err is not None:
            raise self.err


class _Req:
    def __init__(self, conn=None, write_error=None):
        self.principal = {'device_id': 'dev-1'}
        self.connection, self.token_hash = conn, 'th'
        self.write_error = write_error

    def start_stream(self):
        pass

    def write(self, data):
        if self.write_error is not None:
            raise self.write_error

    def run(self, fn, kwargs, *, keyed=True):
        pass

    def origin_holds(self):
        return True


@pytest.fixture
def streams(monkeypatch):
    monkeypatch.setattr(sse.outbox, 'head', lambda conn: 0)
    monkeypatch.setattr(sse.outbox, 'events_after', lambda conn, cursor, *, limit: [_event()])
    return sse.Streams(_Db(), heartbeat_s=15.0)


def test_a_writer_that_dies_with_a_non_socket_error_mid_stream_still_frees_the_slot(
        streams, monkeypatch):
    monkeypatch.setattr(sse.Streams, '_still_valid', lambda self, h: True)
    req = _Req(write_error=ValueError('I/O operation on closed file'))
    with pytest.raises(ValueError):
        streams.serve(req, None)
    assert streams.count() == 0


@pytest.mark.xfail(strict=True, reason=(
    "archeus/api/sse.py:53-58 hangup catches only OSError and AttributeError; any other "
    "teardown error from shutdown escapes serve's finally before _unregister and done.set "
    "(sse.py:178-182), so the stream keeps its pool slot"))
def test_a_teardown_error_other_than_a_socket_error_still_frees_the_stream_slot(
        streams, monkeypatch):
    monkeypatch.setattr(sse.Streams, '_still_valid', lambda self, h: False)
    req = _Req(conn=_Conn(err=ValueError('I/O operation on closed file')))
    assert streams.serve(req, None) is None
    assert streams.count() == 0
