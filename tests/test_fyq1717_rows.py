"""pv20-fyq1717: six small defects found by reviewers."""
import builtins
import json
import os
import shlex

import pytest

from archeus.api import server
from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style
from archeus.harnesses import sessions
from claude_sessions import paths, pi
from tools import check

# ── automation actions read the version while the screen is built ────────────


class _Core:
    def __init__(self, automations):
        self.posts = []
        self.answers = {
            endpoints.sync(): {'client': {'scopes': ['control', 'approve', 'admin']}},
            endpoints.attention_items(): {'count': 0, 'items': []},
            endpoints.list_missions(): {'missions': []},
            endpoints.list_automations(): {'automations': automations}}

    def get(self, path):
        return self.answers.get(path), 5

    def post(self, path, body):
        self.posts.append(body)
        return {}


def _automation(i, **over):
    a = {'id': 'aut_%d' % i, 'name': 'rule %d' % i, 'state': 'ENABLED', 'version': i,
         'trigger': {}, 'template': {}}
    a.update(over)
    return a


def _screen(automations):
    core = _Core(automations)
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 60), stream=False)
    app.signal('stream_open')
    app.go({'view': 'control', 'section': 'automations'})
    text = '\n'.join(app.frame())
    return text, app, core


def test_an_automation_without_a_version_offers_no_command():
    bad = _automation(1)
    del bad['version']
    text, app, _core = _screen([bad])
    assert 'unexpected answer from Core' in text
    assert not [a for a in app._doc.acts + [x for ln in app._doc.lines for x in ln['acts']]
                if a['ident'].endswith('aut_1')]


def test_each_automation_sends_its_own_version():
    _text, app, core = _screen([_automation(1), _automation(7)])
    acts = [x for ln in app._doc.lines for x in ln['acts']]
    for act in acts:
        act['run']('k', {})
    assert [p['expected_version'] for p in core.posts] == [1, 1, 7, 7]


# ── a static file that cannot be read ────────────────────────────────────────


def test_an_index_that_cannot_be_read_is_not_found(tmp_path):
    os.mkdir(tmp_path / 'index.html')       # open() raises PermissionError or IsADirectoryError
    with pytest.raises(server.Refused) as e:
        server.Static(str(tmp_path)).index()
    assert (e.value.status, e.value.code, e.value.detail) == (404, 'not_found', {})


def test_a_root_file_that_cannot_be_read_is_not_found(tmp_path):
    os.mkdir(tmp_path / 'sw.js')
    with pytest.raises(server.Refused) as e:
        server.Static(str(tmp_path)).root_file('sw.js')
    assert (e.value.status, e.value.code, e.value.detail) == (404, 'not_found', {})


# ── a pi session that cannot be checked is not "gone" (Q353) ─────────────────


def _pi_store(tmp_path):
    home, cwd = tmp_path / 'home', str(tmp_path / 'work')
    d = home / 'sessions' / '--work--'
    d.mkdir(parents=True)
    (d / 'ts_ref1.jsonl').write_text(
        json.dumps({'type': 'session', 'id': 'ref1', 'cwd': cwd}) + '\n')
    return str(home), cwd, str(d)


def _deny(monkeypatch, module, name, target):
    real = getattr(module, name)

    def deny(path, *a, **kw):
        if os.path.normcase(str(path)) == os.path.normcase(target):
            raise PermissionError(13, 'denied')
        return real(path, *a, **kw)

    monkeypatch.setattr(module, name, deny, raising=False)


@pytest.mark.parametrize('which', ['root', 'folder', 'transcript'])
def test_pi_locate_refuses_to_call_an_unreadable_session_gone(tmp_path, monkeypatch, which):
    home, cwd, d = _pi_store(tmp_path)
    a = sessions.PiSessions()
    assert a.locate('ref1', home, cwd) is not None
    assert a.locate('ref2', home, cwd) is None              # not there: an answer
    if which == 'transcript':
        _deny(monkeypatch, builtins, 'open', os.path.join(d, 'ts_ref1.jsonl'))
    else:
        _deny(monkeypatch, os, 'listdir', d if which == 'folder' else os.path.join(home, 'sessions'))
    with pytest.raises(PermissionError):
        a.locate('ref1', home, cwd)
    folder = os.path.join(home, 'projects', paths.encode_component(cwd))
    if which != 'transcript':                              # the lists still skip it
        assert pi.projects(home) == [] and pi.scan(folder) == []


def test_pi_locate_on_a_home_with_no_sessions_is_not_there(tmp_path):
    assert sessions.PiSessions().locate('ref1', str(tmp_path), str(tmp_path)) is None


# ── check.py keeps the user's pytest options but the early stops ─────────────


@pytest.mark.parametrize('given,kept', [
    ('-x -q --exitfirst -k "a b"', ['-q', '-k', 'a b']),
    ('--maxfail=2 --maxfail 3 -p no:randomly', ['-p', 'no:randomly']),
    ('-xvs -qx -rxs --sw --stepwise --stepwise-skip', ['-vs', '-q', '-rxs']),
    ('-xk name', ['-k', 'name']),
])
def test_only_the_early_stop_options_are_removed(monkeypatch, given, kept):
    seen = []
    monkeypatch.setenv('PYTEST_ADDOPTS', given)
    monkeypatch.setattr(check, 'changed', lambda base: [])
    monkeypatch.setattr(check, 'run', lambda cmd, env=None, **kw: seen.append(env) or (0, 'ok'))
    assert check.main(['--base', 'x']) == 0
    assert shlex.split(seen[0]['PYTEST_ADDOPTS']) == kept
