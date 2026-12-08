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
    assert len(r.json()['detail']['field']) <= 400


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


CRIT = {'text': 'c', 'check': 'human'}


def test_request_arrays_refuse_one_item_over_their_bound():
    with pytest.raises(Invalid) as e:
        schemas.validate({'title': 't', 'objective': 'o', 'idempotency_key': KEY_OK,
                          'success_criteria': [CRIT] * 11}, schemas.CREATE_MISSION)
    assert e.value.field == 'success_criteria'
    with pytest.raises(Invalid) as e:
        schemas.validate({'name': 'n', 'root_paths': ['/r'] * 65, 'idempotency_key': KEY_OK},
                         schemas.CREATE_PROJECT)
    assert e.value.field == 'root_paths'
    with pytest.raises(Invalid) as e:
        schemas.validate({'project_allow': ['prj_x'] * (schemas.IDS_MAX + 1), 'idempotency_key': KEY_OK},
                         schemas.RESOURCE_POLICY)
    assert e.value.field == 'project_allow'
    with pytest.raises(Invalid) as e:
        schemas.validate({'tasks': [{}] * 51, 'idempotency_key': KEY_OK}, schemas.EDIT_PLAN)
    assert e.value.field == 'tasks'


def test_request_arrays_accept_exactly_their_bound():
    schemas.validate({'title': 't', 'objective': 'o', 'idempotency_key': KEY_OK,
                      'success_criteria': [CRIT] * 10}, schemas.CREATE_MISSION)
    schemas.validate({'name': 'n', 'root_paths': ['/r'] * 64, 'idempotency_key': KEY_OK},
                     schemas.CREATE_PROJECT)
    schemas.validate({'project_allow': ['prj_x'] * schemas.IDS_MAX, 'idempotency_key': KEY_OK},
                     schemas.RESOURCE_POLICY)


@pytest.mark.parametrize('schema,body,field', [
    (schemas.CONSOLIDATE, {'project_id': 'prj\x00', 'idempotency_key': KEY_OK}, 'project_id'),
    (schemas.CONSOLIDATE, {'project_id': 'p' * 129, 'idempotency_key': KEY_OK}, 'project_id'),
    (schemas.CREATE_SESSION, {'account_id': 'a\x7f', 'harness_id': 'claude', 'cwd': '/x',
                              'idempotency_key': KEY_OK}, 'account_id'),
    (schemas.CREATE_RULE, {'supersedes_rule_id': 'r' * 129, 'scope_level': 'project',
                           'action_class': 'x', 'decision': 'ALLOW', 'idempotency_key': KEY_OK},
     'supersedes_rule_id'),
    (schemas.FEEDBACK, {'subject': {'kind': 'knowledge_item', 'id': 'kn\x00'},
                        'signal': 'positive', 'idempotency_key': KEY_OK}, 'subject.id'),
    (schemas.POST_MESSAGE, {'in_reply_to': 'm\x00', 'text': 't', 'idempotency_key': KEY_OK},
     'in_reply_to'),
    (schemas.POST_MESSAGE, {'decision': {'approval_id': 'a\x00', 'action_hash': 'h'},
                            'text': 't', 'idempotency_key': KEY_OK}, 'decision.approval_id'),
    (schemas.RESOURCE_POLICY, {'project_allow': ['p\x00'], 'idempotency_key': KEY_OK},
     'project_allow[0]'),
    (schemas.REGISTER_ACCOUNT, {'harness_id': 'h' * 129, 'label': 'l', 'auth_kind': 'api_key',
                                'idempotency_key': KEY_OK}, 'harness_id'),
    (schemas.RESUME_SESSION, {'request_id': 'r\x00', 'idempotency_key': KEY_OK}, 'request_id'),
    (schemas.SET_OPT_IN, {'owner_id': 'o' * 129, 'kind': schemas.SET_OPT_IN['properties']['kind']
                          ['enum'][0], 'name': 'n', 'opted_in': True, 'idempotency_key': KEY_OK},
     'owner_id'),
    (schemas.SIMULATE, {'task_id': 't\x00', 'action': {}}, 'task_id'),
])
def test_id_fields_refuse_control_characters_and_long_ids(schema, body, field):
    with pytest.raises(Invalid) as e:
        schemas.validate(body, schema)
    assert e.value.field == field


def test_trigger_without_a_type_names_the_missing_type():
    from archeus.core.automation import matcher
    from archeus.core.domain import events as ev
    with pytest.raises(matcher.Invalid, match='needs a type'):
        matcher.validate_trigger({}, ev.REGISTRY)


def test_consolidate_max_items_is_capped_at_the_domain_limit():
    from archeus.core.application.knowledge import CONSOLIDATE_MAX
    body = {'project_id': 'prj_x', 'idempotency_key': KEY_OK}
    schemas.validate(dict(body, max_items=CONSOLIDATE_MAX), schemas.CONSOLIDATE)
    with pytest.raises(Invalid) as e:
        schemas.validate(dict(body, max_items=CONSOLIDATE_MAX + 1), schemas.CONSOLIDATE)
    assert e.value.field == 'max_items'


def test_review_requirement_items_keep_their_title_length_cap():
    from archeus.core.domain import entities
    body = {'verdict': 'accept', 'idempotency_key': KEY_OK}
    schemas.validate(dict(body, requirements_met=['r' * entities.Mission._MAX_LEN['title']]),
                     schemas.USER_REVIEW)
    with pytest.raises(Invalid) as e:
        schemas.validate(dict(body, requirements_met=['r' * 1000]), schemas.USER_REVIEW)
    assert e.value.field == 'requirements_met[0]'


@pytest.mark.xfail(strict=True, reason='OWNER: USER_REVIEW requirement lists have no item '
                   'count cap in the domain (entities.Review._check). Recommend 50 '
                   '(planning MAX_TASKS); then this pin becomes a refusal test.')
def test_review_requirement_lists_refuse_more_than_their_cap():
    with pytest.raises(Invalid) as e:
        schemas.validate({'verdict': 'accept', 'idempotency_key': KEY_OK,
                          'requirements_met': ['r'] * 51}, schemas.USER_REVIEW)
    assert e.value.field == 'requirements_met'


@pytest.mark.xfail(strict=True, reason='OWNER: SIMULATE.extra_rules has no item count cap '
                   'in the domain (authorization.context). Recommend 50 (planning MAX_TASKS); '
                   'then this pin becomes a refusal test.')
def test_simulate_extra_rules_refuse_more_than_their_cap():
    with pytest.raises(Invalid) as e:
        schemas.validate({'action': {}, 'idempotency_key': KEY_OK,
                          'extra_rules': [{}] * 51}, schemas.SIMULATE)
    assert e.value.field == 'extra_rules'
