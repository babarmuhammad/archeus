"""fyq1704: a Core answer of another shape (a TUI left open across a Core update) is said in
one line; it does not end the program, offers no command for what was not read, and a later
good answer draws as usual.
"""
import logging

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style
from claude_sessions import render, term

LINE = 'unexpected answer from Core. Any key asks again.'
CHAT = endpoints.list_messages('primary')
MESSAGE = {'id': 'msg_1', 'author': 'user', 'text': 'hello there', 'created_at': None}
HARNESS = {'id': 'harness_one', 'installed': True, 'execution': True, 'calls': True}
MISSION = {'id': 'msn_1', 'title': 'Fix it', 'state': 'EXECUTING', 'version': 1,
           'objective': 'the objective text'}


class _Core:
    def __init__(self):
        self.answers = {
            endpoints.sync(): {'client': {'scopes': ['control', 'approve', 'admin']}},
            endpoints.attention_items(): {'count': 0, 'items': []},
            endpoints.list_missions(): {'missions': []},
            CHAT: {'messages': [MESSAGE]}}

    def get(self, path):
        return self.answers.get(path), 5

    def post(self, path, body):
        return {}


def _app(route=None, **answers):
    core = _Core()
    core.answers.update(answers)
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 60), stream=False)
    app.signal('stream_open')
    if route:
        app.go(route)
    return app, core


def _frame(app):
    return '\n'.join(app.frame())


def _keys(app):
    return [a['key'] for a in app.actions()]


BAD = {
    'chat': ({'view': 'now'}, CHAT, {'items': []}, {'messages': [MESSAGE]}, 'hello there', None),
    'control': ({'view': 'control', 'section': 'resources'}, endpoints.list_harnesses(),
                {'harnesses': [HARNESS]}, {'harnesses': [dict(HARNESS, models=[])]},
                'harness_one', None),
    'mission': ({'view': 'object', 'kind': 'mission', 'id': 'msn_1', 'tab': 'outcome'},
                endpoints.get_mission('msn_1'), {'id': 'msn_1', 'title': 'Fix it'}, MISSION,
                'the objective text', 'S'),
}


@pytest.mark.parametrize('name', BAD)
def test_a_body_of_another_shape_is_one_line_and_a_later_good_body_draws(name, caplog):
    route, path, bad, good, expected, key = BAD[name]
    app, core = _app(route, **{path: bad})
    core.answers.setdefault(endpoints.list_accounts(), {'accounts': []})
    with caplog.at_level(logging.ERROR, logger='archeus'):
        text = _frame(app)
        assert LINE in text
        assert key is None or key not in _keys(app)
        assert [r for r in caplog.records if r.exc_info], 'the error is in the log'
    core.answers[path] = good
    app.handle(('char', 'j'))           # any key: the answer is read again
    text = _frame(app)
    assert expected in text and LINE not in text
    if key:
        assert key in _keys(app)


def test_the_loop_goes_on_to_another_screen(monkeypatch):
    app, _core = _app(**{CHAT: {}})
    keys, shown = ['2', 'q'], []
    for name in ('screen_init', 'screen_restore'):
        monkeypatch.setattr(render, name, lambda: None)
    monkeypatch.setattr(term, 'kbhit', lambda: True)
    monkeypatch.setattr(term, 'key_event', lambda: ('char', keys.pop(0)))
    monkeypatch.setattr(term, 'restore', lambda: None)
    monkeypatch.setattr(A, 'show', lambda lines, live: shown.append('\n'.join(lines)))
    A.run(app, live=False)
    assert LINE in shown[0] and LINE not in shown[1] and '[2 Work]' in shown[1]


def test_an_unread_item_does_not_hide_the_approval_beside_it():
    items = [{'kind': 'mission'},
             {'kind': 'approval', 'state': 'PENDING', 'ref': {'id': 'apr_1'}}]
    approval = {'kind': 'action', 'state': 'PENDING', 'eligible': True, 'version': 1,
                'expires_at': '2027-01-01T00:00:00Z', 'action_hash': 'hash-one'}
    app, _core = _app({'view': 'attention'}, **{
        endpoints.attention_items(): {'count': 2, 'items': items},
        endpoints.get_approval('apr_1'): approval})
    text = _frame(app)
    assert LINE in text and 'hash-one' in text
    assert _keys(app) == ['A', 'R']


def test_an_unread_conversation_does_not_hide_what_needs_the_person():
    items = [{'kind': 'mission', 'state': 'PLANNING', 'ref': {'id': 'msn_1'},
              'reason': 'which branch?'}]
    app, _core = _app(**{endpoints.attention_items(): {'count': 1, 'items': items}, CHAT: {}})
    text = _frame(app)
    # the message command needs nothing from the unread body, and the screen names it
    assert 'which branch?' in text and LINE in text and 'M' in _keys(app)


def test_a_chat_approval_without_its_hash_offers_no_button():
    message = dict(MESSAGE, cards=[{'type': 'approval', 'ref': {'kind': 'approval',
                                                              'id': 'apr_1'}}])
    app, _core = _app(**{CHAT: {'messages': [message]},
                         endpoints.get_approval('apr_1'): {'kind': 'action', 'state': 'PENDING',
                                                           'eligible': True, 'version': 1}})
    text = _frame(app)
    assert LINE in text and 'A' not in _keys(app)


def test_an_approval_card_without_its_version_offers_no_button():
    approval = {'kind': 'action', 'state': 'PENDING', 'eligible': True, 'action_hash': 'hash-one',
                'expires_at': '2027-01-01T00:00:00Z'}
    app, _core = _app({'view': 'object', 'kind': 'approval', 'id': 'apr_1'},
                      **{endpoints.get_approval('apr_1'): approval})
    text = _frame(app)
    assert LINE in text and 'A' not in _keys(app)


@pytest.mark.parametrize('body', [['x'], {'client': ['x']}, {'client': {'scopes': 3}}])
def test_an_unread_scope_list_is_not_said_to_lack_the_scope(body):
    app, _core = _app(**{endpoints.sync(): body})
    _frame(app)
    app.handle(('char', 'M'))
    assert app.status[0] == 'What this client may do could not be read; nothing was sent.'


def test_the_top_line_and_the_command_line_read_other_shapes_as_unknown():
    app, _core = _app(**{endpoints.attention_items(): ['x'], endpoints.digest(): ['x'],
                         endpoints.list_missions(): {'missions': [{'title': 'no id'}]}})
    assert 'unknown attention' in _frame(app)
    app.read(endpoints.list_projects())
    app.handle(('char', ':'))
    assert 'Go to Now' in _frame(app)


@pytest.mark.parametrize('stop', [KeyboardInterrupt, SystemExit])
def test_an_interrupt_while_a_screen_is_built_still_ends_the_program(stop, monkeypatch):
    app, core = _app()

    def get(path):
        raise stop()
    monkeypatch.setattr(core, 'get', get)
    with pytest.raises(stop):
        app.frame()
