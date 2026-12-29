"""How a session asks for permission: what Core offers, what it refuses, and what the tool is
started with. The terminal only records: no program runs."""
import json
import subprocess

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.application import sessions as app_sessions
from archeus.core.domain import entities
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.harnesses import sessions as SA
from archeus.harnesses import sources
from archeus.harnesses.fake import FakeHarness
from claude_sessions import config, launch, models, paths
from v1.judge.http import TUNNEL, HttpClient, TempCore
from v1.judge.support import JudgeTerminal

ROSTER = [{'id': 'claude-%s' % v, 'family': f, 'label': v, 'efforts': ['low', 'high', 'xhigh']}
          for f, v in (('fable', 'fable-5'), ('opus', 'opus-5'), ('sonnet', 'sonnet-5'),
                       ('haiku', 'haiku-4-5'))]
MODES = ['account', 'default', 'plan', 'acceptEdits', 'auto']


def _flag(argv):
    assert 'bypassPermissions' not in argv and 'dontAsk' not in argv
    return argv[argv.index('--permission-mode') + 1] if '--permission-mode' in argv else None


class X:
    def __init__(self, tc, work, cfg):
        self.tc, self.work, self.cfg, self.n = tc, work, cfg, 0

    def key(self):
        self.n += 1
        return 'k%d' % self.n

    def post(self, path, body, who=None):
        body = dict(body, idempotency_key=self.key())
        return who._http('POST', path, body) if who else self.tc.http('POST', path, body=body)

    def start(self, who=None, harness='claude_code', **kw):
        return self.post('/v1/sessions', dict(harness_id=harness, cwd=str(self.work), launch=True,
                                              project_id=self.project, **kw), who)

    def resume(self, sid, who=None, **kw):
        self.opened(sid)
        return self.post('/v1/sessions/%s/resume' % sid,
                         dict(request_id=self.key(), **kw), who)

    def handoff(self, sid, who=None, **kw):
        self.opened(sid)
        return self.post('/v1/sessions/%s/handoff' % sid,
                         dict(request_id=self.key(), **{'harness_id': 'claude_code', **kw}), who)

    def opened(self, sid):
        """The conversation the tool would have written by now."""
        s = self.tc.http('GET', '/v1/sessions/%s' % sid).json()
        d = self.cfg / 'projects' / paths.encode_component(s['cwd'])
        d.mkdir(parents=True, exist_ok=True)
        (d / ('%s.jsonl' % s['provider_session_ref'])).write_text(json.dumps(
            {'type': 'user', 'message': {'role': 'user', 'content': 'trim the sails'}}) + '\n')

    def argv(self):
        return self.tc.terminal.launches()[-1]['argv']

    def count(self):
        return len(self.tc.terminal.launches())

    def hold(self, sid, mode):
        """A record holding a value no command would have written."""
        def command(tx):
            me = self.tc.core.system
            tx.update(entities.Session, sid, {'permission_mode': mode}, actor=me)
            app_sessions._event(tx, 'session.observed', tx.get(entities.Session, sid).entity, me, {})
        self.tc.core.db.writer.execute(command, {})


@pytest.fixture
def x(archeus_home, tmp_path, monkeypatch):
    cfg = tmp_path / 'claude-home'
    cfg.mkdir()
    monkeypatch.setattr(sources, 'MANAGED', str(tmp_path / 'no-managed.json'))
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(models, 'roster', lambda *a, **k: [dict(r) for r in ROSTER])
    monkeypatch.setattr(SA.ClaudeCodeSessions, '_home', lambda self, home: home or str(cfg))
    harnesses = [FakeHarness(id=i, capabilities=('interactive', 'resume', 'headless'),
                             models=('haiku', 'sonnet', 'claude-sonnet-5', 'claude-opus-5'),
                             efforts=('low', 'high', 'xhigh')) for i in ('claude_code', 'fake')]
    tc = TempCore(archeus_home, remote_hosts=(TUNNEL,), ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=harnesses, callers=[],
        sessions=[SA.ClaudeCodeSessions(), SA.FakeSessions('fake')],
        terminal=JudgeTerminal(archeus_home))).start()
    tc.terminal = tc.kw['ports'].terminal
    work = tmp_path / 'work'
    subprocess.run(['git', 'init', '-q', str(work)], check=True)
    x = X(tc, work, cfg)
    r = x.post('/v1/projects', {'name': 'one', 'root_paths': [str(work)]})
    assert r.status == 200, r.body
    x.project = r.json()['project']['id']
    yield x
    tc.stop()


@pytest.fixture
def phone(x):
    return HttpClient(x.tc.base_url, x.tc.token)._pair('phone', ['observe', 'control'])


def _tool(x, hid):
    return next(h for h in x.tc.http('GET', '/v1/harnesses').json()['harnesses'] if h['id'] == hid)


def test_core_offers_the_modes_and_the_presets_with_the_tool(x):
    h = _tool(x, 'claude_code')
    assert [m['id'] for m in h['permission_modes']] == MODES
    assert all(m['name'] and m['meaning'] for m in h['permission_modes'])
    auto = h['permission_modes'][-1]
    # `haiku` is the newest Haiku, which auto mode does not work with
    assert auto['not_for'] == ['haiku']
    assert [(p['name'], p['model'], p['effort']) for p in h['presets']] == [
        ('Recommended', 'claude-sonnet-5', 'high'), ('Cheap & fast', 'claude-sonnet-5', 'low'),
        ('Deep reasoning', 'claude-opus-5', 'xhigh')]          # fable-5 is not offered here
    assert all(set(p) == {'name', 'meaning', 'model', 'effort'} for p in h['presets'])
    other = _tool(x, 'fake')
    assert other['permission_modes'] == [] and other['presets'] == []


@pytest.mark.parametrize('mode,flag', [(None, None), ('account', None), ('default', 'default'),
                                       ('plan', 'plan'), ('acceptEdits', 'acceptEdits'),
                                       ('auto', 'auto')])
def test_the_tool_is_started_with_the_mode(x, mode, flag):
    r = x.start(permission_mode=mode)
    assert r.status == 200 and r.json()['launch']['launched'], r.body
    assert _flag(x.argv()) == flag
    s = x.tc.http('GET', '/v1/sessions/%s' % r.json()['id']).json()
    assert s.get('permission_mode') == (None if mode == 'account' else mode)


@pytest.mark.parametrize('mode', ['bypassPermissions', 'dontAsk', 'sudo'])
def test_a_mode_that_is_not_offered_starts_nothing(x, mode):
    why = ('does not offer permission mode' if mode == 'sudo' else 'permission checks')
    r = x.start(permission_mode=mode)
    assert r.status == 400 and why in r.body.decode(), r.body
    sid = x.start().json()['id']
    for got in (x.resume(sid, permission_mode=mode), x.handoff(sid, permission_mode=mode),
                x.post('/v1/projects/%s/defaults' % x.project, {
                    'expected_version': 1, 'session_defaults': {
                        'harness_id': 'claude_code', 'permission_mode': mode}})):
        assert got.status == 400 and why in got.body.decode(), got.body
    assert x.count() == 1
    assert len(x.tc.http('GET', '/v1/sessions').json()['sessions']) == 1


def test_a_tool_without_modes_refuses_one(x):
    r = x.start(harness='fake', permission_mode='plan')
    assert r.status == 400 and 'does not offer permission mode' in r.body.decode(), r.body
    assert x.count() == 0


@pytest.mark.parametrize('mode', ['bypassPermissions', 'dontAsk'])
def test_a_record_that_holds_one_starts_nothing(x, mode):
    sid = x.start().json()['id']
    x.hold(sid, mode)
    r = x.resume(sid)
    assert r.status == 400 and x.count() == 1, r.body
    with pytest.raises(RuntimeError):
        SA.ClaudeCodeSessions().launch_argv(SA.SessionSpec(
            session_id='s', cwd=str(x.work), permission_mode=mode))
    assert x.resume(sid, permission_mode='plan').status == 200 and _flag(x.argv()) == 'plan'


def test_auto_with_a_model_it_does_not_work_with_is_said_before_the_start(x):
    r = x.start(permission_mode='auto', model='haiku')
    assert r.status == 400 and 'auto' in r.body.decode() and 'haiku' in r.body.decode(), r.body
    assert x.count() == 0 and x.tc.http('GET', '/v1/sessions').json()['sessions'] == []
    sid = x.start(permission_mode='auto').json()['id']
    for got in (x.resume(sid, model='haiku'), x.handoff(sid, model='haiku')):
        assert got.status == 400, got.body
    assert x.count() == 1


def test_resume_keeps_the_mode_unless_another_is_picked(x):
    sid = x.start(permission_mode='plan').json()['id']
    for picked, flag in ((None, 'plan'), ('acceptEdits', 'acceptEdits'), (None, 'acceptEdits'),
                         ('account', None), (None, None)):
        r = x.resume(sid, permission_mode=picked, deliver_brief=True)
        assert r.status == 200 and r.json()['launch']['launched'], r.body
        assert _flag(x.argv()) == flag, picked


def test_a_hand_off_takes_a_picked_mode_else_the_sources_on_the_same_tool(x):
    sid = x.start(permission_mode='plan').json()['id']
    for kw, flag in (({}, 'plan'), ({'permission_mode': 'auto'}, 'auto'),
                     ({'permission_mode': 'account'}, None)):
        r = x.handoff(sid, **kw)
        assert r.status == 200 and r.json()['launch']['launched'], r.body
        assert _flag(x.argv()) == flag
    r = x.handoff(sid, harness_id='fake')
    assert r.status == 200 and r.json().get('permission_mode') is None, r.body


@pytest.mark.parametrize('mode', ['acceptEdits', 'auto'])
def test_a_remote_device_may_start_with_a_looser_mode_as_no_text_is_sent(x, phone, mode):
    r = x.start(phone, permission_mode=mode)
    assert r.status == 200 and r.json()['launch']['launched'], r.body
    assert _flag(x.argv()) == mode
    assert not any('read ' in a for a in x.argv())


@pytest.mark.parametrize('mode', ['acceptEdits', 'auto'])
def test_a_remote_device_may_not_send_a_brief_to_a_looser_mode(x, phone, mode):
    sid = x.start(permission_mode='plan').json()['id']
    loose = x.start(permission_mode=mode).json()['id']
    for got in (x.resume(sid, phone, permission_mode=mode, deliver_brief=True),
                x.resume(loose, phone, deliver_brief=True),
                x.handoff(sid, phone, permission_mode=mode), x.handoff(loose, phone)):
        assert got.status == 403 and 'this computer' in got.body.decode(), got.body
    assert x.count() == 2
    # without a brief nothing is there to act on
    assert x.resume(loose, phone).status == 200 and _flag(x.argv()) == mode
    assert not any('read ' in a for a in x.argv())
    # a mode that asks first is allowed, with the brief
    r = x.resume(loose, phone, permission_mode='default', deliver_brief=True)
    assert r.status == 200 and _flag(x.argv()) == 'default', r.body
    assert any('read ' in a for a in x.argv())


def test_a_remote_device_may_not_loosen_a_kept_mode_to_the_accounts_own(x, phone):
    sid = x.start(permission_mode='plan').json()['id']
    for got in (x.resume(sid, phone, permission_mode='account', deliver_brief=True),
                x.handoff(sid, phone, permission_mode='account')):
        assert got.status == 403, got.body
    # a session that never had one is resumed from the phone when the account asks (Q502)
    (x.cfg / 'settings.json').write_text('{"permissions": {"defaultMode": "default"}}')
    plain = x.start().json()['id']
    assert x.resume(plain, phone, deliver_brief=True).status == 200


def test_a_paired_token_on_the_loopback_host_reaches_no_loose_resume(x, phone):
    sid = x.start(permission_mode='acceptEdits').json()['id']
    phone.host = None
    got = x.resume(sid, phone, deliver_brief=True)
    assert got.status != 200 and x.count() == 1, got.body


def test_a_hand_off_that_never_opened_counts_as_a_brief(x, phone, monkeypatch):
    sid = x.start(permission_mode='acceptEdits').json()['id']
    term = x.tc.terminal
    with monkeypatch.context() as m:
        m.setattr(term, 'open_terminal', lambda argv, **kw: (None, 'no terminal here'))
        target = x.handoff(sid).json()['id']
    r = x.post('/v1/sessions/%s/resume' % target, {'request_id': 'again'}, phone)
    assert r.status == 403 and x.count() == 1, r.body


def test_a_projects_defaults_hold_a_mode(x):
    path = '/v1/projects/%s/defaults' % x.project
    saved = {'harness_id': 'claude_code', 'permission_mode': 'plan'}
    r = x.post(path, {'expected_version': 1, 'session_defaults': saved})
    assert r.status == 200, r.body
    got = x.tc.http('GET', '/v1/projects/%s' % x.project).json()
    assert got['session_defaults_now'] == saved
    r = x.post(path, {'expected_version': 2, 'session_defaults': {
        'harness_id': 'claude_code', 'permission_mode': 'account'}})
    assert r.json()['session_defaults'] == {'harness_id': 'claude_code'}, r.body
    def command(tx):
        tx.update(entities.Project, x.project,
                  {'session_defaults': dict(saved, permission_mode='dontAsk')},
                  actor=x.tc.core.system)
        w = tx.get(entities.Project, x.project).entity.workspace_id
        tx.append(new_event('project.defaults_changed', Ref('project', x.project), x.tc.core.system,
                            payload={'fields': ['session_defaults']}, workspace=w,
                            project=x.project))
    x.tc.core.db.writer.execute(command, {})
    got = x.tc.http('GET', '/v1/projects/%s' % x.project).json()
    assert 'permission_mode' not in got['session_defaults_now']
    assert any('dontAsk' in why for why in got['session_notes'])
