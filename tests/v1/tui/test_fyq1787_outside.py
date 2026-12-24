"""Conversations started outside Archeus, in the terminal client. Core is a stub."""

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

LIST = {'view': 'control', 'section': 'sessions'}
FOUND = {'status': 'ok', 'next_offset': None, 'cut': True, 'deleted': 2, 'links': 0,
         'conversations': [
             {'ref': 'abc', 'title': 'Trim the sails', 'folder': '/work/one', 'folder_gone': False,
              'last_used': '2023-11-14T00:00:00Z', 'project_id': 'prj_1', 'project': 'one',
              'folder_unchecked': False, 'held_by': None},
             {'ref': 'def', 'title': '', 'folder': '/work/away', 'folder_gone': True,
              'last_used': '2023-11-13T00:00:00Z', 'project_id': None, 'project': None,
              'folder_unchecked': False, 'held_by': None},
             {'ref': 'ghi', 'title': 'Held', 'folder': 'Q:/team', 'folder_gone': False,
              'last_used': '2023-11-12T00:00:00Z', 'project_id': 'prj_1', 'project': 'one',
              'folder_unchecked': True, 'held_by': 'spare'}]}


def _app(scopes=('observe', 'control'), accounts=True):
    app = _StubApp({
        endpoints.list_accounts(): {'accounts': [
            {'id': 'acc_1', 'harness_id': 'claude_code', 'label': 'mine'}] if accounts else []},
        endpoints.list_sessions(): {'sessions': []},
        endpoints.outside_conversations('acc_1'): FOUND,
        endpoints.sync(): {'client': {'name': 'x', 'origin': 'local', 'scopes': list(scopes)},
                           'core': {'instance': 'i'}, 'floor_seq': 0, 'head_seq': 0}})
    app.sent = []

    def post(path, body):
        app.sent.append((path, body))
        return {'id': 'ses_1'}
    app.core.post = post
    app.go(LIST)
    app.frame()
    return app


def _text(app):
    app.frame()
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def _open(app):
    return next((a for a in app._doc.acts
                 if a['label'] == 'Conversations started outside Archeus'), None)


def test_choose_an_account_see_them_and_add_one():
    app = _app()
    app.execute(_open(app), {'account': 'mine'})
    said = _text(app)
    for words in ('Trim the sails', '/work/one', '(no title)', 'folder is no longer there',
                  'not complete', '2 more were deleted', 'under the account “spare”',
                  'it was not checked'):
        assert words in said, words
    adds = [a for x in app._doc.lines for a in x['acts'] if a['label'] == 'Add to Archeus']
    assert len(adds) == 2               # the held one offers nothing
    assert adds[0]['disabled'] is None and 'administrator' in adds[1]['disabled']
    app.execute(adds[0], {})
    (path, body), = app.sent
    assert body.pop('idempotency_key') and path == endpoints.create_session()
    assert body == {'harness_id': 'claude_code', 'account_id': 'acc_1',
                    'provider_session_ref': 'abc', 'project_id': 'prj_1'}
    assert app.route['kind'] == 'session' and app.route['id'] == 'ses_1'


def test_without_control_it_is_not_offered_and_without_an_account_it_says_how():
    assert _open(_app(scopes=('observe',))) is None
    assert 'No account is registered' in _open(_app(accounts=False))['disabled']
