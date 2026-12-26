"""P22: the terminal's Saved file versions tab of a session."""
from archeus.cli._api import endpoints

from .test_session_record import _app, _session, _text

LIST = {'status': 'ok', 'recognised': True, 'orphans': 1, 'files': [
    {'id': 'f1', 'name': 'src/a.py', 'versions': [
        {'v': 1, 'mtime': 1000, 'size': 2}, {'v': 2, 'mtime': 1001, 'size': 3},
        {'v': 3, 'mtime': 1002, 'size': 4}]},
    {'id': 'f2', 'name': 'one.txt', 'versions': [{'v': 1, 'mtime': 900, 'size': 1}]}]}
DIFF = {'status': 'ok', 'omitted': 0, 'cut_lines': 0, 'masked_only': False,
        'line_endings_changed': True, 'lines': [
    {'kind': 'hunk', 'text': '@@ -1 +1 @@'}, {'kind': 'del', 'text': 'old'},
    {'kind': 'add', 'text': 'new\x1b[2J'}]}


def _at(**route):
    return _app(dict({'view': 'object', 'kind': 'session', 'id': 'ses_old', 'tab': 'versions'},
                     **route), **{
        endpoints.get_session('ses_old'): _session('ses_old'),
        endpoints.session_file_versions('ses_old'): LIST,
        endpoints.session_file_diff('ses_old', file='f1', from_v=2, to_v=3): DIFF,
        endpoints.session_file_diff('ses_old', file='f1', from_v=1, to_v=3): DIFF})


def test_the_files_are_listed_and_choosing_one_shows_its_last_two_versions():
    app = _at()
    text = _text(app)
    assert 'Saved file versions' in text and text.index('src/a.py') < text.index('one.txt')
    assert 'cannot be named' in text and '+new' not in text
    target = next(x['target'] for x in app._doc.lines if 'src/a.py' in x['text'])
    app.follow(target)
    app.frame()
    text = _text(app)
    assert '-old' in text and '+new' in text and '\x1b[2J' not in text
    assert 'from v2 to v3' in text and 'The line endings changed too' in text
    other = next(x['target'] for x in app._doc.lines if x['text'].strip() == 'Compare from v1')
    app.follow(other)
    app.frame()
    assert 'from v1 to v3' in _text(app)
