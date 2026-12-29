"""fyq1815: both screens and the CLI give admin only on an explicit tick, with the warning
shown before the code is made, and say so on the code and in the device list."""
import pathlib
import re

from archeus.api import auth
from archeus.cli._api import endpoints
from archeus.cli.tui import present

from test_fyq1453_tui_pairing import base_answers, make_app, render, said

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOX = 'Give this device admin rights'


def _act(doc, key):
    return next(a for a in doc.acts if a['key'] == key)


def _flat(doc):
    return ' '.join(said(doc).split())


def test_the_box_is_unticked_and_the_default_start_asks_for_nothing_more():
    app, core = make_app(base_answers())
    doc = render(app)
    assert '[ ] ' + BOX in _flat(doc) and present.ADMIN_WARNING not in _flat(doc)
    _act(doc, 'P')['run']('k', {'name': 'phone', 'label': ''})
    assert 'scopes' not in core.posts[-1][1]


def test_ticked_warns_before_the_code_then_asks_by_name_once():
    app, core = make_app(base_answers())
    _act(render(app), 'G')['run']('k', {})
    doc = render(app)
    assert '[x] ' + BOX in _flat(doc) and present.ADMIN_WARNING in _flat(doc)
    assert not core.posts
    start = _act(doc, 'P')
    out = start['run']('k', {'name': 'phone', 'label': ''})
    assert core.posts[-1][1]['scopes'] == list(auth.SCOPES)
    start['done'](out, {})
    assert '[ ] ' + BOX in _flat(render(app))


def test_leaving_the_screen_unticks_the_box():
    app, _ = make_app(base_answers())
    _act(render(app), 'G')['run']('k', {})
    app.go({'view': 'world'})
    assert '[ ] ' + BOX in _flat(render(app))


def test_the_code_says_it_gives_admin():
    app, _ = make_app(base_answers())
    app.ui['pairing'] = {'code': 'ABCD', 'expires_in': 120, 'deadline': None, 'url': None,
                         'scopes': list(auth.SCOPES)}
    assert 'This code gives admin rights' in _flat(render(app))
    app.ui['pairing']['scopes'] = list(auth.PAIR_SCOPES)
    assert 'This code gives admin rights' not in _flat(render(app))


def test_the_device_list_says_which_paired_device_has_admin():
    def device(i, scopes):
        return {'id': i, 'name': i, 'client_type': 'spa', 'platform': 'web', 'origin': 'paired',
                'state': 'ACTIVE', 'scopes': scopes, 'capabilities': {'step_up': 'none'},
                'presence': {'state': 'absent', 'connections': 0}}
    answers = base_answers()
    answers[endpoints.list_devices()] = {'devices': [device('one', list(auth.SCOPES))]}
    app, _ = make_app(answers)
    assert 'has admin rights' in _flat(render(app))
    answers[endpoints.list_devices()] = {'devices': [device('two', ['observe'])]}
    app, _ = make_app(answers)
    assert 'has admin rights' not in _flat(render(app))


def test_the_cli_warns_when_admin_is_named(monkeypatch, capsys):
    from archeus.cli import main
    monkeypatch.setattr(main, '_running', lambda: {})
    monkeypatch.setattr(main, '_get', lambda *a: {'code': 'c', 'expires_in': 120, 'url': None,
                                                  'scopes': a[3]['scopes']})
    assert main.pair({'scopes': 'observe,admin'}) == 0
    assert present.ADMIN_WARNING in capsys.readouterr().out
    assert main.pair({'scopes': 'observe'}) == 0
    assert present.ADMIN_WARNING not in capsys.readouterr().out


def test_the_app_says_the_same_words():
    src = (ROOT / 'clients/app/src/surfaces/Control.tsx').read_text(encoding='utf-8')
    assert re.search(r"ADMIN_WARNING = '([^']*)'", src).group(1) == present.ADMIN_WARNING
    named = re.search(r"WITH_ADMIN[^=]*= \[([^\]]*)\]", src).group(1)
    assert re.findall(r"'(\w+)'", named) == list(auth.SCOPES)
