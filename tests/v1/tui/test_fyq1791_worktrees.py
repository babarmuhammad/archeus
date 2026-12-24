"""Inventory row 47: the terminal's worktrees of a repository."""
from archeus.cli._api import endpoints

from .test_session_record import _app, _text

TREE = {'main': False, 'state': 'ok', 'detached': False, 'unborn': False, 'locked': False,
        'head': 'abc', 'changed': 1, 'changed_cut': False, 'ahead': 2, 'behind': 0,
        'against': 'main', 'executions': [], 'sessions': []}
LIST = {'status': 'ok', 'trees_cut': False, 'time_cut': False, 'overlaps_unknown': [],
        'bounds': {'trees': 32, 'files': 2000, 'seconds': 20},
        'overlaps': [{'a': 't1', 'b': 't2', 'count': 1, 'files': ['a.txt']}],
        'trees': [dict(TREE, id='t1', name='main', path='…/main', branch='main', main=True,
                       ahead=None, behind=None, against=None),
                  dict(TREE, id='t2', name='side\x1b[2J', path='…/side', branch='side',
                       locked=True, sessions=[{'id': 'ses_1', 'state': 'OPEN', 'title': 'Fix'}]),
                  dict(TREE, id='t3', name='old', path='…/old', branch='old', state='gone',
                       changed=None, ahead=None, behind=None, against=None)]}
DIFF = {'status': 'ok', 'omitted': 0, 'cut_lines': 0, 'files_omitted': 0, 'cut': False,
        'lines': [{'kind': 'del', 'text': 'old'}, {'kind': 'add', 'text': 'new\x1b[2J'}]}


def _at(trees=LIST):
    return _app({'view': 'world', 'project': 'prj_1', 'trees': 'repo_1'}, **{
        endpoints.repository_worktrees('repo_1'): trees,
        endpoints.repository_worktree_diff('repo_1', tree='t2', of='working'): DIFF,
        endpoints.repository_worktree_diff('repo_1', tree='t2', of='branch'):
            dict(DIFF, status='unborn', lines=[])})


def _follow(app, word):
    app.follow(next(x['target'] for x in app._doc.lines if x['text'].strip() == word))
    app.frame()


def test_the_worktrees_are_listed_and_one_shows_its_changes_in_three_comparisons():
    app = _at()
    text = _text(app)
    for said in ('branch side', '1 file changed', '2 ahead, 0 behind the main one', 'locked',
                 'The folder is gone.', 'Open session here', 'Changed the same file as'):
        assert said in text, said
    assert '\x1b[2J' not in text and '+new' not in text
    app.follow(next(x['target'] for x in app._doc.lines
                    if x['target'] and x['target'][1].get('tree') == 't2'))
    app.frame()
    text = _text(app)
    assert '-old' in text and '+new' in text and '\x1b[2J' not in text
    assert '[Working tree, not staged]' in text
    _follow(app, 'Branch against the main one')
    assert 'It has no commit yet' in _text(app)


def test_a_repository_with_one_tree_says_so():
    assert 'This repository has no other worktree.' in _text(
        _at(dict(LIST, trees=LIST['trees'][:1], overlaps=[])))


def test_the_list_is_read_again_after_opening_a_session_and_coming_back():
    app = _at()
    assert 'Open session here' in _text(app)
    listing = endpoints.repository_worktrees('repo_1')
    app.core.data[listing] = dict(LIST, trees=LIST['trees'][:1], overlaps=[])
    here = app.route
    app.open('session', 'ses_1')
    app.frame()
    app.go(here)
    app.frame()
    assert 'This repository has no other worktree.' in _text(app)


def test_a_comparison_is_read_again_when_it_is_chosen_again():
    app = _at()
    app.follow(next(x['target'] for x in app._doc.lines
                    if x['target'] and x['target'][1].get('tree') == 't2'))
    app.frame()
    assert '+new' in _text(app)
    path = endpoints.repository_worktree_diff('repo_1', tree='t2', of='working')
    app.core.data[path] = dict(DIFF, lines=[{'kind': 'add', 'text': 'saved since'}])
    _follow(app, 'Branch against the main one')
    _follow(app, 'Working tree, not staged')
    assert '+saved since' in _text(app)
