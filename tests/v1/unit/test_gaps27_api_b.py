"""T-2002: second API probe round for archeus/api (server body parsing, schema
walker, remote host grammar, and the real loopback Core on malformed bodies).

Passing probes pin malformed input that the live Core already refuses with a
4xx instead of a 500, and that a launch code is never echoed back. Three strict
xfails name source defects: a repeated JSON key is last-wins (server.py:405), a
tunnel host port outside 1..65535 is accepted (auth.py:145), and the simulate
refusal names the Python constructor (authorization.py:1130).

Header and SSE framing are covered by the earlier rounds. Everything here runs on
loopback: TempCore starts an in-process Core on a temporary ARCHEUS_HOME and no
request leaves the machine.
"""

import types

import pytest

from archeus.api import auth, server, schemas
from v1.judge.http import TempCore

MALFORMED = [
    ('/v1/automations', {'name': 'n', 'trigger': {'kind': 'event', 'type': ['a'], 'where': 'x'},
                         'template': {}, 'idempotency_key': 'a1'}),
    ('/v1/automations', {'name': 'n', 'trigger': {'kind': 'schedule', 'every': 'soon'},
                         'template': {}, 'idempotency_key': 'a3'}),
    ('/v1/automations', {'name': 'n', 'trigger': {'kind': 'schedule', 'every': None},
                         'template': {}, 'idempotency_key': 'a5'}),
    ('/v1/automations', {'name': 'n', 'trigger': {'kind': 'event', 'type': 'x'},
                         'template': {'action': None}, 'idempotency_key': 'a6'}),
    ('/v1/automations', {'name': 'n', 'trigger': {'kind': 'event', 'type': 'x'},
                         'template': {}, 'max_depth': 2 ** 62, 'idempotency_key': 'a8'}),
    ('/v1/automations', {'name': 'n', 'trigger': {'kind': 'event', 'type': 'x'},
                         'template': {}, 'rate_limit': -1, 'idempotency_key': 'a9'}),
    ('/v1/policies/rules', {'scope_level': 'PROJECT', 'action_class': 'x', 'decision': 'ASK',
                            'match': {'a': [1, {}]}, 'boundary': {'x': 'y'},
                            'idempotency_key': 'b3'}),
    ('/v1/policies/rules', {'scope_level': 'PROJECT', 'action_class': 'x', 'decision': 'ASK',
                            'expires_at': 'not a date', 'idempotency_key': 'b4'}),
    ('/v1/policies/simulate', {'action': {'class': None, 'target': None}}),
    ('/v1/policies/simulate', {'action': {'class': 'x', 'target': 'y'}, 'extra_rules': [{}]}),
    ('/v1/policies/simulate', {'action': {'class': 'x', 'target': 'y'},
                               'extra_rules': [{'x': 1}]}),
    ('/v1/knowledge/forget', {'selector': {'project': None}, 'idempotency_key': 'b6'}),
    ('/v1/knowledge/forget', {'selector': {'ids': [1]}, 'idempotency_key': 'b8'}),
    ('/v1/context/preview', {'subject': {'kind': 'mission', 'id': None}}),
    ('/v1/context/preview', {'subject': {'kind': 'mission', 'id': 5}}),
    ('/v1/context/preview', {'subject': {'kind': 'nope', 'id': 'x'}}),
    ('/v1/feedback', {'subject': {'kind': 'x', 'id': 'y'}, 'promote': {'a': 1},
                      'idempotency_key': 'c2'}),
    ('/v1/projects', {'name': 'p', 'root_paths': ['\x00bad'], 'idempotency_key': 'd1'}),
    ('/v1/projects', {'name': 'p', 'root_paths': [''], 'idempotency_key': 'd2'}),
    ('/v1/projects', {'name': 'p', 'root_paths': ['relative/x'], 'idempotency_key': 'd3'}),
    ('/v1/projects', {'name': '', 'root_paths': [], 'idempotency_key': 'd4'}),
    ('/v1/sessions', {'harness_id': 'fake', 'cwd': '\x00', 'idempotency_key': 'd6'}),
    ('/v1/sessions', {'harness_id': 'fake', 'cwd': '', 'idempotency_key': 'd7'}),
    ('/v1/missions', {'title': 't', 'objective': 'o',
                      'success_criteria': [{'text': 'x', 'check': 'nope'}],
                      'idempotency_key': 'd9'}),
    ('/v1/devices/pair/redeem', {'code': 'x', 'platform': 'web', 'pin': '123456'}),
    ('/v1/devices/pair/redeem', {'code': 'x', 'platform': 'web', 'name': ' ', 'pin': 'abc'}),
    ('/v1/devices/launch/redeem', {'code': 'x', 'platform': 'desktop', 'name': '\x00'}),
    ('/v1/conversations/conv_missing/messages',
     {'text': 'hi', 'decision': {'approval_id': 'a', 'action_hash': 'h'},
      'confirm': {'message_id': 'm'}, 'idempotency_key': 'e3'}),
    ('/v1/conversations/conv_missing/messages', {'text': '\ud800', 'idempotency_key': 'e4'}),
    ('/v1/intents/int_missing/clarify', {'choice': 'proceed', 'text': 'answer',
                                         'idempotency_key': 'e5'}),
    ('/v1/missions/mis_missing/reprioritize', {'priority': 2 ** 70, 'idempotency_key': 'e8'}),
    ('/v1/missions/mis_missing/reprioritize', {'priority': 5, 'expected_version': 'x',
                                               'idempotency_key': 'e9'}),
]


@pytest.fixture
def core(archeus_home):
    c = TempCore(archeus_home).start()
    yield c
    c.stop()


@pytest.mark.parametrize('path, body', MALFORMED, ids=[str(i) for i in range(len(MALFORMED))])
def test_a_malformed_body_is_a_refusal_from_the_live_core_never_a_500(core, path, body):
    r = core.http('POST', path, body=body)
    assert r.status in (400, 401, 404, 409, 422), (r.status, r.body[:200])


def test_an_unknown_launch_code_is_401_and_is_not_echoed_back(core):
    secret = 'LAUNCHCODE-PROBE-7f3a9c'
    r = core.http('POST', '/v1/devices/launch/redeem', body={'code': secret, 'platform': 'web'})
    assert r.status == 401
    assert secret.encode() not in r.body


def _body(raw, schema=schemas.KEYED):
    route = types.SimpleNamespace(request_schema=schema, idempotent='required')
    return server.Handler._body(None, route, raw)


@pytest.mark.xfail(strict=True, reason='archeus/api/server.py:405 json.loads keeps the last of two '
                   'equal keys, so a repeated idempotency_key is accepted silently')
def test_a_repeated_key_in_a_body_is_refused_not_last_wins():
    with pytest.raises(schemas.Invalid):
        _body(b'{"idempotency_key": "a", "idempotency_key": "b"}')


@pytest.mark.xfail(strict=True, reason='archeus/api/auth.py:145 remote_host checks the DNS shape '
                   'only, so a port outside 1..65535 (99999, 0) is accepted as a tunnel host')
@pytest.mark.parametrize('host', ['pc.tailnet.ts.net:99999', 'pc.net:0'])
def test_a_tunnel_host_port_outside_the_tcp_range_is_refused(host):
    with pytest.raises(ValueError):
        auth.remote_host(host)


@pytest.mark.xfail(strict=True, reason='archeus/core/application/authorization.py:1130 wraps the '
                   'TypeError text, which names Action.__init__ and its keyword argument, into '
                   'the 400 detail sent to the client')
def test_a_simulate_refusal_does_not_name_a_python_constructor(core):
    r = core.http('POST', '/v1/policies/simulate', body={'action': {}})
    assert r.status == 400
    assert b'__init__' not in r.body
