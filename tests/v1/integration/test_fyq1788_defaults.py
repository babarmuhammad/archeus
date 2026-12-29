"""Inventory row 50 (ADR-0041 section 4): a project's own defaults. Every creator of a
mission takes the project's resource preferences; New session takes its session defaults.
Fake harnesses only; every account and folder is made here."""
import subprocess

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.application import commands, resources, world
from archeus.core.application.conversation import post_message
from archeus.core.domain import entities, ids
from archeus.core.world import inspection
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.sessions import FakeSessions
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal

from v1.integration.test_automation import Rig
from v1.integration.test_execution_http import _observe_token, _post
from v1.integration.test_intent import WORK, brain, make  # noqa: F401 (fixture)


def _project(rg, tmp_path, name='one'):
    root = tmp_path / name
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    return rg.run(world.create_project, name=name, root_paths=[str(root)],
        walked=inspection.search([str(root)]))['project']['id']


def _account(run, label, harness='claude_code', **kw):
    return run(resources.register_account, harness_id=harness, label=label, auth_kind='api_key',
               home_ref='/logins/' + label, **kw)['id']


def _default(run, pid, version=1, **kw):
    return run(world.set_project_defaults, project_id=pid, expected_version=version, **kw)


def _prefs(missions, mid):
    (m,) = [x for x in missions if x.id == mid]
    return m.resource_preferences


def _expected(acc):
    return {'forbidden_accounts': [acc], 'max_cost_band': 'low',
            'from_project': [{'key': 'forbidden_accounts', 'id': acc},
                             {'key': 'max_cost_band', 'id': 'low'}]}


@pytest.fixture
def rig(archeus_home):
    r = Rig()
    r.run = lambda command, **kw: r.do(command, actor=r.admin, **kw)
    yield r
    r.close()


def test_a_mission_from_the_api_and_from_an_automation_takes_the_defaults(rig, tmp_path):
    pid = _project(rig, tmp_path)
    acc = _account(rig.run, 'A')
    before = rig.seed(project_id=pid)
    _default(rig.run, pid, resource_preferences={'forbidden_accounts': [acc],
                                                 'max_cost_band': 'low'})
    rig.automation(project_id=pid)
    after = rig.seed(project_id=pid)
    rig.pump()
    (auto,) = [m for m in rig.made() if m.title.endswith(after)]
    all_ = rig.all(entities.Mission)
    assert _prefs(all_, after) == _expected(acc)
    assert auto.resource_preferences == _expected(acc)
    assert _prefs(all_, before) is None                       # an existing mission is not touched
    loose = rig.seed()
    assert _prefs(rig.all(entities.Mission), loose) is None   # no project, no defaults


def test_a_missions_own_command_wins_and_a_later_change_does_not_reach_it(rig, tmp_path):
    pid = _project(rig, tmp_path)
    a, b = _account(rig.run, 'A'), _account(rig.run, 'B')
    _default(rig.run, pid, resource_preferences={'forbidden_accounts': [a]})
    mid = rig.seed(project_id=pid)
    rig.run(resources.set_mission_resources, mission_id=mid, preferences={'preferred_accounts': [a]})
    own = _prefs(rig.all(entities.Mission), mid)
    assert own['preferred_accounts'] == [a] and 'forbidden_accounts' not in own
    assert 'from_project' not in own
    other = rig.seed(project_id=pid)
    _default(rig.run, pid, version=2, resource_preferences={'forbidden_accounts': [b]})
    assert _prefs(rig.all(entities.Mission), other)['forbidden_accounts'] == [a]
    third = rig.seed(project_id=pid)
    assert _prefs(rig.all(entities.Mission), third)['forbidden_accounts'] == [b]


def test_the_cost_ceiling_may_only_be_lowered(rig, tmp_path):
    pid = _project(rig, tmp_path)
    with pytest.raises(ValueError, match='only lower'):
        _default(rig.run, pid, resource_preferences={'max_cost_band': 'high'})
    _default(rig.run, pid, resource_preferences={'max_cost_band': 'low'})
    m = rig.row(entities.Mission, rig.seed(project_id=pid)).entity
    assert commands.auto_approve_ceiling(m) == 'low'


def test_unknown_accounts_tools_and_keys_are_refused_at_saving(rig, tmp_path):
    pid = _project(rig, tmp_path)
    for bad in ({'preferred_accounts': [ids.new_id('account')]}, {'max_tokens': 5},
                {'directives': []}, {'forbidden_harnesses': ['nope']}, {'preferred_accounts': 'x'},
                {'max_cost_band': 'free'}):
        with pytest.raises(ValueError):
            _default(rig.run, pid, resource_preferences=bad, harnesses=('fake',))
    for bad in ({'permission_mode': 'x'}, {'model': 'm'}, {'harness_id': 'nope'}):
        with pytest.raises(ValueError):
            _default(rig.run, pid, session_defaults=bad, harnesses=('fake',))


def test_only_a_user_device_sets_them_and_a_stale_version_is_refused(rig, tmp_path):
    pid = _project(rig, tmp_path)
    with pytest.raises(PermissionError):
        rig.do(world.set_project_defaults, actor=rig.system, project_id=pid, expected_version=1,
               resource_preferences={})
    _default(rig.run, pid, resource_preferences={'max_cost_band': 'low'})
    with pytest.raises(Exception, match='version'):
        _default(rig.run, pid, resource_preferences={})
    _default(rig.run, pid, version=2, resource_preferences={})
    assert rig.row(entities.Project, pid).entity.resource_preferences is None


def test_a_forbidden_account_is_not_routed_to_and_a_disabled_one_breaks_nothing(
        archeus_home, tmp_path):
    r = Rig(real_router=True)
    try:
        r.run = lambda command, **kw: r.do(command, actor=r.admin, **kw)
        a, b = (_account(r.run, x, harness='fake', auth={'ok': True, 'detail': ''})
                for x in ('A', 'B'))
        pid = _project(r, tmp_path)
        _default(r.run, pid, resource_preferences={'forbidden_accounts': [a]}, harnesses=('fake',))
        mid = r.seed(project_id=pid)
        assert r.engine.run(mid)['state'] == 'COMPLETED'
        chosen = {d.account_id for d in r.all(entities.RouteDecision, mission_id=mid)}
        assert chosen == {b}
        r.run(resources.set_account_enabled, account_id=a, enabled=False)
        assert r.row(entities.Mission, r.seed(project_id=pid)).entity.resource_preferences[
            'forbidden_accounts'] == [a]
    finally:
        r.close()


# ── chat: /mission, the brain's new work, an idea made into work ──

def test_missions_made_in_chat_take_the_defaults_and_a_message_only_adds(make, tmp_path):  # noqa: F811
    rg = make([brain(('Add a --version flag to the CLI', dict(WORK, project='p1')),
                     ('Idea: a digest email.', {'kind': 'idea', 'title': 'Digest',
                                                'objective': 'A daily digest.', 'project': 'p1'}),
                     ('Make the digest idea a mission.', {'kind': 'new_work', 'target': 'i1'}))])
    rg.conv.harnesses = lambda: {'fake'}
    a, b, _c = [_account(rg.run, x) for x in 'ABC']      # C is left to work with
    pid = _project(rg, tmp_path)
    _default(rg.run, pid, resource_preferences={'forbidden_accounts': [a]})

    def only_new(seen):
        (m,) = [x for x in rg.all(entities.Mission) if x.id not in seen]
        assert (m.project_id, m.resource_preferences['forbidden_accounts']) == (pid, [a])
        seen.add(m.id)
        return m

    seen = set()
    rg.say('/mission Fix the header @one')
    assert only_new(seen).origin == 'conversation'
    rg.say('Add a --version flag to the CLI')
    m = only_new(seen)
    rg.say('Idea: a digest email.')
    rg.say('Make the digest idea a mission.')
    assert only_new(seen).origin == 'idea'
    # a message may add to what is forbidden; asking for a forbidden account only proposes it
    rg.say("don't use account B for %s" % m.title)
    rg.say('use account A for %s' % m.title)
    (got,) = rg.all(entities.Mission, id=m.id)
    assert got.resource_preferences['forbidden_accounts'] == [a, b]
    assert not got.resource_preferences.get('preferred_accounts')


def test_old_rows_load_with_no_defaults():
    p = entities.Project.from_dict({'id': ids.new_id('project'),
                                    'workspace_id': ids.GLOBAL_WORKSPACE, 'name': 'old'})
    assert p.resource_preferences is None and p.session_defaults is None


# ── the routes: scopes, the version, and what New session is offered ──

@pytest.fixture
def core(archeus_home):
    def harness(id):
        return FakeHarness(id=id, capabilities=('interactive', 'resume', 'headless'),
                           models=('fake-model',), efforts=('low', 'high'))
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[harness('fake_a')],
        callers=[], sessions=[FakeSessions('fake_a', models=('fake-model',),
                                           efforts=('low', 'high'))],
        terminal=JudgeTerminal(archeus_home))).start()
    yield tc
    tc.stop()


def _device_token(tc, scopes):
    code = tc.http('POST', '/v1/devices/launch/code', body={'scopes': scopes}).json()['code']
    return tc.http('POST', '/v1/devices/launch/redeem',
                   body={'code': code, 'platform': 'web'}).json()['token']


def test_the_route_needs_admin_and_says_what_applies_now(core, tmp_path):
    root = tmp_path / 'a'
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    pid = _post(core, '/v1/projects', {'name': 'one', 'root_paths': [str(root)]}).json()[
        'project']['id']
    acc = _post(core, '/v1/accounts', {'harness_id': 'fake_a', 'label': 'Work',
                                       'auth_kind': 'api_key'}).json()['id']
    url = '/v1/projects/%s/defaults' % pid
    other = _post(core, '/v1/accounts', {'harness_id': 'claude_code', 'label': 'Else',
                                         'auth_kind': 'api_key'}).json()['id']
    body = {'expected_version': 1,
            'resource_preferences': {'forbidden_accounts': [acc]},
            'session_defaults': {'harness_id': 'fake_a', 'account_id': acc,
                                 'model': 'fake-model', 'effort': 'high'}}
    for token in (_observe_token(core), _device_token(core, ['observe', 'control'])):
        assert _post(core, url, body, token=token).status == 403
    for wrong in (dict(body, session_defaults={'harness_id': 'fake_a', 'model': 'other'}),
                  dict(body, resource_preferences={'max_spend': 1}),
                  {'resource_preferences': {}},
                  dict(body, session_defaults={'harness_id': 'fake_a',
                                               'account_id': ids.new_id('account')}),
                  dict(body, session_defaults={'harness_id': 'fake_a', 'account_id': other}),
                  dict(body, session_defaults={'harness_id': 'fake_a', 'model': 5}),
                  dict(body, session_defaults={'harness_id': 'fake_a', 'account_id': {}}),
                  dict(body, resource_preferences={'forbidden_accounts': [5]})):
        assert _post(core, url, wrong).status == 400, wrong
    r = _post(core, url, body)
    assert r.status == 200, r.body
    assert _post(core, url, body).status == 409                       # stale version
    got = core.http('GET', '/v1/projects/%s' % pid).json()
    assert got['session_defaults_now'] == body['session_defaults']
    assert got['defaults_notes'] == [] and got['session_notes'] == []

    assert _post(core, '/v1/accounts/%s/state' % acc, {'enabled': False}).status == 200
    got = core.http('GET', '/v1/projects/%s' % pid).json()
    assert got['defaults_notes'] == ['Account “Work” is disabled.']
    assert got['session_notes'] == ['Account “Work” is disabled, so New session uses the '
                                    'tool’s own account.']
    assert got['session_defaults_now'] == {'harness_id': 'fake_a', 'model': 'fake-model',
                                           'effort': 'high'}
    assert _post(core, url, {'expected_version': 2, 'session_defaults': {}}).status == 200
    got = core.http('GET', '/v1/projects/%s' % pid).json()
    assert got['session_defaults'] is None and got['session_defaults_now'] == {}
    assert got['resource_preferences'] == {'forbidden_accounts': [acc]}   # not sent, unchanged
    types = [e['type'] for e in core.client().events(0)]
    assert types.count('project.defaults_changed') == 2


def test_a_default_tool_that_is_gone_is_ignored_with_a_sentence(core, tmp_path):
    root = tmp_path / 'a'
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    pid = _post(core, '/v1/projects', {'name': 'one', 'root_paths': [str(root)]}).json()[
        'project']['id']
    r = _post(core, '/v1/projects/%s/defaults' % pid, {
        'expected_version': 1,
        'session_defaults': {'harness_id': 'fake_a', 'model': 'fake-model'}})
    assert r.status == 200, r.body
    core.core.sessions.adapters.pop('fake_a')
    got = core.http('GET', '/v1/projects/%s' % pid).json()
    assert got['session_defaults_now'] == {}
    assert got['session_notes'] == ['The default tool fake_a is no longer offered, so New '
                                    'session ignores the saved tool, account, model and effort.']
