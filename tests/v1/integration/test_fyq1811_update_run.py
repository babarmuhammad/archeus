"""Row 20 (fyq1811): open a tool's own updater in a window. The terminal is a recorder and
the programs and versions are made up: no updater, npm, tool or window is ever started."""

import os
import subprocess

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.application import executions, updates
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.sessions import service as SV
from archeus.harnesses.sessions import FakeSessions
from claude_sessions import config, harnesses, pi, proc, versions
from v1.judge.http import TUNNEL, HttpClient, TempCore, request

SECRETS = ('ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'ARCHEUS_HOOK_TOKEN', 'NPM_CONFIG__AUTH')
TOOLS = ('claude_code', 'codex', 'pi')
NPM_ARGS = ['install', '-g', '@anthropic-ai/claude-code@latest']


class Window:
    ended = False

    def poll(self):
        return 0 if self.ended else None


class Recorder:
    def __init__(self):
        self.opened, self.fail = [], None

    def open_terminal(self, argv, *, cwd, env, title='', keep_open=False):
        if self.fail:
            return None, self.fail
        self.opened.append({'argv': list(argv), 'cwd': cwd, 'env': dict(env), 'title': title,
                            'keep_open': keep_open, 'window': Window()})
        return self.opened[-1]['window'], ''


def _never(*a, **kw):
    raise AssertionError('a real process or terminal was asked for')


@pytest.fixture
def world(tmp_path, monkeypatch):
    """What is installed and what is out, all made up."""
    monkeypatch.setattr(proc, 'spawn_terminal', _never)
    w = type('W', (), {})()
    w.tmp, w.mode, w.channel, w.newest, w.off = tmp_path, 'native', 'latest', '2.1.300', set()
    w.exe = {h: str(tmp_path / 'bin' / h) for h in ('claude', 'codex', 'pi')}
    w.npm = str(tmp_path / 'bin' / 'npm')
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: w.exe.get(hid or 'claude'))
    monkeypatch.setattr(config, 'get_claude_exe', lambda: w.exe.get('claude'))
    monkeypatch.setattr(harnesses, 'disabled', lambda: w.off)
    monkeypatch.setattr(proc, 'which', lambda name, *a, **kw: w.npm if name == 'npm' else None)
    monkeypatch.setattr(versions, 'install_mode', lambda: w.mode)
    monkeypatch.setattr(versions, '_channel', lambda: w.channel)
    monkeypatch.setattr(versions, 'installed_version', lambda: '2.1.200')
    monkeypatch.setattr(versions, 'self_installed', lambda: '2.2.0')
    monkeypatch.setattr(versions, 'self_install_mode', lambda: 'pipx')
    monkeypatch.setattr(versions, '_read_cache', lambda path: {
        'latest': w.newest, 'stable': w.newest, 'fetched': 1.0} if w.newest else {})
    monkeypatch.setattr(updates, '_codex_version', lambda exe: '0.1.0')
    monkeypatch.setattr(pi, '_version', lambda exe: '0.5.0')
    for name in SECRETS:
        monkeypatch.setenv(name, 'fake-' + name)
    return w


@pytest.fixture
def x(archeus_home, world):
    term = Recorder()
    tc = TempCore(archeus_home, remote_hosts=(TUNNEL,), ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), terminal=term,
        sessions=[FakeSessions('fake'), FakeSessions('claude_code')])).start()
    assert tc.core.sessions.node is term
    tc.term, tc.world = term, world
    yield tc
    tc.stop(kill=True)


def _press(tc, tool, **kw):
    kw.setdefault('body', {})
    return tc.http('POST', '/v1/updates/%s/run' % tool, **kw)


def _refused(tc, tool, words):
    r = _press(tc, tool)
    assert r.status == 409, r.body
    assert words in r.json()['detail']['why'], r.body
    assert str(tc.world.tmp) not in r.body.decode() and tc.term.opened == []


def _rows(tc):
    return {t['id']: t for t in tc.http('GET', '/v1/updates').json()['tools']}


@pytest.mark.parametrize('mode,channel,command', [
    ('native', 'latest', 'claude update'),
    ('other', 'latest', 'claude update'),
    ('npm', 'latest', 'npm install -g @anthropic-ai/claude-code@latest'),
    ('npm', 'stable', 'npm install -g @anthropic-ai/claude-code@stable'),
])
def test_claude_code_runs_exactly_the_command_shown_in_each_install_mode(x, mode, channel,
                                                                          command):
    x.world.mode, x.world.channel = mode, channel
    assert _rows(x)['claude_code']['command'] == command
    r = _press(x, 'claude_code')
    assert r.status == 200, r.body
    (got,) = x.term.opened
    program = x.world.npm if mode == 'npm' else x.world.exe['claude']
    assert got['argv'][-len(command.split()):] == [program, *command.split()[1:]]
    assert got['keep_open'] is True and got['cwd'] == os.path.expanduser('~')
    assert r.json() == {'tool': 'claude_code', 'text': (
        'Opening a terminal window on the computer running Archeus. Close the window when it '
        'is done, then press Check for updates.')}


@pytest.mark.parametrize('tool,name', [('codex', 'Codex'), ('pi', 'pi')])
def test_codex_and_pi_are_offered_their_own_updater_with_no_claim_of_an_update(x, tool, name):
    row = _rows(x)[tool]
    assert row['state'] == 'no_check'
    assert row['confirm'].startswith(
        'Archeus does not check for newer versions of %s; its own updater says whether there '
        'is one. A terminal window opens on the computer running Archeus and runs: %s update. '
        % (name, tool))
    assert 'update available' not in row['confirm'] and 'newer version is' not in row['confirm']
    assert _press(x, tool).status == 200
    assert x.term.opened[0]['argv'][-2:] == [x.world.exe[tool], 'update']


def test_the_window_gets_none_of_core_s_keys_and_no_account_folder(x, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(x.world.tmp / 'core own'))
    assert _press(x, 'claude_code').status == 200
    env = x.term.opened[0]['env']
    assert set(env) == {k for k in os.environ if SV._window_env(k)}
    assert 'CLAUDE_CONFIG_DIR' not in env


@pytest.mark.parametrize('tool', ['archeus', 'ollama', 'claude', 'nothing'])
def test_a_tool_core_has_no_updater_for_is_refused_and_never_taken_for_claude(x, tool):
    _refused(x, tool, 'no updater')


@pytest.mark.parametrize('tool', TOOLS)
def test_a_tool_that_is_not_installed_is_refused(x, tool):
    x.world.exe.clear()
    _refused(x, tool, 'not installed')


@pytest.mark.parametrize('tool', ['codex', 'pi'])
def test_a_tool_switched_off_is_refused(x, tool):
    x.world.off = {tool}
    _refused(x, tool, 'switched off')


@pytest.mark.parametrize('state,newest,installed', [
    ('up_to_date', '2.1.200', '2.1.200'), ('not_checked', None, '2.1.200'),
    ('unknown', '2.1.300', '')])
def test_claude_code_with_no_newer_version_known_is_refused_and_offers_no_button(
        x, monkeypatch, state, newest, installed):
    x.world.newest = newest
    monkeypatch.setattr(versions, 'installed_version', lambda: installed)
    row = _rows(x)['claude_code']
    assert row['state'] == state and 'confirm' not in row
    _refused(x, 'claude_code', 'No newer version')


def test_a_failed_check_offers_no_button(x, monkeypatch):
    monkeypatch.setattr(versions, '_read_cache', lambda path: {'failed': 1.0})
    assert _rows(x)['claude_code']['state'] == 'check_failed'
    _refused(x, 'claude_code', 'No newer version')


def test_archeus_itself_is_offered_no_button(x):
    assert 'confirm' not in _rows(x)['archeus']


def test_npm_that_cannot_be_found_is_said_and_nothing_opens(x):
    x.world.mode, x.world.npm = 'npm', None
    _refused(x, 'claude_code', 'npm')


def test_a_program_path_that_is_not_absolute_is_refused(x):
    x.world.exe['claude'] = os.path.join('here', 'claude')
    _refused(x, 'claude_code', 'full path')


def test_a_second_press_opens_nothing_while_the_window_is_likely_open(x, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(SV, '_clock', lambda: now[0])
    assert _press(x, 'claude_code').status == 200
    now[0] += 3600
    r = _press(x, 'claude_code')
    assert r.status == 409 and 'already opening' in r.json()['detail']['why'], r.body
    x.term.opened[0]['window'].ended = True
    assert _press(x, 'claude_code').status == 200 and len(x.term.opened) == 2


def test_a_terminal_that_cannot_open_says_why(x):
    x.term.fail = 'no terminal program was found on this computer'
    r = _press(x, 'claude_code')
    assert r.status == 409 and 'no terminal program' in r.json()['detail']['why']


UNSEEN = 'Sessions you opened in a terminal are not counted'


def _says(tc):
    return _rows(tc)['claude_code']['confirm']


def test_a_session_that_is_only_listed_is_not_called_running(x):
    r = x.http('POST', '/v1/sessions', body={
        'harness_id': 'claude_code', 'cwd': str(x.world.tmp), 'idempotency_key': 'idle'})
    assert r.status == 200, r.body
    said = _says(x)
    assert 'runs: claude update. ' + UNSEEN in said and 'still running' not in said


def _running(tc, *tools_of_a_mission):
    """A mission per argument, with one held execution for each tool it names."""
    actor = tc.core.system

    def seed(tx):
        for tools in tools_of_a_mission:
            mid, pid = ids.new_id('mission'), ids.new_id('plan')
            tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                       objective='o', state='EXECUTING'), actor=actor)
            tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=actor)
            for n, tool in enumerate(tools):
                tid = ids.new_id('task')
                tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t%d' % n,
                                        title='T', kind='code_change', state='RUNNING',
                                        max_attempts=2), actor=actor)
                tx.insert(entities.Execution(id=ids.new_id('execution'), task_id=tid,
                                             mission_id=mid, plan_id=pid, attempt=1,
                                             state='PAUSED', harness_id=tool), actor=actor)
            tx.append(new_event('mission.updated', Ref('mission', mid), actor, payload={},
                                workspace=ids.GLOBAL_WORKSPACE))
    tc.core.db.writer.execute(seed)


def test_the_confirmation_says_what_is_still_running(x, monkeypatch):
    # no process stands behind these rows: Core's own passes would end them
    monkeypatch.setattr(engine.Engine, 'step', lambda self, mission_id: None)
    monkeypatch.setattr(engine.Engine, 'reconcile_orphans', lambda self: None)
    _running(x, ['claude_code', 'claude_code'], ['codex'])
    said = _says(x)
    assert 'Claude Code is still running in 2 sessions of 1 mission' in said
    assert 'interrupted' in said and 'until they are started again' in said and UNSEEN in said
    assert 'in 1 session of 1 mission' in _rows(x)['codex']['confirm']
    assert x.http('POST', '/v1/updates/check', body={}).status == 200
    assert _press(x, 'claude_code').status == 200          # said, not refused


def test_the_client_names_only_the_tool(x):
    for extra in ({'argv': ['x']}, {'command': 'x'}, {'env': {}}):
        assert _press(x, 'claude_code', body=extra).status == 400
    assert x.term.opened == []


def test_only_an_admin_on_this_computer_may_run_it(x, monkeypatch):
    path = '/v1/updates/claude_code/run'
    phone = HttpClient(x.base_url, x.token)._pair('phone', ['observe', 'control', 'approve'])

    def press(token, host=None):
        return request(x.base_url, 'POST', path, body={}, token=token,
                       headers={'Host': host} if host else None)
    r = press(phone.token, TUNNEL)
    assert (r.status, r.json()['error']) == (403, 'scope_required')
    real = x.core.api.authenticate

    def admin_anyway(header):
        principal, h = real(header)
        return principal and dict(principal, scopes=['observe', 'control', 'admin']), h
    with monkeypatch.context() as m:
        m.setattr(x.core.api, 'authenticate', admin_anyway)
        for host, code in ((TUNNEL, 'host_not_allowed'), (None, 'remote_host_required')):
            r = press(phone.token, host)
            assert (r.status, r.json()['error']) == (403, code), r.body
    assert press(x.token, TUNNEL).status == 403          # another computer's browser
    assert press(None).status == 401
    assert x.term.opened == []


def test_checking_again_reads_the_installed_versions_again(monkeypatch):
    monkeypatch.setattr(versions, '_installed', (('claude', 1), '2.1.200'))
    monkeypatch.setattr(updates, '_codex', (('codex', 1), '0.1.0'))
    updates.check()
    assert versions._installed is None and updates._codex == (None, '')


@pytest.mark.skipif(os.name != 'nt', reason='the Windows window is cmd /k')
def test_every_process_the_press_starts_is_the_one_window(archeus_home, world, monkeypatch):
    """The real node and the real opener: the only process asked for is that window."""
    world.mode = 'npm'
    real = proc._spawn_windows
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), sessions=[FakeSessions('fake')])).start()
    try:
        asked = []
        with monkeypatch.context() as m:
            m.setattr(proc, 'spawn_terminal',
                      lambda argv, *, cwd, env, title, keep_open, detach: real(
                          argv, cwd, env, title, keep_open))
            m.setattr(subprocess, 'Popen', lambda cmd, **kw: asked.append(cmd) or Window())
            for name in ('system', 'startfile', 'popen', 'spawnv', 'spawnve'):
                m.setattr(os, name, _never, raising=False)
            tc.core.sessions.update_tool('claude_code')
        assert asked == [['cmd', '/k', 'title', 'Claude Code update', '&&', world.npm, *NPM_ARGS]]
    finally:
        tc.stop(kill=True)
