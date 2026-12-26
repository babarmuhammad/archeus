import os

from claude_sessions import repos


def _tree(path):
    os.makedirs(path, exist_ok=True)
    return path


def _gitfile(tree, target):
    _tree(tree)
    with open(os.path.join(tree, '.git'), 'w', encoding='utf-8') as f:
        f.write('gitdir: %s\n' % target)
    return tree


def test_gitfile_into_another_repos_store_is_refused(tmp_path):
    store = _tree(str(tmp_path / 'other' / '.git' / 'modules' / 'x'))
    with open(os.path.join(store, 'HEAD'), 'w', encoding='utf-8') as f:
        f.write('ref: refs/heads/main\n')
    mine = _gitfile(str(tmp_path / 'mine'), store.replace('\\', '/'))
    assert repos.classify(mine) is None


def test_worktree_that_links_back_is_still_a_worktree(tmp_path):
    store = _tree(str(tmp_path / 'main' / '.git' / 'worktrees' / 'wt'))
    wt = _gitfile(str(tmp_path / 'wt'), store.replace('\\', '/'))
    with open(os.path.join(store, 'gitdir'), 'w', encoding='utf-8') as f:
        f.write(os.path.join(wt, '.git') + '\n')
    assert repos.classify(wt) == 'worktree'
