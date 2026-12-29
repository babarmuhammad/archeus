"""fyq1739 (Q452): a hook saved in several accounts names the ones that failed and the ones that
worked, in the terminal and in the GUI answer."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import gui_api, hooks

A = {'hooks': [{'type': 'command', 'command': 'echo alpha'}]}


@pytest.fixture
def one_refuses(monkeypatch, tmp_path):
    """Two accounts holding the same hook; the save into `second` is refused."""
    dirs = [(n, str(tmp_path / n)) for n in ('first', 'second')]
    for _n, d in dirs:
        os.mkdir(d)
        with open(os.path.join(d, 'settings.json'), 'w', encoding='utf-8') as f:
            json.dump({'hooks': {'Stop': [A]}}, f)
    monkeypatch.setattr(hooks, 'settings_path', os.path.join(dirs[0][1], 'settings.json'))
    monkeypatch.setattr(hooks, 'account_dirs', lambda: dirs)
    save = hooks._save
    monkeypatch.setattr(hooks, '_save',
                        lambda s, d=None: False if str(d).endswith('second') else save(s, d))
    return dirs


def _names_both(text):
    assert 'failed for second' in text and 'saved for first' in text, text


@pytest.mark.parametrize('api,body', [
    (gui_api.api_hooks_toggle, {'event': 'Stop', 'index': 0, 'enabled': False}),
    (gui_api.api_hooks_remove, {'event': 'Stop', 'index': 0, 'enabled': True})])
def test_the_gui_answer_names_both_accounts(one_refuses, api, body):
    got = api({}, body)
    assert got['ok'] is False
    _names_both(got['error'])


@pytest.mark.parametrize('choice', ['toggle', 'remove'])
def test_the_terminal_names_both_accounts(one_refuses, monkeypatch, choice):
    said = []
    monkeypatch.setattr(hooks, 'menu', lambda *a, **k: choice)
    monkeypatch.setattr(hooks, 'confirm', lambda *a, **k: True)
    monkeypatch.setattr(hooks, 'flash', lambda msg, ok=True, secs=0: said.append((msg, ok)))
    hooks._toggle_or_remove('on:Stop:0')
    ((msg, ok),) = said
    assert ok is False
    _names_both(msg)


def test_a_hand_written_hook_names_both_accounts(one_refuses):
    ok, err = hooks.add_hook('Stop', 'echo new')
    assert ok is False
    _names_both(err)


def test_a_template_install_names_both_accounts(one_refuses, monkeypatch):
    said = []
    monkeypatch.setattr(hooks, 'menu', lambda *a, **k: 'block-rm-rf')
    monkeypatch.setattr(hooks, '_pick_targets', lambda prompt: one_refuses)
    monkeypatch.setattr(hooks, 'flash', lambda msg, ok=True, secs=0: said.append((msg, ok)))
    hooks._add_template()
    ((msg, ok),) = said
    assert ok is False
    _names_both(msg)


def test_an_unreadable_settings_file_counts_as_failed(one_refuses):
    with open(os.path.join(one_refuses[1][1], 'settings.json'), 'w', encoding='utf-8') as f:
        f.write('{half written')
    got = gui_api.api_hooks_toggle({}, {'event': 'Stop', 'index': 0, 'enabled': False})
    assert got['ok'] is False
    _names_both(got['error'])


def test_the_page_shows_the_error_of_a_toggle_and_a_remove():
    with open(os.path.join(os.path.dirname(gui_api.__file__), 'web', 'app.js'),
              encoding='utf-8') as f:
        js = f.read()
    for name in ('hookToggle', 'hookRm'):
        body = js.split('async function %s(' % name)[1].split('\nasync function ')[0]
        assert 'r.error' in body, name
