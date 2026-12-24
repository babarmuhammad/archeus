"""fyq1798 in the terminal client: the Delete confirmation says which of two things
happens (Q485), and the sentence after it; control may add outside any project (Q490)."""

from archeus.cli._api import endpoints
from archeus.cli.tui import screens

from .conftest import press
from .test_acceptance import _StubApp
from .test_session_record import _session, _text

SAID = 'Removed this entry only. The conversation stays, because another entry uses it.'


def _app(**x):
    route = {'view': 'object', 'kind': 'session', 'id': 'ses_two'}
    s = _session('ses_two', title='Twice', version=3, **x)
    app = _StubApp({
        endpoints.get_session('ses_two'): s,
        endpoints.sync(): {'client': {'scopes': ['observe', 'control', 'admin'],
                                      'capabilities': {}}}})
    app.sent = []
    app.go(route)
    app.frame()
    return app


def _delete(app):
    return next(a for a in app._doc.acts if a['label'] == 'Delete')


def test_the_confirmation_says_which_of_the_two_will_happen():
    shared, alone = (_delete(_app(shared_conversation=v))['confirm'] for v in (True, False))
    assert 'Only this entry is removed' in shared and 'file on this computer is removed' not in shared
    assert 'file on this computer is removed' in alone


def test_the_answer_says_only_the_entry_went():
    app = _app(shared_conversation=True)

    def post(path, body):
        app.sent.append(body)
        app.core.data[endpoints.get_session('ses_two')] = _session(
            'ses_two', deleted_at='2026-12-24T00:00:00Z')
        return {'id': 'ses_two', 'only_entry': True}
    app.core.post = post
    press(app, 'D', 'y')
    app.frame()
    assert app.sent[0]['only_entry'] is True
    assert SAID == screens.ONLY_ENTRY and SAID in ' '.join(_text(app).split())


def test_a_hand_over_outside_every_project_asks_for_admin():
    scopes = [next(a['scope'] for a in _app(project_id=p)._doc.acts if a['label'] == 'Hand off')
              for p in (None, 'prj_one')]
    assert scopes == ['admin', 'control']
