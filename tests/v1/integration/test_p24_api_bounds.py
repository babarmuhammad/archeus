"""P24 review fixes on the V1 request-body boundary (archeus/api/schemas.py,
archeus/api/server.py, archeus/core/domain/shapes.py): error answers do not echo
a caller's long value, stored free text has a length cap, a home path is an absolute
path with no control characters, and rate_limit and idempotency keys are bounded."""

import pytest

from archeus.api import schemas
from archeus.api.schemas import Invalid

KEY_OK = 'k1'
LONG = 900_000


def _field(r):
    return r.json()['error'], r.json()['detail'].get('field')


def test_unknown_key_echo_is_bounded(tc):
    r = tc.http('POST', '/v1/missions', body={'title': 't', 'objective': 'o',
                                              'idempotency_key': KEY_OK, 'k' * 5000: 1})
    assert r.status == 400
    assert len(r.body) < 1000
    assert len(r.json()['detail']['field']) <= 200


def test_missing_resource_id_echo_is_bounded(tc):
    r = tc.http('GET', '/v1/missions/' + 'm' * 20_000)
    assert r.status == 404
    assert len(r.body) < 1000


@pytest.mark.parametrize('schema,body,field', [
    (schemas.DECLARE_CONSTRAINT, {'statement': 'x' * LONG, 'idempotency_key': KEY_OK},
     'statement'),
    (schemas.SUPERSEDE, {'title': 'x' * LONG, 'idempotency_key': KEY_OK}, 'title'),
    (schemas.SUPERSEDE, {'title': 't', 'text': 'x' * LONG, 'idempotency_key': KEY_OK}, 'text'),
    (schemas.FEEDBACK, {'subject': {'kind': 'knowledge_item', 'id': 'kn_x'},
                        'signal': 'positive', 'text': 'x' * LONG, 'idempotency_key': KEY_OK},
     'text'),
    (schemas.FEEDBACK, {'subject': {'kind': 'knowledge_item', 'id': 'kn_x'},
                        'signal': 'correction', 'idempotency_key': KEY_OK,
                        'promote': {'type': 'LESSON', 'title': 'x' * LONG}}, 'promote.title'),
    (schemas.FEEDBACK, {'subject': {'kind': 'knowledge_item', 'id': 'kn_x'},
                        'signal': 'correction', 'idempotency_key': KEY_OK,
                        'promote': {'type': 'LESSON', 'title': 't', 'text': 'x' * LONG}},
     'promote.text'),
    (schemas.POST_MESSAGE, {'text': 'x' * LONG, 'idempotency_key': KEY_OK}, 'text'),
])
def test_stored_free_text_is_capped(schema, body, field):
    with pytest.raises(Invalid) as e:
        schemas.validate(body, schema)
    assert e.value.field == field


@pytest.mark.parametrize('home', ['C:\\x\0y', 'C:\\' + 'a' * 5000, 'nope/rel', '', '\\rooted'])
def test_home_ref_must_be_an_absolute_path(tc, home):
    r = tc.http('POST', '/v1/accounts', body={
        'harness_id': 'claude', 'label': 'l', 'auth_kind': 'api_key', 'home_ref': home,
        'idempotency_key': KEY_OK})
    assert r.status == 400
    assert _field(r) == ('invalid_request', 'home_ref')


def test_home_ref_accepts_an_absolute_path_at_the_schema():
    for home in ('C:\\Users\\x\\.claude', '/home/x/.claude', '\\\\server\\share\\h'):
        schemas.validate({'harness_id': 'h', 'label': 'l', 'auth_kind': 'api_key',
                          'home_ref': home, 'idempotency_key': KEY_OK},
                         schemas.REGISTER_ACCOUNT)


def test_rate_limit_has_a_maximum():
    with pytest.raises(Invalid) as e:
        schemas.validate({'name': 'a', 'trigger': {}, 'template': {}, 'rate_limit': 2 ** 62,
                          'idempotency_key': KEY_OK}, schemas.CREATE_AUTOMATION)
    assert e.value.field == 'rate_limit'


def test_idempotency_key_refuses_control_characters(tc):
    r = tc.http('POST', '/v1/missions', body={'title': 't', 'objective': 'o',
                                              'idempotency_key': 'a\x00b'})
    assert r.status == 400
    assert _field(r) == ('invalid_request', 'idempotency_key')


def test_idempotency_key_control_refusal_at_the_schema():
    with pytest.raises(Invalid):
        schemas.validate({'title': 't', 'objective': 'o', 'idempotency_key': 'a\x7fb'},
                         schemas.CREATE_MISSION)
