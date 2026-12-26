"""P22-43: Control > About on the terminal looks, lists, and removes that list after one
confirmation, with old conversations left out until asked."""

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

PREVIEW = {
    'state': 'ready', 'preview_id': 'p1', 'removal': None,
    'accounts': [
        {'account': 'default', 'days': 30, 'days_from': 'settings', 'skipped': None, 'linked': [],
         'caches': [{'store': 'paste-cache', 'files': 2, 'bytes': 3 * 1024 * 1024}],
         'conversations': [{'project': 'garden', 'date': '2026-09-01', 'bytes': 1024}]},
        {'account': 'second', 'days': 30, 'days_from': 'default',
         'skipped': 'a reference file could not be read', 'linked': [], 'caches': [], 'conversations': []}],
    'caches': {'files': 2, 'bytes': 3 * 1024 * 1024},
    'conversations': {'files': 1, 'bytes': 1024}}
DONE = {'state': 'done', 'removed': 3, 'bytes': 3146752, 'kept': 0, 'failed': 0, 'stopped': False,
        'skipped': []}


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


def test_the_terminal_says_linked_stopped_and_running_and_keeps_the_outcome():
    answers = {}
    app = _app(['observe', 'control', 'approve', 'admin'])
    app.core.post = lambda path, body: answers[path]
    look, apply = endpoints.preview_disk_cleanup(), endpoints.apply_disk_cleanup()
    answers[look] = dict(PREVIEW, accounts=[
        dict(PREVIEW['accounts'][0], linked=['shell-snapshots']), PREVIEW['accounts'][1]])
    app.press(_act(app, 'Look for leftovers'))
    said = _text(app)
    assert 'shell-snapshots skipped: linked folder' in said
    assert said.count('older than') == 1, 'a skipped account shows no age limit'

    answers[apply] = dict(DONE, state='running')
    app.execute(_act(app, 'Remove'), {})
    answers[look] = dict(PREVIEW, state='removing', accounts=[], preview_id=None)
    app.press(_act(app, 'Look for leftovers'))
    said = _text(app)
    assert 'A removal is running' in said and '2026-09-01' in said, said
    assert _act(app, 'Remove')

    answers[look] = dict(PREVIEW, removal=dict(DONE, stopped=True, removed=1))
    app.press(_act(app, 'Look for leftovers'))
    said = _text(app)
    assert 'Removed 1 file ' in said and 'stopped before the end' in said
    assert 'A removal is running' not in said
