"""Row 14 (Q500): open the tool's own sign-in for one account's folder. The terminal is a
recorder and the programs are made up: no tool, sign-in or window is ever started."""

import os
import sys

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.sessions import service as SV
from archeus.harnesses.fake import FakeCaller
from archeus.harnesses.sessions import FakeSessions
from archeus.infra import folders
from claude_sessions import config, harnesses, proc
from v1.judge.http import TUNNEL, HttpClient, TempCore, request

SECRETS = ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN',
           'OPENAI_API_KEY', 'GEMINI_API_KEY', 'GH_TOKEN', 'AWS_SECRET_ACCESS_KEY',
           'ARCHEUS_HOOK_TOKEN', 'DB_PASSWORD', 'GOOGLE_APPLICATION_CREDENTIALS')
VAR = {'claude_code': 'CLAUDE_CONFIG_DIR', 'codex': 'CODEX_HOME', 'pi': 'PI_CODING_AGENT_DIR'}
ARGS = {'claude_code': [], 'codex': ['login'], 'pi': []}
LEGACY = {'claude_code': 'claude', 'codex': 'codex', 'pi': 'pi'}


class Window:
    def __init__(self):
        self.ended = False

    def poll(self):
        return 0 if self.ended else None


class Recorder:
    def __init__(self):
        self.opened, self.fail = [], None

    def open_terminal(self, argv, *, cwd, env, title=''):
        if self.fail:
            return None, self.fail
        self.opened.append({'argv': list(argv), 'cwd': cwd, 'env': dict(env),
                            'window': Window()})
        return self.opened[-1]['window'], ''


def _never(*a, **kw):
    raise AssertionError('a real terminal was asked for')


@pytest.fixture
def x(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setattr(proc, 'spawn_terminal', _never)
    exe = {v: str(tmp_path / 'bin' / v) for v in LEGACY.values()}
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: exe.get(hid))
    monkeypatch.setattr(harnesses, 'disabled', set)
    for name in SECRETS:
        monkeypatch.setenv(name, 'fake-' + name)
    term = Recorder()
    tc = TempCore(archeus_home, remote_hosts=(TUNNEL,), ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), terminal=term,
        sessions=[FakeSessions('fake')],
        callers=[FakeCaller(i) for i in ('claude_code', 'codex', 'pi', 'ollama')])).start()
    assert tc.core.sessions.node is term
    tc.term, tc.exe, tc.tmp, tc.n = term, exe, tmp_path, 0

    def account(harness='claude_code', kind='subscription_oauth', folder=True):
        tc.n += 1
        home = tmp_path / ('home%d' % tc.n)
        if folder:
            home.mkdir()
        r = tc.http('POST', '/v1/accounts', body={
            'harness_id': harness, 'label': 'a%d' % tc.n, 'auth_kind': kind,
            'home_ref': str(home), 'idempotency_key': 'add-%d' % tc.n})
        assert r.status == 200, r.body
        return r.json()['id'], str(home)
    tc.account = account
    yield tc
    tc.stop(kill=True)


def _press(tc, account_id, **kw):
    kw.setdefault('body', {})
    return tc.http('POST', '/v1/accounts/%s/sign-in' % account_id, **kw)


def _refused(tc, account_id, words):
    r = _press(tc, account_id)
    assert r.status == 409, r.body
    assert words in r.json()['detail']['why'], r.body
    assert str(tc.tmp) not in r.body.decode() and tc.term.opened == []


@pytest.mark.skipif(sys.platform == 'darwin', reason='macOS hands the folder on the line')
@pytest.mark.parametrize('harness', sorted(VAR))
def test_core_hands_the_terminal_the_tool_the_folder_and_no_key_of_its_own(x, harness):
    account_id, home = x.account(harness)
    r = _press(x, account_id)
    assert r.status == 200, r.body
    assert r.json()['account_id'] == account_id and 'terminal window opened' in r.json()['text']
    assert str(x.tmp) not in r.body.decode()
    (got,) = x.term.opened
    assert got['argv'] == [x.exe[LEGACY[harness]]] + ARGS[harness]
    assert got['cwd'] == os.path.expanduser('~')
    assert got['env'][VAR[harness]] == home
    assert not set(SECRETS) & set(got['env'])
    assert not [v for v in got['env'].values() if v.startswith('fake-')]


def test_on_macos_the_folder_and_the_dropped_names_travel_on_the_command_line(x, monkeypatch):
    # Terminal.app opens its own shell: it gets none of the environment handed to the opener
    account_id, home = x.account('codex')
    with monkeypatch.context() as m:
        m.setattr(sys, 'platform', 'darwin')
        x.core.sessions.sign_in(account_id)
    argv = x.term.opened[0]['argv']
    assert argv[0] == '/usr/bin/env' and argv[-2:] == [x.exe['codex'], 'login']
    assert argv[-3] == 'CODEX_HOME=' + home
    assert {argv[i + 1] for i, a in enumerate(argv) if a == '-u'} >= set(SECRETS)
    assert not [a for a in argv if 'fake-' in a]


@pytest.mark.skipif(sys.platform == 'darwin', reason='macOS hands the folder on the line')
@pytest.mark.parametrize('harness', ['claude_code', 'codex'])
def test_an_account_with_no_folder_of_its_own_gets_the_folder_its_login_is_read_from(
        x, monkeypatch, harness):
    home = str(x.tmp / 'default login')        # not there yet: the first sign-in makes it
    monkeypatch.setattr(config, 'config_dir', home)
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid=None: home)
    r = x.http('POST', '/v1/accounts', body={
        'harness_id': harness, 'label': 'd', 'auth_kind': 'subscription_oauth',
        'idempotency_key': 'add-default'})
    assert _press(x, r.json()['id']).status == 200
    assert x.term.opened[0]['env'][VAR[harness]] == home


@pytest.mark.parametrize('kind', ['api_key', 'provider_proxy'])
def test_an_account_that_logs_in_with_a_key_has_no_sign_in(x, kind):
    _refused(x, x.account(kind=kind)[0], 'no sign-in')


def test_a_tool_with_no_sign_in_command_is_refused_and_never_taken_for_claude(x):
    _refused(x, x.account('ollama')[0], 'no sign-in to open for this tool')


def test_a_tool_that_is_not_installed_is_refused(x, monkeypatch):
    account_id = x.account('codex')[0]
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: None)
    _refused(x, account_id, 'Codex is not installed')


def test_a_tool_switched_off_is_refused(x, monkeypatch):
    account_id = x.account('codex')[0]
    monkeypatch.setattr(harnesses, 'disabled', lambda: {'codex'})
    _refused(x, account_id, 'switched off')


def test_a_missing_account_folder_is_refused(x):
    _refused(x, x.account(folder=False)[0], 'folder is not there')


def _stored(x, monkeypatch, **changed):
    """The account as Core would read it, with one field no fixture may really hold: nothing
    but the sign-in sees it."""
    account_id = x.account()[0]
    with x.core.db.read() as conn:
        row = dict(SV.queries.get_account(conn, account_id), **changed)
    monkeypatch.setattr(SV.queries, 'get_account', lambda conn, i: row)
    return account_id


@pytest.mark.parametrize('folder', [r'\\server.invalid\share\x', '//server.invalid/share/x',
                                    r'\\?\C:\x', r'\\.\pipe\x'])
def test_a_network_or_device_folder_is_refused_from_its_text(x, monkeypatch, folder):
    account_id = _stored(x, monkeypatch, home_ref=folder)
    seen = []
    with monkeypatch.context() as m:
        for name in ('isdir', 'exists', 'isfile'):
            real = getattr(os.path, name)
            m.setattr(os.path, name, lambda p, real=real: seen.append(str(p)) or real(p))
        for name in ('stat', 'lstat', 'readlink'):
            real = getattr(os, name)
            m.setattr(os, name, lambda p, *a, real=real, **k: seen.append(str(p)) or real(p, *a, **k))
        with pytest.raises(SV.Refused, match='network or device'):
            x.core.sessions.sign_in(account_id)
    assert not [p for p in seen if 'server.invalid' in p or p.startswith(('\\\\', '//'))]
    assert x.term.opened == []


@pytest.mark.skipif(os.name != 'nt', reason='drive letters')
def test_a_folder_on_a_mapped_network_drive_is_refused(x, monkeypatch):
    account_id = x.account()[0]
    monkeypatch.setattr(folders, '_remote', lambda drive: True)
    _refused(x, account_id, 'network or device')


def test_an_account_of_another_computer_is_refused(x, monkeypatch):
    _refused(x, _stored(x, monkeypatch, node_id='node_far'), 'another computer')


def test_an_account_nobody_registered_is_not_found(x):
    r = _press(x, 'account_none')
    assert r.status == 404 and r.json()['detail']['id'] == 'account_none', r.body


def test_a_terminal_that_cannot_open_says_why_and_may_be_tried_again(x):
    account_id = x.account()[0]
    x.term.fail = 'no terminal program was found on this computer'
    r = _press(x, account_id)
    assert r.status == 409 and 'no terminal program' in r.json()['detail']['why']
    x.term.fail = None
    assert _press(x, account_id).status == 200


def test_a_second_press_opens_nothing_while_the_window_is_likely_open(x, monkeypatch):
    account_id, other = x.account()[0], x.account()[0]
    now = [1000.0]
    monkeypatch.setattr(SV, '_clock', lambda: now[0])
    assert _press(x, account_id).status == 200

    def again():
        r = _press(x, account_id)
        return r.status, len(x.term.opened)
    assert again() == (409, 1)
    now[0] += 3600                      # the tool is still running in its window
    assert again() == (409, 1)
    x.term.opened[0]['window'].ended = True
    now[0] = 1001.0                     # a launcher that exits at once says nothing
    assert again() == (409, 1)
    assert _press(x, other).status == 200           # another account is not held up
    now[0] = 1000.0 + SV.SIGN_IN_AGAIN_S
    assert again() == (200, 3)


def test_the_client_names_only_the_account(x):
    account_id = x.account()[0]
    for extra in ({'argv': ['x']}, {'folder': str(x.tmp)}, {'env': {}}):
        assert _press(x, account_id, body=extra).status == 400
    assert x.term.opened == []


def test_only_an_admin_on_this_computer_may_open_it(x, monkeypatch):
    account_id = x.account()[0]
    path = '/v1/accounts/%s/sign-in' % account_id
    minter = HttpClient(x.base_url, x.token)
    phone = minter._pair('phone', ['observe', 'control', 'approve'])

    def press(token, host=None):
        return request(x.base_url, 'POST', path, body={}, token=token,
                       headers={'Host': host} if host else None)
    r = press(phone.token, TUNNEL)
    assert (r.status, r.json()['error']) == (403, 'scope_required')
    # pairing never grants admin; one that held it all the same is still not on this computer
    real = x.core.api.authenticate

    def admin_anyway(header):
        principal, h = real(header)
        return principal and dict(principal, scopes=['observe', 'control', 'admin']), h
    with monkeypatch.context() as m:
        m.setattr(x.core.api, 'authenticate', admin_anyway)
        for host, code in ((TUNNEL, 'host_not_allowed'), (None, 'remote_host_required')):
            r = press(phone.token, host)
            assert (r.status, r.json()['error']) == (403, code), r.body
    # a local credential through the tunnel's name, and no credential at all
    assert press(x.token, TUNNEL).status == 403
    assert press(None).status == 401
    assert x.term.opened == []
