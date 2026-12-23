"""P22-42: installed versions, the stored result of the last update check, and the
check a person starts. No test here reaches the network: both release feeds are
answered in process, and any other non-loopback connection fails the test."""

import io
import json
import socket
import threading
import urllib.error
import urllib.request

import pytest

from archeus.core.application import updates
from claude_sessions import config, harnesses, netsafe, pi, proc, versions
from v1.judge.http import request

FETCH = updates._fetch      # taken at import: tests/v1/conftest.py stubs it for every test

NPM, PYPI = versions.NPM_URL, versions.PYPI_URL


class Feeds:
    """The two release feeds. `npm`/`pypi` hold the newest version each answers,
    or an exception it raises."""

    def __init__(self, real):
        self.real, self.npm, self.pypi, self.asked, self.gate = real, '2.1.300', '2.9.0', [], None

    def __call__(self, req, *a, **kw):
        url = getattr(req, 'full_url', req)
        if url not in (NPM, PYPI):
            return self.real(req, *a, **kw)
        self.asked.append(req)
        if self.gate is not None:
            assert self.gate.wait(10)
        answer = self.npm if url == NPM else self.pypi
        if isinstance(answer, BaseException):
            raise answer
        doc = ({'dist-tags': {'latest': answer, 'stable': answer}, 'versions': {str(answer): {}}}
               if url == NPM else {'info': {'version': answer}})
        return io.BytesIO(json.dumps(doc).encode())


@pytest.fixture
def feeds(tmp_path, monkeypatch):
    cfg = tmp_path / 'claude-cfg'
    cfg.mkdir()
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(cfg))
    monkeypatch.setattr(config, 'config_dir', str(cfg))
    monkeypatch.setattr(netsafe, 'install', lambda: None)
    monkeypatch.setattr(updates, '_fetch', FETCH)
    f = Feeds(urllib.request.urlopen)
    monkeypatch.setattr(urllib.request, 'urlopen', f)
    connect = socket.socket.connect

    def loopback_only(sock, addr):
        assert not isinstance(addr, tuple) or addr[0] in ('127.0.0.1', '::1'), 'network: %r' % (addr,)
        return connect(sock, addr)

    monkeypatch.setattr(socket.socket, 'connect', loopback_only)
    return f


@pytest.fixture
def installed(monkeypatch):
    """Claude Code 2.1.200 from npm and pi 0.5.0 are installed; Codex is not."""
    found = {'claude': '/x/node_modules/claude', 'pi': '/x/pi', 'codex': None}
    monkeypatch.setattr(config, 'get_claude_exe', lambda: found['claude'])
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: found.get(hid or 'claude'))
    monkeypatch.setattr(harnesses, 'disabled', set)
    monkeypatch.setattr(versions, 'installed_version', lambda: '2.1.200' if found['claude'] else '')
    monkeypatch.setattr(versions, 'self_installed', lambda: '2.2.0')
    monkeypatch.setattr(versions, 'self_install_mode', lambda: 'pipx')
    monkeypatch.setattr(versions, '_channel', lambda: 'latest')
    monkeypatch.setattr(pi, '_version', lambda exe: '0.5.0')
    return found


def rows(tc):
    r = tc.http('GET', '/v1/updates')
    assert r.status == 200, r.body
    return {x['id']: x for x in r.json()['tools']}


def check(tc, **kw):
    r = tc.http('POST', '/v1/updates/check', body={}, **kw)
    return r


def test_the_read_never_fetches_and_says_not_checked_yet(feeds, installed, tc):
    # an expired cache is what makes the old module's plain read fetch
    with open(versions._cache_path(), 'w') as f:
        json.dump({'latest': '2.1.250', 'versions': ['2.1.250'], 'fetched': 1}, f)
    got = rows(tc)
    assert feeds.asked == []
    assert got['archeus']['installed'] == '2.2.0'
    assert (got['archeus']['state'], got['archeus']['newest']) == ('not_checked', None)
    assert got['archeus']['status'] == 'not checked yet'
    assert got['claude_code']['newest'] == '2.1.250'
    assert got['claude_code']['checked_at'] == '1970-01-01T00:00:01Z'


def test_a_check_stores_its_result_and_the_read_shows_it(feeds, installed, tc):
    r = check(tc)
    assert r.status == 200, r.body
    assert r.json()['checking'] is False
    assert sorted(q.full_url for q in feeds.asked) == sorted([NPM, PYPI])
    got = rows(tc)
    assert len(feeds.asked) == 2
    a, c = got['archeus'], got['claude_code']
    assert (a['installed'], a['newest'], a['state']) == ('2.2.0', '2.9.0', 'update_available')
    assert a['command'] == 'pipx upgrade archeus' and a['checked_at']
    assert (c['installed'], c['newest'], c['state']) == ('2.1.200', '2.1.300', 'update_available')
    assert c['command'] == 'npm install -g @anthropic-ai/claude-code@latest'
    assert got['pi'] == dict(got['pi'], installed='0.5.0', newest=None, state='no_check',
                             command='pi update', status='Archeus does not check this tool')


def test_the_request_carries_a_neutral_user_agent_and_no_body(feeds, installed, tc):
    check(tc)
    assert len(feeds.asked) == 2
    for q in feeds.asked:
        sent = dict(q.header_items())
        assert sent['User-agent'] == 'archeus', sent
        assert set(sent) == {'User-agent', 'Accept'} and q.data is None


def test_a_failed_check_keeps_the_last_good_result_and_says_why(feeds, installed, tc):
    check(tc)
    good = rows(tc)['claude_code']
    feeds.npm = feeds.pypi = urllib.error.URLError('getaddrinfo failed for /secret/path')
    check(tc)
    for name, newest in (('claude_code', '2.1.300'), ('archeus', '2.9.0')):
        row = rows(tc)[name]
        assert (row['newest'], row['state']) == (newest, 'update_available'), row
        assert row['status'] == ('update available; the last check could not reach the '
                                 'release list'), row['status']
    assert rows(tc)['claude_code']['checked_at'] == good['checked_at']
    assert 'secret' not in json.dumps(rows(tc))


def test_a_failure_with_nothing_stored_is_could_not_check(feeds, installed, tc):
    feeds.pypi = urllib.error.URLError('down')
    check(tc)
    row = rows(tc)['archeus']
    assert (row['state'], row['newest'], row['checked_at']) == ('check_failed', None, None)
    assert row['status'] == 'could not check: the release list could not be reached'


@pytest.mark.parametrize('answer', ['<img src=x onerror=alert(1)>', '9' * 500, '9.9.9<b>',
                                    '9.9.9\n\x1b[2J', '', None])
def test_an_answer_that_is_no_plain_version_is_refused(feeds, installed, tc, answer):
    check(tc)
    feeds.npm = feeds.pypi = answer
    check(tc)
    for name, newest in (('claude_code', '2.1.300'), ('archeus', '2.9.0')):
        row = rows(tc)[name]
        assert row['newest'] == newest, row
        assert row['status'] == ('update available; the last check got an answer with no '
                                 'plain version'), row['status']


def test_a_cache_already_holding_junk_is_not_shown(feeds, installed, tc):
    with open(versions._self_cache_path(), 'w') as f:
        json.dump({'latest': '<script>', 'fetched': 5}, f)
    row = rows(tc)['archeus']
    assert row['newest'] is None and '<' not in json.dumps(row)


def test_two_checks_at_once_make_one_request(feeds, installed, tc):
    feeds.gate = threading.Event()
    out = []
    both = [threading.Thread(target=lambda: out.append(check(tc).status)) for _ in range(2)]
    for t in both:
        t.start()
    threading.Event().wait(1.0)         # both requests are in Core
    feeds.gate.set()
    for t in both:
        t.join(20)
    assert out == [200, 200]
    assert sorted(q.full_url for q in feeds.asked) == sorted([NPM, PYPI])


def test_a_check_past_its_deadline_answers_and_says_it_is_still_running(feeds, installed, tc,
                                                                        monkeypatch):
    monkeypatch.setattr(updates, 'DEADLINE_S', 0.2)
    feeds.gate = threading.Event()
    try:
        r = check(tc)
        assert r.status == 200 and r.json()['checking'] is True
        assert tc.http('GET', '/v1/updates').json()['checking'] is True
    finally:
        feeds.gate.set()
        updates.wait(10)


def test_an_observe_only_device_cannot_start_a_check(feeds, installed, tc):
    code = tc.http('POST', '/v1/devices/launch/code', body={'scopes': ['observe']}).json()['code']
    token = request(tc.base_url, 'POST', '/v1/devices/launch/redeem',
                    body={'code': code, 'platform': 'web'}).json()['token']
    assert tc.http('GET', '/v1/updates', token=token).status == 200
    r = check(tc, token=token)
    assert (r.status, r.json()['error']) == (403, 'scope_required')
    assert feeds.asked == []


def test_an_installed_version_newer_than_the_newest_known_is_not_an_update(feeds, installed, tc):
    feeds.npm, feeds.pypi = '2.1.100', '2.1.9'
    check(tc)
    got = rows(tc)
    for name in ('archeus', 'claude_code'):
        assert (got[name]['state'], got[name]['status']) == ('up_to_date', 'up to date'), got[name]


def test_a_tool_that_is_not_installed_is_not_outdated(feeds, installed, tc):
    installed['claude'] = None
    check(tc)
    got = rows(tc)
    for name in ('claude_code', 'codex'):
        assert (got[name]['state'], got[name]['installed'], got[name]['command']) == (
            'not_installed', None, None), got[name]


def test_the_codex_version_is_asked_once_per_binary(tmp_path, monkeypatch):
    exe = tmp_path / 'codex'
    exe.write_text('x')
    ran = []
    monkeypatch.setattr(proc, 'run', lambda argv, **kw: ran.append(argv) or type(
        'R', (), {'stdout': 'codex-cli 0.48.0\n'}))
    assert [updates._codex_version(str(exe)) for _ in range(2)] == ['0.48.0'] * 2
    assert ran == [[str(exe), '--version']]
