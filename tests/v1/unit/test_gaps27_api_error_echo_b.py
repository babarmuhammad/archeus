"""T-2155 · API error echo probes (P20 probe card r47, Haiku).

server.translate() redacts secrets in the `why` text (T-2162), but no helper scrubs
an unregistered home-shaped path, so a refusal that echoes one with %r still
reaches the 400 body. Those probes stay xfail on the home half.

The probes drive the real route handler in-process, run the real application
function on a fake transaction (its two private guards are the only fakes), and
read what translate() answers. Strings are built from
fragments; no socket, no subprocess, no real home or account directory.

Grepped first: test_api_errors pins that a plain ValueError's text is the
answer (reporting only, it pins the generic path, not a secret); the
test_gaps27_api_routes_* files pin the route table and the priority schema.
ingest.read_notes (routes.py:512) is the echo the card already has, so it is
not probed here.

Probes (route -> application file:line; status: open defect = strict xfail, pass = pin):
- P1 POST /v1/policies/rules -> authorization.py:964 scope_ref %r                   open defect
- P2 POST /v1/policies/rules -> authorization.py:91 expires_at %r                   open defect
- P3 POST /v1/opt-ins -> optins.py:28 owner_id %r                                   open defect
- P4 GET /v1/missions?state= -> queries.py:127 state %r                             open defect
- P5 GET /v1/knowledge?state= -> queries.py:199 state %r                            open defect
- P6 GET /v1/knowledge?type= -> queries.py:201 type %r                              open defect
- P7 GET /v1/ideas?state= -> queries.py:407 state %r                                open defect
- P8 GET /v1/approvals?state= -> queries.py:497 state %r                            open defect
- P9 GET /v1/policy-decisions?stage= -> queries.py:517 stage %r                     open defect
- P10 GET /v1/usage?by= -> outcomes.py:158 by %r: the route refuses first with an
  Invalid that names no value, so the application echo is unreachable over HTTP.   pass (pin)

Not probed (no route in routes.py reaches the value, or the route checks first):
work.py:399-411, executions.py:724-830, knowledge.py:271 (ingest held_at, same as
routes.py:512), sessions.py:67-77, verification.py:262 (Refused is a ValueError
subclass, so the same echo applies), commands.py:461 (schema gate first).
"""

import contextlib
import json
from types import SimpleNamespace

import pytest

from archeus.api import routes, schemas, server
from archeus.core.application import authorization, optins
from archeus.core.domain.values import Ref

SECRET = 'sk-' + 'ant-' + 'probe' + 'x' * 20
HOME = 'C:/' + 'Users/' + 'probe' + 'home/.claude'
VALUES = (SECRET, HOME)
ACTOR = Ref('user_device', 'dvc_1')


class Db:
    def read(self):
        return contextlib.nullcontext(None)


@pytest.fixture(autouse=True)
def _homes(monkeypatch):
    monkeypatch.setattr(routes, '_read_homes', lambda r, conn: {})


def req(*, query=None, body=None, run=None, api_=None):
    api = api_ or SimpleNamespace(db=Db())
    return SimpleNamespace(
        api=api,
        query={k: [v] for k, v in (query or {}).items()},
        params={},
        body=body or {},
        headers={},
        peer='127.0.0.1',
        principal={'principal_id': 'usr_1', 'device_id': 'dvc_1', 'origin': 'local',
                   'scopes': ['admin']},
        run=run or (lambda fn, kw, **o: fn(None, actor=ACTOR, **kw)),
        replayed=False,
        proven=False,
    )


def answer(fn, *args):
    """(status, body text) that translate() gives the ValueError the call raises."""
    with pytest.raises(ValueError) as e:
        fn(*args)
    status, _code, detail, _headers = server.translate(e.value)
    return status, json.dumps(detail)


@pytest.fixture
def auth_guards(monkeypatch):
    monkeypatch.setattr(authorization, '_principal', lambda tx, actor, scope: None)
    monkeypatch.setattr(authorization, '_scope_exists', lambda tx, actor, level, ref: False)


def _rule(scope_level, **extra):
    body = {'scope_level': scope_level, 'action_class': 'read', 'decision': 'ALLOW'} | extra
    return req(body=body, api_=SimpleNamespace(db=Db(), authorization=authorization))


# ── P1, P2: POST /v1/policies/rules ──

@pytest.mark.xfail(strict=True, reason='archeus/core/application/authorization.py:964 '
                   '- scope_ref %r home path still echoed: no scrubber, owner Q1')
def test_p1_a_rule_scope_ref_that_names_nothing_is_not_echoed(auth_guards):
    for value in VALUES:
        status, body = answer(routes.create_rule, _rule('PROJECT', scope_ref=value))
        assert status == 400
        assert value not in body


@pytest.mark.xfail(strict=True, reason='archeus/core/application/authorization.py:91 '
                   '- expires_at %r home path still echoed: no scrubber, owner Q1')
def test_p2_a_rule_expiry_that_is_not_a_timestamp_is_not_echoed(auth_guards):
    for value in VALUES:
        status, body = answer(routes.create_rule, _rule('WORKSPACE', expires_at=value))
        assert status == 400
        assert value not in body


# ── P3: POST /v1/opt-ins ──

@pytest.mark.xfail(strict=True, reason='archeus/core/application/optins.py:28 '
                   '- owner_id %r home path still echoed: no scrubber, owner Q1')
def test_p3_an_opt_in_owner_that_is_neither_account_nor_project_is_not_echoed():
    for value in VALUES:
        body = {'owner_id': value, 'kind': 'mcp', 'name': 'probe', 'opted_in': True}
        status, text = answer(routes.set_opt_in, req(body=body))
        assert status == 400
        assert value not in text


# ── P4..P9: GET list routes whose state, type or stage is checked against an enum ──

@pytest.mark.xfail(strict=True, reason='archeus/core/application/queries.py:127 '
                   '- state %r home path still echoed: no scrubber, owner Q1 (list_missions)')
def test_p4_a_mission_state_that_is_not_a_state_is_not_echoed():
    for value in VALUES:
        status, body = answer(routes.list_missions, req(query={'state': value}))
        assert status == 400
        assert value not in body


@pytest.mark.xfail(strict=True, reason='archeus/core/application/queries.py:199 '
                   '- state %r home path still echoed: no scrubber, owner Q1 (list_knowledge)')
def test_p5_a_knowledge_state_that_is_not_a_state_is_not_echoed():
    for value in VALUES:
        status, body = answer(routes.list_knowledge, req(query={'state': value}))
        assert status == 400
        assert value not in body


@pytest.mark.xfail(strict=True, reason='archeus/core/application/queries.py:201 '
                   '- type %r home path still echoed: no scrubber, owner Q1 (list_knowledge)')
def test_p6_a_knowledge_type_that_is_not_a_type_is_not_echoed():
    for value in VALUES:
        status, body = answer(routes.list_knowledge, req(query={'type': value}))
        assert status == 400
        assert value not in body


@pytest.mark.xfail(strict=True, reason='archeus/core/application/queries.py:407 '
                   '- state %r home path still echoed: no scrubber, owner Q1 (list_ideas)')
def test_p7_an_idea_state_that_is_not_a_state_is_not_echoed():
    for value in VALUES:
        status, body = answer(routes.list_ideas, req(query={'state': value}))
        assert status == 400
        assert value not in body


@pytest.mark.xfail(strict=True, reason='archeus/core/application/queries.py:497 '
                   '- state %r home path still echoed: no scrubber, owner Q1 (list_approvals)')
def test_p8_an_approval_state_that_is_not_a_state_is_not_echoed():
    for value in VALUES:
        status, body = answer(routes.list_approvals, req(query={'state': value}))
        assert status == 400
        assert value not in body


@pytest.mark.xfail(strict=True, reason='archeus/core/application/queries.py:517 '
                   '- stage %r home path still echoed: no scrubber, owner Q1 (list_policy_decisions)')
def test_p9_a_policy_stage_that_is_not_a_stage_is_not_echoed():
    for value in VALUES:
        status, body = answer(routes.list_policy_decisions, req(query={'stage': value}))
        assert status == 400
        assert value not in body


@pytest.mark.parametrize('route, field', [
    (routes.list_missions, 'state'),
    (routes.list_knowledge, 'type'),
    (routes.list_policy_decisions, 'stage'),
])
def test_translate_redacts_a_secret_the_refusal_echoes(route, field):
    status, body = answer(route, req(query={field: SECRET}))
    assert status == 400
    assert SECRET not in body


# ── P10: the usage route checks `by` before the application does (pass pin) ──

def test_p10_a_usage_by_value_is_refused_by_the_route_without_echo():
    for value in VALUES:
        with pytest.raises(schemas.Invalid) as e:
            routes.usage_by(req(query={'by': value}))
        status, _code, detail, _headers = server.translate(e.value)
        assert status == 400
        assert value not in json.dumps(detail)
