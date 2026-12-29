"""A `.git` file is only text, and anybody can put one into a folder that is downloaded. Looking
at a server it names makes Windows sign in there, so the name is judged before it is looked at.
Every call that would look is replaced here before a name with a server in it is handed over."""
import builtins
import os

import pytest

from claude_sessions import repos

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='only Windows signs in to a named server')

ELSEWHERE = ['//planted.invalid/share/.git/worktrees/x', r'\\planted.invalid\share\.git\modules\x',
             r'\\?\UNC\planted.invalid\share\.git\worktrees\x', '/\\planted.invalid/share/.git/modules/x']


def _a_server(path):
    return str(path).replace('/', '\\').startswith(('\\\\', '\\??\\'))


@pytest.fixture
def looked(monkeypatch):
    """The servers looked at. None is: the calls stop here."""
    found, realpath = [], os.path.realpath

    def resolve(path, **kw):
        if _a_server(path):
            found.append(str(path))
            return str(path)
        return realpath(path, **kw)

    def read(path, *a, **kw):
        if _a_server(path):
            found.append(str(path))
            raise FileNotFoundError(path)
        return builtins.open(path, *a, **kw)
    monkeypatch.setattr(os.path, 'realpath', resolve)
    monkeypatch.setattr(repos, 'open', read, raising=False)
    return found


@pytest.mark.parametrize('name', ELSEWHERE)
def test_a_git_file_naming_a_server_is_not_followed(tmp_path, looked, name):
    (tmp_path / '.git').write_text('gitdir: %s\n' % name)
    assert repos.classify(str(tmp_path)) is None
    assert looked == []


@pytest.mark.parametrize('name', ELSEWHERE)
@pytest.mark.parametrize('file, text', [('gitdir', '%s\n'), ('config', '[core]\n\tworktree = %s\n')])
def test_a_store_whose_way_back_names_a_server_is_not_followed(tmp_path, looked, file, text, name):
    store = tmp_path / 'other' / '.git' / 'modules' / 'x'
    store.mkdir(parents=True)
    (store / file).write_text(text % name.replace('\\', '/'))
    tree = tmp_path / 'tree'
    tree.mkdir()
    (tree / '.git').write_text('gitdir: %s\n' % store.as_posix())
    assert repos.classify(str(tree)) is None
    assert looked == []


def test_a_name_on_the_folders_own_server_is_followed():
    tree = r'\\files.invalid\Team\tree'
    assert not repos._other_server('//files.invalid/team/repo/.git/worktrees/tree', tree)
    assert repos._other_server('//files.invalid/else/repo/.git/worktrees/tree', tree)
    assert not repos._other_server(r'D:\repo\.git\worktrees\tree', r'C:\tree')
