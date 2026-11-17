"""R52 probes for claude_sessions/failover.py, claude_sessions/proxy_base.py and the
config-dir and account selection in claude_sessions/config.py and accounts.py.

Strict xfails name the source line they fail on:
  proxy_base.py:136  claim_spawn trusts a finite "started" far in the future, so a
                     dead claim is never stale after a clock step back
  proxy_base.py:326  guard exempts the readiness path from the key check for every
                     method, so a keyless POST there reaches passthrough with the key
  proxy_base.py:328  the bearer scheme is matched case-sensitively, so "bearer" is refused
  config.py:914-915 a whitespace-only claude_config_dir setting is used as the dir
  accounts.py:43    a roster entry whose dir is whitespace is listed as an account

Everything else is a pinned branch that no existing test names. No socket is opened,
no process is started, and every lock file lives under tmp_path.
"""

import io
import json
import os
from email.message import Message
from types import SimpleNamespace

import pytest

from claude_sessions import accounts
from claude_sessions import config as _c
from claude_sessions import failover
from claude_sessions import proxy_base

PORT = 20152
GOOD_HOST = '127.0.0.1:%d' % PORT
MARKER = '/__archeus_failover-r52__/health'


@pytest.fixture(autouse=True)
def _pin_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)


def _headers(pairs):
    m = Message()
    for k, v in pairs:
        m[k] = v
    return m


class _Req:
    """A request as the guard sees it: headers, path, method and the server port."""

    def __init__(self, pairs, path='/v1/messages', command='POST'):
        self.headers = _headers(pairs)
        self.path = path
        self.command = command
        self.server = SimpleNamespace(server_address=('127.0.0.1', PORT))
        self.rfile = io.BytesIO()
        self.wfile = io.BytesIO()
        self.close_connection = False
        self.code = None

    def send_response(self, code):
        self.code = code

    def send_header(self, *_a):
        pass

    def end_headers(self):
        pass


def _guard(pairs, key='k', path='/v1/messages', command='POST'):
    req = _Req(pairs, path=path, command=command)
    return proxy_base.guard(req, key, MARKER, 'failover'), req


def _lock_path(name):
    return os.path.join(os.path.dirname(_c.settings_file), '%s.lock' % name)


@pytest.mark.xfail(strict=True, reason='proxy_base.py:136 a claim with a finite future "started" never goes stale')
def test_a_claim_started_far_in_the_future_is_taken_over_once_its_pid_is_dead(monkeypatch):
    d = proxy_base.Daemon('failover-r52', '--failover-serve')
    with open(_lock_path(d.name), 'w', encoding='utf-8') as f:
        json.dump({'pid': 999999, 'port': PORT, 'started': 2e9, 'claim': True}, f)
    monkeypatch.setattr(proxy_base, 'pid_alive', lambda pid: False)
    assert d.claim_spawn(PORT) is True


@pytest.mark.xfail(strict=True, reason='proxy_base.py:326 the key check is skipped for the readiness path on every method, so a keyless POST is forwarded with the profile key (failover.py:270-273)')
def test_a_keyless_post_to_the_readiness_path_is_refused_not_forwarded_with_the_key():
    ok, req = _guard([('Host', GOOD_HOST)], key='k', path=MARKER, command='POST')
    assert ok is False
    assert req.code == 403


@pytest.mark.xfail(strict=True, reason='proxy_base.py:328 removeprefix("Bearer ") is case-sensitive; RFC 9110 makes the scheme case-insensitive')
def test_a_bearer_scheme_in_lowercase_is_accepted_as_rfc_9110_requires():
    ok, _req = _guard([('Host', GOOD_HOST), ('Authorization', 'bearer k')])
    assert ok is True


@pytest.mark.xfail(strict=True, reason='config.py:914-915 the setting is not stripped, so a blank value is used as the config dir (the env value is stripped at :913)')
def test_a_whitespace_only_config_dir_setting_falls_back_to_the_default(monkeypatch):
    monkeypatch.setattr(_c, 'load_settings', lambda: {'claude_config_dir': '   '})
    assert _c.get_config_dir() == os.path.join(_c._USERPROFILE, '.claude')


@pytest.mark.xfail(strict=True, reason='accounts.py:43 a whitespace-only roster dir is truthy, so it is listed as an account')
def test_a_roster_account_with_a_blank_dir_is_not_listed(monkeypatch):
    s = {'accounts': [{'name': 'blank', 'dir': '   '}]}
    assert [name for name, _d, _a in accounts._accounts(s)] == ['default']


def test_a_relative_config_dir_from_the_environment_resolves_against_the_cwd(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', 'acct-rel')
    got = _c.get_config_dir()
    assert os.path.isabs(got)
    assert got == os.path.abspath('acct-rel')


def test_a_lock_file_holding_a_json_list_reads_as_no_lock(tmp_path):
    d = proxy_base.Daemon('failover-r52', '--failover-serve')
    with open(_lock_path(d.name), 'w', encoding='utf-8') as f:
        f.write('[1, 2]')
    assert d.read_lock() is None


def test_a_json_array_body_is_passed_through_unchanged_without_a_failover_attempt(monkeypatch):
    sent = []
    h = object.__new__(failover._Handler)
    h.headers = _headers([])
    h.path = '/v1/messages'
    monkeypatch.setattr(failover._Handler, '_profile', lambda self: {'id': 'p'})
    monkeypatch.setattr(failover._Handler, '_passthrough', lambda self, body: sent.append(body))
    for body in (b'[1, 2]', b'"model"', b'null'):
        h._failover(body)
    assert sent == [b'[1, 2]', b'"model"', b'null']


def test_a_non_numeric_port_argument_is_refused_before_anything_binds(monkeypatch):
    monkeypatch.setattr(_c, 'provider_profile', lambda pid, s=None: {'id': 'p', 'name': 'n'})
    monkeypatch.setattr(_c, 'provider_upstream', lambda prof: 'https://up.invalid')

    def no_bind(*_a, **_k):
        raise AssertionError('bound a port for a refused argument')

    monkeypatch.setattr(failover, 'make_server', no_bind)
    assert failover.serve_cli('not-a-port', 'p') == 1


def test_a_log_past_the_size_cap_is_restarted_by_the_next_line(tmp_path):
    p = failover.log_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('x' * (failover._LOG_MAX + 1))
    failover._emit('new line')
    with open(p, encoding='utf-8') as f:
        assert f.read() == 'new line\n'
