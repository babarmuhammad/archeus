"""P22-43: Control > About on the terminal looks, lists, and removes that list after one
confirmation, with old conversations left out until asked."""

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

PREVIEW = {
    'state': 'ready', 'preview_id': 'p1',
    'accounts': [
        {'account': 'default', 'days': 30, 'days_from': 'settings', 'skipped': None,
         'caches': [{'store': 'paste-cache', 'files': 2, 'bytes': 3 * 1024 * 1024}],
         'conversations': [{'project': 'garden', 'date': '2026-09-01', 'bytes': 1024}]},
        {'account': 'second', 'days': 30, 'days_from': 'default',
         'skipped': 'a reference file could not be read', 'caches': [], 'conversations': []}],
    'caches': {'files': 2, 'bytes': 3 * 1024 * 1024},
    'conversations': {'files': 1, 'bytes': 1024}}
DONE = {'state': 'done', 'removed': 3, 'bytes': 3146752, 'kept': 0, 'failed': 0, 'skipped': []}


def _app(scopes):
    app = _StubApp({endpoints.sync(): {'client': {'name': 'x', 'origin': 'local', 'scopes': scopes},
                                       'core': {'instance': 'i'}, 'floor_seq': 0, 'head_seq': 0}})
    app.sent = []

    def post(path, body):
        app.sent.append((path, body))
        return PREVIEW if path == endpoints.preview_disk_cleanup() else DONE
    app.core.post = post
    app.go({'view': 'control', 'section': 'about'})
    app.frame()
    return app


def _text(app):
    app.frame()
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def _act(app, start):
    app.frame()
    return next(a for a in app._doc.acts if a['label'].startswith(start))


def test_the_terminal_looks_lists_and_removes_after_a_confirmation():
    app = _app(['observe', 'control', 'approve', 'admin'])
    assert app.sent == [], 'showing the screen looks at nothing'
    assert not [a for a in app._doc.acts if a['label'].startswith('Remove')]
    app.press(_act(app, 'Look for leftovers'))
    assert app.sent == [(endpoints.preview_disk_cleanup(), {})]
    said = _text(app)
    for words in ('default', '30 days', 'your Claude Code setting', 'paste-cache', '2 files',
                  '3.0 MB', '2026-09-01', 'garden', 'a reference file could not be read',
                  'not selected'):
        assert words in said, words
    keys = [a['key'] for a in app.actions()]
    assert {'L', 'O', 'X'} <= set(keys) and len(set(keys)) == len(keys), keys
    remove = _act(app, 'Remove')
    assert remove['label'] == 'Remove 2 files (3.0 MB)'
    assert remove['label'].split('(')[1][:-1] in remove['confirm']
    assert 'conversations' not in remove['confirm']
    app.press(remove)
    assert len(app.sent) == 1 and app.mode['kind'] == 'confirm', 'nothing before the yes'
    app.mode = None

    app.press(_act(app, 'Include old conversations'))
    remove = _act(app, 'Remove')
    assert remove['label'] == 'Remove 3 files (3.0 MB)'
    assert 'conversations' in remove['confirm'] and 'cannot be brought back' in remove['confirm']
    app.execute(remove, {})
    path, body = app.sent[-1]
    assert path == endpoints.apply_disk_cleanup()
    assert (body['preview_id'], body['groups']) == ('p1', ['caches', 'conversations'])
    said = _text(app)
    assert 'Removed 3 files' in said and '2026-09-01' not in said


def test_a_terminal_without_admin_can_look_but_not_remove():
    app = _app(['observe', 'control'])
    app.press(_act(app, 'Look for leftovers'))
    app.press(_act(app, 'Remove'))
    assert len(app.sent) == 1 and app.mode is None
