"""fyq1835 (Q518): what loosens protection asks a paired admin device for its PIN, checked by
Core inside the command. This computer is never asked, and tightening never is."""
import pytest

from archeus.core import engine, ports, runtime
from archeus.api import auth
from archeus.core.application import commands, resources
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.harnesses.sessions import FakeSessions
from archeus.infra.db import rows
from v1.judge.http import TempCore, request

TUNNEL = 'pc.tailnet.ts.net'
PIN, WRONG = '482913', '111111'
ALL = list(auth.SCOPES)

@pytest.fixture
def tc(archeus_home, clock):
    modes = [{'id': m, 'name': m, 'meaning': m, 'not_for': []}
             for m in ('account', 'default', 'plan', 'acceptEdits', 'auto')]
    core = TempCore(archeus_home, launch_clock=clock, remote_hosts=(TUNNEL,), ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN),
        sessions=[FakeSessions('fake', modes=modes)])).start()
    yield core
    core.stop()


def _me(tc):
    return Ref('user_device', tc.core.local['principal_id'])


def _key(**kw):
    return dict(kw, idempotency_key=ids.new_ulid())


def _code(tc, scopes=ALL):
    r = tc.http('POST', '/v1/devices/pair/start', body={'scopes': list(scopes)})
    assert r.status == 200, r.body
    return r.json()['code']


def _redeem(tc, code, **extra):
    return request(tc.base_url, 'POST', '/v1/devices/pair/redeem',
                   body=dict({'code': code, 'platform': 'web'}, **extra))


def _paired(tc, scopes=ALL, pin=PIN):
    r = _redeem(tc, _code(tc, scopes), pin=pin)
    assert r.status == 200, r.body
    return r.json()['token']


def _without_pin(tc):
    """A device paired as admin before this card: registered without a PIN."""
    token = auth.new_token()
    tc.core.db.writer.execute(commands.register_device, {
        'actor': tc.core.system, 'name': 'old', 'platform': 'web',
        'token_hash': auth.token_hash(token), 'scopes': ALL, 'origin': 'paired',
        'expires_at': auth.iso_in(3600)}, timeout=30)
    return token


def _phone(tc, token, path, body):
    return request(tc.base_url, 'POST', path, token=token, body=body, headers={'Host': TUNNEL})


def _ok(r):
    assert r.status == 200, r.body
    return r.json()


def _local(tc, path, **body):
    return _ok(tc.http('POST', path, body=_key(**body)))


def _count(tc, cls):
    with tc.core.db.read() as conn:
        return len(rows.where(conn, cls))


def _get(tc, cls, i):
    with tc.core.db.read() as conn:
        return rows.get(conn, cls, i).entity


def _state(tc):
    """Everything an asking action could have written. A mission runs on under the test, so
    only the two fields these commands set."""
    out = []
    with tc.core.db.read() as conn:
        for cls in (entities.PolicyRule, entities.User, entities.Automation,
                    entities.ResourcePolicy, entities.Project):
            out += sorted(repr(r.entity) for r in rows.where(conn, cls))
        out += sorted(repr((r.entity.id, r.entity.autonomy_profile, r.entity.resource_preferences))
                      for r in rows.where(conn, entities.Mission))
    return out


RULE = {'scope_level': 'USER', 'action_class': 'write_repo', 'decision': 'ALLOW'}
AUTOMATION = {'name': 'n', 'trigger': {'kind': 'event', 'type': 'mission.created'},
              'template': {'title': 't', 'objective': 'o'}}


def _account(tc):
    return tc.core.db.writer.execute(resources.register_account, {
        'actor': _me(tc), 'harness_id': 'fake', 'label': ids.new_ulid(),
        'auth_kind': 'api_key', 'home_ref': None}, timeout=30)['id']


def _project(tc, tmp_path):
    (tmp_path / 'repo' / '.git').mkdir(parents=True)
    return _local(tc, '/v1/projects', name='p', root_paths=[str(tmp_path / 'repo')])['project']


def _mission(tc):
    return _local(tc, '/v1/missions', title='m', objective='o')['id']


# Each case: prepare from this computer, answer (path, body) of the asking form.

def _rule_create(tc, tmp_path):
    return '/v1/policies/rules', dict(RULE)


def _rule_retire(tc, tmp_path):
    rule = _local(tc, '/v1/policies/rules', **RULE)['id']
    return '/v1/policies/rules/%s/retire' % rule, {}


def _profile_user(tc, tmp_path):
    return '/v1/policies/profile', {'scope': 'user', 'profile': 'autonomous'}


def _profile_mission(tc, tmp_path):
    return '/v1/policies/profile', {'scope': 'mission', 'mission_id': _mission(tc),
                                    'profile': 'autonomous'}


def _profile_mission_back_to_default(tc, tmp_path):
    m = _mission(tc)
    _local(tc, '/v1/policies/profile', scope='mission', mission_id=m, profile='careful')
    return '/v1/policies/profile', {'scope': 'mission', 'mission_id': m, 'profile': None}


def _automation_create(tc, tmp_path):
    return '/v1/automations', dict(AUTOMATION)


def _automation_enable(tc, tmp_path):
    a = _local(tc, '/v1/automations', **AUTOMATION)['id']
    return '/v1/automations/%s/state' % a, {'action': 'enable'}


def _policy(before, after):
    def make(tc, tmp_path):
        a = _account(tc)
        if before:
            _local(tc, '/v1/resource-policies/%s' % a, **before)
        return '/v1/resource-policies/%s' % a, dict(after)
    return make


def _resources(before, after):
    def make(tc, tmp_path):
        m = _mission(tc)
        if before:
            _local(tc, '/v1/missions/%s/resources' % m, **before)
        return '/v1/missions/%s/resources' % m, dict(after)
    return make


def _defaults(before, after):
    def make(tc, tmp_path):
        p = _project(tc, tmp_path)
        version = p['version']
        if before:
            version = _local(tc, '/v1/projects/%s/defaults' % p['id'], expected_version=version,
                             session_defaults=before)['version']
        return '/v1/projects/%s/defaults' % p['id'], {'expected_version': version,
                                                      'session_defaults': after}
    return make


def _mode(mode):
    return {'harness_id': 'fake', 'permission_mode': mode}


def _prefs(before, after):
    """A project's resource preferences: *before* and *after* take an account id, *seed*-ed
    with its consumption class."""
    def make(tc, tmp_path, seed='explicit_only'):
        p, a = _project(tc, tmp_path), _account(tc)
        _local(tc, '/v1/resource-policies/%s' % a, consumption=seed)
        path, version = '/v1/projects/%s/defaults' % p['id'], p['version']
        if before:
            version = _local(tc, path, expected_version=version,
                             resource_preferences=before(a))['version']
        return path, {'expected_version': version, 'resource_preferences': after(a)}
    return make


def _forbidden_account(tc, tmp_path):
    a, m = _account(tc), _mission(tc)
    path = '/v1/missions/%s/resources' % m
    _local(tc, path, forbidden_accounts=[a])
    return path, {}


P, P2 = ids.new_id('project'), ids.new_id('project')
ASKS = {
    'project allow widened': _policy({'project_allow': [P]}, {'project_allow': [P, P2]}),
    'forbidden account removed': _forbidden_account,
    'project pref forbidden account removed': _prefs(lambda a: {'forbidden_accounts': [a]},
                                                     lambda a: {}),
    'project pref forbidden harness removed': _prefs(
        lambda a: {'forbidden_harnesses': ['fake']}, lambda a: {}),
    'project pref ceiling restored': _prefs(lambda a: {'max_cost_band': 'low'}, lambda a: {}),
    'project pref names a protected account': _prefs(None,
                                                     lambda a: {'preferred_accounts': [a]}),
    'rule create': _rule_create,
    'rule retire': _rule_retire,
    'profile user': _profile_user,
    'profile mission': _profile_mission,
    'profile mission cleared': _profile_mission_back_to_default,
    'automation create': _automation_create,
    'automation enable': _automation_enable,
    'allocation': _policy(None, {'allocation_pct': 90}),
    'reserve': _policy(None, {'reserve_pct': 0}),
    'brain reserve': _policy(None, {'brain_reserve_pct': 0}),
    'fallback': _policy(None, {'fallback': 'allow'}),
    'budget raised': _policy({'budgets': {'concurrency': 1}}, {'budgets': {'concurrency': 2}}),
    'budget removed': _policy({'budgets': {'concurrency': 1}}, {'budgets': {}}),
    'consumption': _policy({'consumption': 'explicit_only'}, {'consumption': 'normal'}),
    'project allow removed': _policy({'project_allow': [P]}, {'project_allow': []}),
    'project deny removed': _policy({'project_deny': [P]}, {'project_deny': []}),
    'cost ceiling': _resources(None, {'max_cost_band': 'high'}),
    'cost ceiling removed': _resources({'max_cost_band': 'low'}, {}),
    'parallel': _resources(None, {'max_parallel': 5}),
    'parallel removed': _resources({'max_parallel': 1}, {}),
    'forbidden harness removed': _resources({'forbidden_harnesses': ['fake']}, {}),
    'mode set': _defaults(None, _mode('acceptEdits')),
    'asking mode dropped': _defaults(_mode('plan'), {}),
}


def _lower_retire_unused(tc, tmp_path):
    return '/v1/policies/rules/retire-unused', {'rule_ids': []}


def _lower_profile(tc, tmp_path):
    return '/v1/policies/profile', {'scope': 'user', 'profile': 'careful'}


def _same_profile(tc, tmp_path):
    return '/v1/policies/profile', {'scope': 'user', 'profile': 'standard'}


def _automation_off(action):
    def make(tc, tmp_path):
        a = _local(tc, '/v1/automations', **AUTOMATION)['id']
        _local(tc, '/v1/automations/%s/state' % a, action='enable')
        return '/v1/automations/%s/state' % a, {'action': action}
    return make


QUIET = {
    'project pref tightened': _prefs(None, lambda a: {'max_cost_band': 'low',
                                                      'forbidden_accounts': [a]}),    'retire unused': _lower_retire_unused,
    'profile lowered': _lower_profile,
    'profile unchanged': _same_profile,
    'automation disable': _automation_off('disable'),
    'automation archive': _automation_off('archive'),
    'allocation lowered': _policy(None, {'allocation_pct': 50, 'priority': 2}),
    'reserve raised': _policy(None, {'reserve_pct': 20, 'brain_reserve_pct': 20,
                                     'fallback': 'deny', 'consumption': 'last_resort'}),
    'budget added': _policy(None, {'budgets': {'concurrency': 1}}),
    'projects narrowed': _policy(None, {'project_allow': [P], 'project_deny': [P]}),
    'ceiling lowered': _resources({'max_cost_band': 'high', 'max_parallel': 8},
                                  {'max_cost_band': 'low', 'max_parallel': 2}),
    'forbidding': _resources(None, {'forbidden_harnesses': ['fake'], 'session_policy': 'new'}),
    'asking mode': _defaults(None, _mode('plan')),
    'account mode': _defaults(None, {'harness_id': 'fake'}),
}


@pytest.mark.parametrize('name', sorted(ASKS))
def test_it_asks_the_pin(tc, tmp_path, name):
    phone = _paired(tc)
    path, body = ASKS[name](tc, tmp_path)
    before = _state(tc)
    for proof in (None, WRONG):
        r = _phone(tc, phone, path, _key(**body, **({'step_up': proof} if proof else {})))
        assert (r.status, r.json()['error']) == (422, 'guard_failed'), (proof, r.body)
        assert 'step-up' in r.json()['detail']['reason'], r.body
        assert _state(tc) == before, 'nothing is written'
    _ok(_phone(tc, phone, path, _key(**body, step_up=PIN)))
    assert _state(tc) != before


@pytest.mark.parametrize('name', sorted(ASKS))
def test_this_computer_is_not_asked(tc, tmp_path, name):
    path, body = ASKS[name](tc, tmp_path)
    _local(tc, path, **body)


@pytest.mark.parametrize('name', sorted(QUIET))
def test_tightening_asks_nothing(tc, tmp_path, name):
    phone = _paired(tc)
    path, body = QUIET[name](tc, tmp_path)
    _ok(_phone(tc, phone, path, _key(**body)))


def test_every_policy_field_is_judged():
    """A new field has to choose: does raising it ask?"""
    judged = {'allocation_pct', 'reserve_pct', 'brain_reserve_pct', 'fallback', 'budgets',
              'project_allow', 'project_deny', 'consumption'}
    assert set(resources.POLICY_FIELDS) == judged | {'priority'}   # an order, not a limit


@pytest.mark.parametrize('key', ['max_tokens', 'max_cost_usd'])
def test_saving_other_preferences_keeps_a_stored_spend_cap(tc, key):
    """The route sends no spend cap: saving the rest must not lift one, so it asks nothing."""
    phone, m = _paired(tc), _mission(tc)
    tc.core.db.writer.execute(resources.set_mission_resources, {
        'actor': _me(tc), 'mission_id': m, 'preferences': {key: 5}}, timeout=30)
    _ok(_phone(tc, phone, '/v1/missions/%s/resources' % m, _key(session_policy='new')))
    kept = _get(tc, entities.Mission, m).resource_preferences
    assert (kept[key], kept['session_policy']) == (5, 'new')


def test_naming_a_protected_account_asks(tc):
    phone, a, m = _paired(tc), _account(tc), _mission(tc)
    _local(tc, '/v1/resource-policies/%s' % a, consumption='explicit_only')
    path = '/v1/missions/%s/resources' % m
    r = _phone(tc, phone, path, _key(preferred_accounts=[a]))
    assert r.status == 422, r.body
    _ok(_phone(tc, phone, path, _key(preferred_accounts=[a], step_up=PIN)))
    _ok(_phone(tc, phone, path, _key(preferred_accounts=[a])))          # already named: no raise


def test_five_wrong_pins_lock(tc):
    phone = _paired(tc)
    for _ in range(auth.StepUpFailures.LIMIT):
        r = _phone(tc, phone, '/v1/policies/rules', _key(**RULE, step_up=WRONG))
        assert r.status == 422, r.body
    r = _phone(tc, phone, '/v1/policies/rules', _key(**RULE, step_up=PIN))
    assert (r.status, r.json()['error']) == (429, 'step_up_locked'), r.body
    # tightening still works for a locked device: it sends no PIN
    _ok(_phone(tc, phone, '/v1/policies/profile', _key(scope='user', profile='careful')))


def test_a_replay_is_not_asked_again_and_never_ran_without_the_proof(tc):
    phone, body = _paired(tc), _key(**RULE)
    assert _phone(tc, phone, '/v1/policies/rules', body).status == 422
    assert _count(tc, entities.PolicyRule) == 0
    first = _ok(_phone(tc, phone, '/v1/policies/rules', dict(body, step_up=PIN)))
    assert _ok(_phone(tc, phone, '/v1/policies/rules', body)) == first
    assert _count(tc, entities.PolicyRule) == 1


def test_the_pin_reaches_no_row_of_the_database(tc):
    phone = _paired(tc, pin='90817263')
    _ok(_phone(tc, phone, '/v1/policies/rules', _key(**RULE, step_up='90817263')))
    with tc.core.db.read() as conn:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for t in tables:
            assert '90817263' not in repr([tuple(r) for r in conn.execute(
                'SELECT * FROM "%s"' % t)]), t


def test_an_admin_paired_without_a_pin_is_told_the_way_out(tc):
    old = _without_pin(tc)
    for proof in [None] + [WRONG] * (auth.StepUpFailures.LIMIT + 1):
        r = _phone(tc, old, '/v1/policies/rules',
                   _key(**RULE, **({'step_up': proof} if proof else {})))
        assert r.status == 422, r.body
        why = r.json()['detail']['reason']
        assert 'pair it again with a PIN' in why and 'step-up' not in why, why
    assert _count(tc, entities.PolicyRule) == 0
    _ok(_phone(tc, old, '/v1/policies/profile', _key(scope='user', profile='careful')))


def test_pairing_as_admin_needs_a_pin_and_the_code_survives_the_refusal(tc):
    code = _code(tc)
    r = _redeem(tc, code)
    assert (r.status, r.json()['error']) == (400, 'invalid_request'), r.body
    assert r.json()['detail']['field'] == 'pin'
    assert 'admin' in r.json()['detail']['why']
    assert len(tc.http('GET', '/v1/devices').json()['devices']) == 1
    got = _ok(_redeem(tc, code, pin=PIN))
    assert got['scopes'] == ALL
    assert _redeem(tc, code, pin=PIN).status == 401      # still single use


def test_a_device_without_admin_still_needs_no_pin(tc):
    _ok(_redeem(tc, _code(tc, auth.PAIR_SCOPES)))


@pytest.mark.parametrize('key', ['max_tokens', 'max_cost_usd'])
def test_a_raised_spend_cap_loosens(key):
    """No route sends a spend cap, so the rule is asked directly."""
    assert resources._resources_loosen(None, {key: 5}, {key: 9})
    assert not resources._resources_loosen(None, {key: 9}, {key: 5})


def test_a_later_mission_takes_nothing_looser_without_the_pin(tc, tmp_path):
    phone = _paired(tc)
    path, body = _prefs(lambda a: {'max_cost_band': 'low'}, lambda a: {})(tc, tmp_path)
    project = path.split('/')[3]
    assert _phone(tc, phone, path, _key(**body)).status == 422
    m = _local(tc, '/v1/missions', title='m', objective='o', project_id=project)['id']
    assert _get(tc, entities.Mission, m).resource_preferences['max_cost_band'] == 'low'


def test_a_wrong_pin_is_said_to_be_wrong(tc):
    phone = _paired(tc)
    said = [_phone(tc, phone, '/v1/policies/rules', _key(**RULE, **extra)).json()['detail']['reason']
            for extra in ({}, {'step_up': WRONG})]
    assert said[0] == 'this needs this device\u2019s PIN (step-up)', said
    assert said[1].startswith('that PIN was not accepted (step-up)'), said


def test_a_locked_pin_says_for_how_long(tc):
    phone = _paired(tc)
    for _ in range(auth.StepUpFailures.LIMIT):
        _phone(tc, phone, '/v1/policies/rules', _key(**RULE, step_up=WRONG))
    r = _phone(tc, phone, '/v1/policies/rules', _key(**RULE, step_up=PIN))
    assert r.status == 429, r.body
    assert 0 < r.json()['detail']['retry_after_s'] <= auth.StepUpFailures.WAIT_S, r.body


def test_the_pairing_breaker_is_read_under_its_lock():
    codes = auth.PairingCodes()

    class Watched(dict):
        def get(self, *a):
            assert codes._lock.locked(), 'read outside the lock'
            return dict.get(self, *a)
    codes._locked = Watched()
    assert codes.redeem('nothing') is None
