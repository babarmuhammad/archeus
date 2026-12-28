"""fyq1836: adding a folder in the terminal. When Core asks this client's PIN after `F`, the
terminal asks for it and sends the same folder again. The prompt covers the status line, so the
prompt itself says why, whole, at any width.

The folder is a made-up local name, and Core is a stand-in: nothing is looked at."""
import os

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui.client import CoreError
from archeus.core.application import authorization, world

from test_fyq1453_tui_pairing import base_answers, make_app

PROJECT = {'id': 'p1', 'name': 'one', 'version': 3, 'root_paths': ['work'], 'repositories': [],
           'hidden_at': None, 'workspace_id': 'w1', 'resource_preferences': {},
           'session_defaults': {}}


@pytest.mark.parametrize('width', [60, 80, 100])
def test_add_folder_asks_the_pin_and_the_prompt_says_why(width):
    answers = base_answers()
    answers[endpoints.get_project('p1')] = PROJECT
    app, core = make_app(answers)
    app.size = lambda: (width, 40)
    bodies, why = [], authorization.NEEDS_PIN + world.SIGNS_IN

    def post(path, body):
        assert path == endpoints.add_project_folder('p1')
        bodies.append(dict(body))
        if body.get('step_up') != '482913':
            raise CoreError(422, 'guard_failed', {'reason': why})
        return {}
    core.post = post

    def type_(text):
        for c in text:
            app.handle(('char', c))
        app.handle(('enter',))
    app.route = {'view': 'world', 'project': 'p1'}
    app.frame()
    app.handle(('char', 'F'))
    type_('other')
    app.handle(('char', 'y'))
    assert app.mode['kind'] == 'prompt' and app.mode['act']['fields'][0][0] == 'step_up'
    shown = ' '.join(' '.join(app.frame()).split())
    assert 'Refused: ' + why in shown, shown
    assert '\u2019s PIN (step-up)' in shown and len(app.frame()) <= 40
    type_('482913')
    assert app.mode is None
    assert [b.get('step_up') for b in bodies] == [None, '482913']
    assert {b['path'] for b in bodies} == {os.path.expanduser('other')}
