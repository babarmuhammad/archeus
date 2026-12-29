"""T-1751 · route-boundary gap probes for archeus/api/routes.py (round 28, slice A).

Each probe targets a branch that no existing test in tests/v1 names by its
handler, message or header value (checked by grep before writing):

  P1  archeus/api/routes.py:827-828  a user message carrying both a `decision`
      and a `confirm` is refused with the ValueError text, and translate maps
      it to 400 invalid_request (archeus/api/server.py:128 translate, the
      ValueError arm). The string "not both" appears in no test.
  P2  archeus/api/routes.py:102-107  `_loopback` with a loopback peer and NO
      Host header: auth.py:115 `local_host(None)` is False, so the route
      answers 403 host_not_allowed, never a TypeError. No test sends a missing
      Host to a local-only route. A loopback peer with the loopback Host is the
      positive control.
  P3  archeus/api/routes.py:1373-1383  `match` answers a known path with a verb
      the table does not carry as 405, for HEAD and OPTIONS as well as the verbs
      named by the existing tests; an unknown path answers 404 whatever the verb.
  P4  archeus/api/routes.py:1361-1366  `_compile` escapes the dot of a literal
      path: `/sw.js` does not match `/swxjs`. A regex `.` would let it through.
  P5  archeus/api/routes.py:1088-1357  every ROUTES row is the first match for
      its own method and a sample path built from its template. A row shadowed
      by an earlier row of the same method would answer the wrong handler.
  P6  archeus/api/routes.py:1090  `/assets/*` matches a nested name, refuses the
      bare prefix, and carries the name as the `path` parameter. Static.asset
      (archeus/api/server.py) does the containment; this only pins the route half.

Strict xfails: none. Every probe here passes against the current source, so
this file is a set of regression probes, not a list of defects.

Fakes only: no Core, no socket, no home directory.
"""

import re
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes, server
from archeus.api.routes import Refused


def _req(body=None, headers=None, peer=('127.0.0.1', 50000), scopes=('control', 'approve')):
    return SimpleNamespace(
        body=body or {}, query={}, params={'id': 'cnv_1'}, headers=headers or {},
        peer=peer, api=SimpleNamespace(origin=auth.Origin(7337)),
        principal={'scopes': list(scopes), 'principal_id': 'usr_1', 'device_id': 'dev_1',
                   'origin': 'local'})


def _refused(method, path):
    with pytest.raises(Refused) as got:
        routes.match(method, path)
    return got.value


# P1 · routes.py:827-828 and server.py translate (ValueError arm)

def test_a_message_with_a_decision_and_a_confirmation_is_one_400_not_a_decision():
    body = {'text': 'yes', 'decision': {'approval_id': 'apv_1', 'action_hash': 'h'},
            'confirm': {'message_id': 'msg_1'}}
    with pytest.raises(ValueError) as got:
        routes.post_message(_req(body=body))
    assert str(got.value) == 'a message carries a decision or a confirmation, not both'
    assert server.translate(got.value) == (
        400, 'invalid_request',
        {'why': 'a message carries a decision or a confirmation, not both'}, {})


# P2 · routes.py:102-107 and auth.py:115-117

def test_a_local_only_route_refuses_a_request_with_no_host_header_as_403():
    got = _refused_loopback(_req(headers={}))
    assert (got.status, got.code) == (403, 'host_not_allowed')


def test_a_local_only_route_admits_the_loopback_peer_on_the_loopback_host():
    routes._loopback(_req(headers={'Host': '127.0.0.1:7337'}))


def _refused_loopback(req):
    with pytest.raises(Refused) as got:
        routes._loopback(req)
    return got.value


# P3 · routes.py:1373-1383

@pytest.mark.parametrize('method', ['HEAD', 'OPTIONS', 'PUT'])
def test_a_known_path_with_a_verb_it_does_not_carry_is_405_not_404(method):
    got = _refused(method, '/v1/missions')
    assert (got.status, got.code) == (405, 'method_not_allowed')


def test_an_unknown_path_is_404_whatever_the_verb():
    for method in ('GET', 'HEAD', 'DELETE'):
        got = _refused(method, '/v1/no-such-route')
        assert (got.status, got.code) == (404, 'not_found'), method


# P4 · routes.py:1361-1366

def test_the_dot_of_a_literal_path_is_not_a_wildcard():
    assert _refused('GET', '/swxjs').status == 404
    route, params = routes.match('GET', '/sw.js')
    assert route.handler is routes.service_worker and params == {}


# P5 · routes.py:1088-1357 (the table itself)

def _sample(path):
    if path.endswith('/*'):
        return path[:-1] + 'a/b.js'
    return re.sub(r'\{\w+\}', 'x1', path)


def test_every_route_row_is_the_first_match_for_its_own_method_and_a_sample_path():
    failures = []
    for row in routes.ROUTES:
        got, _params = routes.match(row.method, _sample(row.path))
        if got is not row:
            failures.append((row.method, row.path, got.method, got.path))
    assert failures == []


# P6 · routes.py:1090

def test_the_asset_pattern_carries_a_nested_name_and_refuses_the_bare_prefix():
    route, params = routes.match('GET', '/assets/a/b.js')
    assert route.handler is routes.static_asset and params == {'path': 'a/b.js'}
    assert _refused('GET', '/assets/').status == 404
    assert _refused('GET', '/assets').status == 404
