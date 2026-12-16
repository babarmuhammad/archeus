"""Input guards and small defects from the Qwen T-2797..T-2809 triage (fyq1643).

Each test is red on the base commit (6350d681f) and green after the fix. Rows
that are not covered here (owner decisions, rows already handled elsewhere, rows
outside this card's files) are listed in the commit body, not pinned.
"""

import io
import json
import os
import stat
import urllib.error
from types import SimpleNamespace

import pytest

from claude_sessions import accounts, ccsettings, config, events, gateway, gui
from claude_sessions import gui_api, hooks, lessons, memory, outputstyles, worklog
from claude_sessions import conventions


# ── T-2801 F2: a malformed count_tokens body is the client's 400, not a 500 ──

class _Rfile:
    def __init__(self, data):
        self.data = data

    def read(self, n):
        return self.data[:n]


def _handler(body, path='/v1/messages'):
    h = gateway._Handler.__new__(gateway._Handler)
    h.path = path
    h.headers = {'Content-Length': str(len(body))}
    h.rfile = _Rfile(body)
    h.wfile = io.BytesIO()
    h.statuses = []
    h.send_response = h.statuses.append
    h.send_header = lambda *a: None
    h.end_headers = lambda: None
    return h


def _open_gateway(monkeypatch):
    monkeypatch.setattr(gateway._proxy, 'guard', lambda h, key, marker, label: True)
    monkeypatch.setattr(gateway, '_marker_path', lambda: '/marker')
    monkeypatch.setattr(gateway._Handler, '_profile', lambda self: {
        'id': 'p1', 'gateway_target_base_url': 'https://models.example.test/v1'})


def test_count_tokens_with_a_non_text_system_is_a_client_error(monkeypatch):
    _open_gateway(monkeypatch)
    h = _handler(b'{"model": "m", "system": 5, "messages": []}', '/v1/messages/count_tokens')
    h.do_POST()
    assert h.statuses[-1] == 400


# ── T-2801 F5: the 400 for a malformed body does not echo a credential ──

def test_malformed_message_error_does_not_echo_a_key(monkeypatch):
    _open_gateway(monkeypatch)

    def boom(body):
        raise ValueError('bad part sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUV')
    monkeypatch.setattr(gateway, 'to_openai_request', boom)
    h = _handler(b'{"model": "m", "messages": []}')
    h.do_POST()
    assert h.statuses[-1] == 400
    assert b'sk-ant-api03' not in h.wfile.getvalue()


# ── T-2801 F6: one POST translates the body once ──

def test_one_messages_post_translates_the_body_once(monkeypatch):
    _open_gateway(monkeypatch)
    real = gateway.to_openai_request
    calls = []

    def counting(body):
        calls.append(1)
        return real(body)
    monkeypatch.setattr(gateway, 'to_openai_request', counting)

    class _Stop:
        def open(self, req, timeout=None):
            raise urllib.error.URLError('stub upstream')
    monkeypatch.setattr(gateway, '_OPENER', _Stop())
    body = json.dumps({'model': 'm', 'messages': [{'role': 'user', 'content': 'hi'}]}).encode()
    h = _handler(body)
    h.do_POST()
    assert len(calls) == 1


# ── T-2797 F2: a blank key on a stored URL that had a trailing slash keeps the key ──

def test_blank_key_on_a_stored_url_with_a_trailing_slash_keeps_the_key():
    prev = {'id': 'p1', 'name': 'n', 'kind': 'generic', 'base_url': 'https://old.example/',
            'api_key': 'KEY-1', 'gateway_target_base_url': '', 'gateway_target_api_key': '',
            'port': 9001}
    body = {'id': 'p1', 'name': 'n', 'kind': 'generic',
            'base_url': 'https://old.example/', 'api_key': ''}
    assert gui._clean_profile(body, prev)['api_key'] == 'KEY-1'


# ── T-2801 F3: a non-text dir on add is refused, not a 500 ──

def _accounts_stubs(monkeypatch, roster=()):
    saved = []
    monkeypatch.setattr(config, 'load_settings', lambda: {'accounts': list(roster)})
    monkeypatch.setattr(config, 'save_settings', lambda s: saved.append(s) or True)
    monkeypatch.setattr(config, 'add_dir_ok', lambda d: True)
    return saved


def test_claude_account_add_with_a_non_text_dir_is_refused(monkeypatch):
    saved = _accounts_stubs(monkeypatch)
    out = gui_api.call(gui_api.api_accounts_post, {}, {'action': 'add', 'name': 'x', 'dir': 5})
    assert out['ok'] is False
    assert saved == []


def test_harness_account_add_with_a_non_text_dir_is_refused(monkeypatch):
    _accounts_stubs(monkeypatch)
    out = gui_api.call(gui_api.api_accounts_post, {}, {'action': 'add', 'name': 'x',
                                                       'dir': 5, 'hid': 'codex'})
    assert out['ok'] is False


# ── T-2801 F4: a non-text dir on the terminal endpoint is not a 500 ──

def test_terminal_with_a_non_text_dir_is_refused(monkeypatch):
    monkeypatch.setattr(gui_api._harnesses, 'login_argv', lambda hid: ['claude'])
    monkeypatch.setattr(gui_api._proc, 'spawn_terminal', lambda *a, **k: (None, 'stub'))
    out = gui_api.call(gui_api.api_accounts_terminal, {}, {'dir': 5})
    assert out['ok'] is False


# ── T-2799 F3: the GUI add refuses 'default' and a name already in the roster ──

@pytest.mark.parametrize('name', ['default', 'work'])
def test_claude_account_add_refuses_default_and_an_existing_name(monkeypatch, tmp_path, name):
    saved = _accounts_stubs(monkeypatch, roster=[{'name': 'work', 'dir': str(tmp_path / 'w')}])
    out = gui_api.call(gui_api.api_accounts_post, {}, {
        'action': 'add', 'name': name, 'dir': str(tmp_path / 'new')})
    assert out['ok'] is False
    assert saved == []


# ── T-2799 F5: two accounts cannot share one credential home ──

def test_claude_account_add_refuses_a_dir_another_account_uses(monkeypatch, tmp_path):
    shared = str(tmp_path / 'shared')
    saved = _accounts_stubs(monkeypatch, roster=[{'name': 'work', 'dir': shared}])
    out = gui_api.call(gui_api.api_accounts_post, {}, {'action': 'add', 'name': 'home2',
                                                       'dir': shared})
    assert out['ok'] is False
    assert saved == []


def test_claude_account_add_refuses_the_default_home(monkeypatch, tmp_path):
    default = str(tmp_path / 'default-home')
    monkeypatch.setattr(accounts, '_default_dir', lambda: default)
    saved = _accounts_stubs(monkeypatch)
    out = gui_api.call(gui_api.api_accounts_post, {}, {'action': 'add', 'name': 'home2',
                                                       'dir': default})
    assert out['ok'] is False
    assert saved == []


# ── T-2799 F6: lesson confidence is read through the shared guard ──

@pytest.mark.parametrize('conf', ['0.9', None])
def test_lessons_get_returns_a_numeric_confidence(monkeypatch, conf):
    mem = {'entities': [
        {'type': 'lesson', 'id': 'a', 'status': 'pending', 'confidence': conf},
        {'type': 'lesson', 'id': 'b', 'status': 'pending', 'confidence': 0.5}]}
    monkeypatch.setattr(gui_api, '_known_project', lambda raw: '/p')
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: 'f')
    monkeypatch.setattr(memory, 'load_memory', lambda *a: mem)
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    out = gui_api.call(gui_api.api_lessons_get, {'path': '/p', 'enc': 'e', 'cfgdir': None}, None)
    assert all(isinstance(r['confidence'], (int, float)) for r in out['lessons'])


def test_merging_a_duplicate_with_a_text_confidence_does_not_raise(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    mem = {'session_counter': 3, 'entities': [
        {'type': 'lesson', 'id': 'lesson:old:0', 'name': 'n', 'kind': 'decision',
         'status': 'pending', 'summary': 'use pytest for every new test module',
         'confidence': '0.9'}]}
    new = [{'title': 't', 'summary': 'use pytest for every new test module', 'kind': 'decision',
            'confidence': 0.5, 'files': []}]
    assert lessons.merge_lessons(mem, new, 'sid2') == 0


# ── T-2798 F8 (remainder): an approve text is capped at lesson-summary length ──

def test_convention_approve_refuses_a_text_longer_than_a_lesson_summary(monkeypatch):
    called = []
    monkeypatch.setattr(conventions, 'approve_convention_status',
                        lambda text, cfgdir=None: called.append(text) or (True, True))
    out = gui_api.call(gui_api.api_conventions_approve, {}, {'text': 'x' * 301})
    assert out['ok'] is False
    assert called == []


# ── T-2797 F6: a file swapped for a link after the check is not read ──

def test_style_read_refuses_a_path_that_became_a_link_after_the_check(tmp_path, monkeypatch):
    p = tmp_path / 'style.md'
    p.write_text('---\nname: x\n---\nbody\n', encoding='utf-8')
    real_lstat = os.lstat
    target = os.path.normcase(str(p))

    def lstat(path):
        if os.path.normcase(str(path)) == target:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777, st_ino=0, st_dev=0)
        return real_lstat(path)
    monkeypatch.setattr(os.path, 'islink', lambda path: False)   # the check ran before the swap
    monkeypatch.setattr(os, 'lstat', lstat)
    assert outputstyles._parse(str(p)) is None


# ── T-2798 F9: two projects' worklog refusals name the project ──

def test_two_projects_worklog_refusals_name_different_projects(tmp_path, monkeypatch):
    details = []
    monkeypatch.setattr(events, 'record', lambda *a, **kw: details.append(kw.get('detail')))
    monkeypatch.setattr(worklog, 'save_worklog', lambda p, e: False)
    monkeypatch.setattr(worklog, 'load_worklog', lambda p: [{'ended_at': '2000-01-01T00:00:00Z'}])
    monkeypatch.setattr(worklog, '_fresh', lambda entries, *a: [])
    for name in ('proj-a', 'proj-b'):
        proj = tmp_path / name
        proj.mkdir()
        path = worklog.worklog_path(str(proj))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write('[]')
        worklog.apply_ttl(str(proj))
    assert len(details) == 2
    assert details[0] != details[1]
    assert str(tmp_path) not in ' '.join(details)


# ── T-2798 F10: a list given for a json setting is 'expected a JSON object' ──

def test_json_setting_given_a_list_says_expected_a_json_object():
    assert ccsettings._coerce('json', (), [{'a': 1}]) == (False, 'expected a JSON object')


# ── T-2799 F2: a hook that failed to save on one account is not reported as added ──

def test_add_hook_reports_failure_when_one_account_write_fails(tmp_path, monkeypatch):
    dirs = [(None, str(tmp_path / 'a')), (None, str(tmp_path / 'b'))]
    monkeypatch.setattr(hooks, 'account_dirs', lambda: dirs)
    monkeypatch.setattr(hooks, '_save', lambda s, d: d.endswith('a'))
    monkeypatch.setattr(hooks, '_unreadable', lambda d: False)
    ok, _msg = hooks.add_hook('Stop', 'echo x')
    assert ok is False
