"""Inventory row 48: a worktree's review in the terminal."""
from archeus.cli._api import endpoints

from .conftest import press
from .test_fyq1791_worktrees import DIFF, LIST
from .test_session_record import _app, _text

FINDING = {'file': 'a.py', 'line': 3, 'severity': 'high', 'category': 'bug', 'confidence': 90,
           'summary': 'Off by one\x1b[2J', 'detail': 'The last row is lost.'}
DONE = {'at': '2026-12-24T00:00:00Z', 'head': 'abc', 'moved': False, 'findings': [FINDING],
        'summary': '1 problem found. A model\u2019s opinion: check each before acting on it.',
        'notes': ['The text of 1 file was sent.']}


def _at(review):
    return _app({'view': 'world', 'project': 'prj_1', 'trees': 'repo_1', 'tree': 't2'}, **{
        endpoints.repository_worktrees('repo_1'): LIST,
        endpoints.repository_worktree_diff('repo_1', tree='t2', of='working'):
            dict(DIFF, review=review)})


def _acts(app):
    return {a['label']: a for a in app.actions()}


def test_the_action_is_offered_and_the_findings_are_read():
    app = _at({'state': 'ok', 'says': '', 'at': 'x', 'review': DONE, 'withheld': None})
    text = _text(app)
    for said in ('1 problem found', 'high \u00b7 bug \u00b7 confidence 90 \u00b7 a.py:3',
                 'Off by one', 'The last row is lost.', 'The text of 1 file was sent.'):
        assert said in text, said
    assert '\x1b[2J' not in text
    act = _acts(app)['Review these changes']
    assert act['key'] == 'V' and act['scope'] == 'control' and not act['disabled']
    assert [a['key'] for a in app.actions()].count('V') == 1


def test_asked_and_working_and_a_state_are_said():
    app = _at({'state': 'pending', 'says': 'Asked. Archeus is working on it.', 'at': 'x',
               'review': None, 'withheld': None})
    assert 'Asked. Archeus is working on it.' in _text(app)
    assert _acts(app)['Review these changes']['disabled']
    app = _at({'state': 'capped', 'says': 'Ask again tomorrow.', 'at': 'x', 'review': DONE, 'withheld': None})
    text = _text(app)
    assert 'Ask again tomorrow.' in text and 'The review before that:' in text


def test_the_key_asks_for_the_comparison_on_screen():
    app, posts = _at(None), []
    app.core.post = lambda path, body: posts.append((path, body)) or {}
    press(app, 'V')
    (path, body), = posts
    assert path == endpoints.review_worktree('repo_1')
    assert (body['tree'], body['of']) == ('t2', 'working') and body['idempotency_key']
