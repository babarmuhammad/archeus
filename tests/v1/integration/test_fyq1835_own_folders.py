"""fyq1835 (Q519): another device may not add an account's own folder, a tool's default one or
Archeus's data folder to a project, nor a folder that contains one (Q527). This computer may.
Every "home" here is a temporary folder the test names as one."""
import os
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes
from archeus.core.application import resources
from archeus.core.domain import ids
from archeus.core.domain.values import Ref
from v1.judge.http import TempCore, request

TUNNEL = 'archeus.example.test'
PIN = '482913'


@pytest.fixture
def core(archeus_home, tool_homes):
    c = TempCore(archeus_home, remote_hosts=(TUNNEL,)).start()
    yield c
    c.stop()


def _repo(path):
    (path / '.git').mkdir(parents=True, exist_ok=True)
    return str(path)


def _project(core, tmp_path):
    r = core.http('POST', '/v1/projects', body={
        'name': ids.new_ulid(), 'root_paths': [_repo(tmp_path / ids.new_ulid())],
        'idempotency_key': ids.new_ulid()})
    assert r.status == 200, r.body
    return r.json()['project']


def _phone(core):
    code = core.http('POST', '/v1/devices/pair/start', body={'scopes': list(auth.SCOPES)})
    r = request(core.base_url, 'POST', '/v1/devices/pair/redeem',
                body={'code': code.json()['code'], 'platform': 'web', 'pin': PIN})
    assert r.status == 200, r.body
    return {'token': r.json()['token'], 'headers': {'Host': TUNNEL}}


def _add(core, project, path, **kw):
    return core.http('POST', '/v1/projects/%s/folders' % project['id'], body={
        'path': path, 'expected_version': project['version'],
        'idempotency_key': ids.new_ulid()}, **kw)


def _account_home(core, tool_homes, tmp_path, monkeypatch):
    home = _repo(tmp_path / 'work-login')
    core.core.db.writer.execute(resources.register_account, {
        'actor': Ref('user_device', core.core.local['principal_id']), 'harness_id': 'fake',
        'label': 'work', 'auth_kind': 'api_key', 'home_ref': home}, timeout=30)
    return home


def _inside_account_home(core, tool_homes, tmp_path, monkeypatch):
    home = _account_home(core, tool_homes, tmp_path, monkeypatch)
    return _repo(tmp_path / 'work-login' / 'projects' / 'x') if home else None


def _default(*parts):
    def make(core, tool_homes, tmp_path, monkeypatch):
        return _repo(tool_homes.joinpath(*parts))
    return make


def _named_by_env(core, tool_homes, tmp_path, monkeypatch):
    monkeypatch.setenv('CODEX_HOME', str(tmp_path / 'elsewhere'))
    return _repo(tmp_path / 'elsewhere')


def _archeus(core, tool_homes, tmp_path, monkeypatch):
    return _repo(tmp_path / 'archeus-home' / 'worktrees' / 'w')


def _link(target, link):
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(str(target), str(link))
    return str(link)


def _junction(core, tool_homes, tmp_path, monkeypatch):
    _repo(tool_homes / '.claude')
    return _link(tool_homes / '.claude', tmp_path / 'innocent')


def _home_is_a_junction(core, tool_homes, tmp_path, monkeypatch):
    """The home is reached through a link: its real folder is refused too."""
    real = tmp_path / 'real-claude'
    _repo(real)
    _link(real, tool_homes / '.claude')
    return str(real)


def _other_case(core, tool_homes, tmp_path, monkeypatch):
    path = _repo(tool_homes / '.claude')
    other = os.path.join(os.path.dirname(path), '.CLAUDE')
    if not os.path.isdir(other):
        os.makedirs(os.path.join(other, '.git'))        # a disk that tells the two apart
    return other


def _two_above_an_account_home(core, tool_homes, tmp_path, monkeypatch):
    home = tmp_path / 'far' / 'logins' / 'work'
    _repo(home)
    core.core.db.writer.execute(resources.register_account, {
        'actor': Ref('user_device', core.core.local['principal_id']), 'harness_id': 'fake',
        'label': 'deep', 'auth_kind': 'api_key', 'home_ref': str(home)}, timeout=30)
    return _repo(tmp_path / 'far')


def _above_where_a_link_leads(core, tool_homes, tmp_path, monkeypatch):
    """The home is a link: nothing above its spelled path holds the folder it really is."""
    real = tmp_path / 'away' / 'logins' / 'claude'
    _repo(real)
    _link(real, tool_homes / '.claude')
    return _repo(tmp_path / 'away')


def _another_known_home(core, tool_homes, tmp_path, monkeypatch):
    """A login only the tool's own list of homes knows, with no account row."""
    from claude_sessions import harnesses
    home = _repo(tmp_path / 'second-login')
    monkeypatch.setattr(harnesses, 'homes', lambda hid: [('second', home)])
    return home


OWN = {
    'the home folder': _default(),
    'two levels above an account home': _two_above_an_account_home,
    'above the folder a home\u2019s link leads to': _above_where_a_link_leads,
    'a home only the tool lists': _another_known_home,
    '2.x data folder': _default('.archeus'),
    'inside the 2.x data folder': _default('.archeus', 'memory'),
    'account home': _account_home,
    'inside an account home': _inside_account_home,
    'claude default': _default('.claude'),
    'codex default': _default('.codex'),
    'pi default': _default('.pi', 'agent'),
    'a home the environment names': _named_by_env,
    'archeus home': _archeus,
    'through a junction': _junction,
    'behind the home\u2019s junction': _home_is_a_junction,
    'another case': _other_case,
}


@pytest.mark.parametrize('name', sorted(OWN))
def test_a_paired_device_may_not_and_this_computer_may(core, tool_homes, tmp_path, monkeypatch, name):
    path = OWN[name](core, tool_homes, tmp_path, monkeypatch)
    project = _project(core, tmp_path)
    r = _add(core, project, path, **_phone(core))
    assert r.status == 400, r.body
    assert 'from this computer' in r.json()['detail']['why'], r.body
    assert core.http('GET', '/v1/projects/%s' % project['id']).json()['root_paths'] \
        == project['root_paths']
    assert _add(core, project, path).status == 200


@pytest.mark.parametrize('name', ['ordinary', 'beside a home'])
def test_any_other_folder_stays_allowed(core, tool_homes, tmp_path, name):
    _repo(tool_homes / '.claude')
    path = {'ordinary': lambda: _repo(tmp_path / 'work'),
            'beside a home': lambda: _repo(tool_homes / '.claude-notes')}[name]()
    r = _add(core, _project(core, tmp_path), path, **_phone(core))
    assert r.status == 200, r.body


def _new(core, path, **kw):
    return core.http('POST', '/v1/projects', body={
        'name': ids.new_ulid(), 'root_paths': [path], 'idempotency_key': ids.new_ulid()}, **kw)


@pytest.mark.parametrize('host', [TUNNEL, None])
def test_a_paired_device_makes_no_new_project(core, tool_homes, host):
    """So the folder rule has no second route to hold on: by either Host, it is refused."""
    phone = _phone(core)
    r = _new(core, _repo(tool_homes), token=phone['token'],
             headers={'Host': host} if host else {})
    assert r.status == 403, r.body


@pytest.mark.parametrize('principal,network', [({'paired': False}, True), ({'paired': True}, False),
                                               ({}, False)])
def test_a_request_with_no_paired_flag_counts_as_paired(principal, network):
    req = SimpleNamespace(principal=principal, peer='127.0.0.1', headers={'Host': '127.0.0.1:8000'},
                          api=SimpleNamespace(origin=auth.Origin(8000, (TUNNEL,))))
    assert routes._network_too(req) is network
