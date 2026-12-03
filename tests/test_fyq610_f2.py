"""fyq610 F2: a failed merge that leaves MERGE_HEAD behind must name the mid-merge state,
also when MERGE_HEAD cannot be read (the rollback is then not attempted)."""
import builtins
import os
import subprocess
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq610_f2_')
os.environ['ARCHEUS_HOME'] = os.path.join(_HOME, 'home')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

import pytest  # noqa: E402

from claude_sessions import worktrees as w  # noqa: E402

IDENTITY = {'GIT_AUTHOR_NAME': 'probe', 'GIT_AUTHOR_EMAIL': 'probe@example.invalid',
            'GIT_COMMITTER_NAME': 'probe', 'GIT_COMMITTER_EMAIL': 'probe@example.invalid'}


@pytest.fixture
def conflicting_repo(monkeypatch, tmp_path):
    for k, v in IDENTITY.items():
        monkeypatch.setenv(k, v)
    d = str(tmp_path / 'repo')
    os.makedirs(d)

    def git(*args):
        subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=d, check=True,
                       capture_output=True)

    def branch(name, text):
        git('checkout', '-q', '-b', name, 'main')
        with open(os.path.join(d, 'f.txt'), 'w') as f:
            f.write(text)
        git('commit', '-q', '-am', name)
        git('checkout', '-q', 'main')

    git('init', '-q', '-b', 'main')
    with open(os.path.join(d, 'f.txt'), 'w') as f:
        f.write('base\n')
    git('add', 'f.txt')
    git('commit', '-q', '-m', 'base')
    branch('feature', 'feature\n')
    branch('other', 'other\n')
    with open(os.path.join(d, 'f.txt'), 'w') as f:
        f.write('main\n')
    git('commit', '-q', '-am', 'main side')
    return d


def _merge_argv(branch):
    return ['merge', '--no-ff', '--no-edit', '--', branch]


def test_failed_merge_next_to_a_foreign_merge_names_the_mid_merge_state(monkeypatch, conflicting_repo):
    d = conflicting_repo
    real = w._git

    def run(args, cwd, **kw):
        if list(args)[:2] == ['merge', '--no-ff']:
            subprocess.run(['git', *_merge_argv('other')], cwd=d, capture_output=True)
            return None
        return real(args, cwd, **kw)

    monkeypatch.setattr(w, '_git', run)
    ok, message = w.merge_into_main(d, 'feature')
    assert ok is False
    assert os.path.exists(os.path.join(d, '.git', 'MERGE_HEAD'))
    assert 'mid-merge' in message and 'git merge --abort' in message


def test_failed_merge_with_unreadable_merge_head_names_the_mid_merge_state(monkeypatch, conflicting_repo):
    d = conflicting_repo
    orig_open = builtins.open

    def deny(path, *a, **k):
        if str(path).endswith('MERGE_HEAD'):
            raise PermissionError(13, 'denied', str(path))
        return orig_open(path, *a, **k)

    monkeypatch.setattr(builtins, 'open', deny)
    ok, message = w.merge_into_main(d, 'feature')
    monkeypatch.setattr(builtins, 'open', orig_open)
    assert ok is False
    assert os.path.exists(os.path.join(d, '.git', 'MERGE_HEAD'))
    assert 'mid-merge' in message and 'git merge --abort' in message
