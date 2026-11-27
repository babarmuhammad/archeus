import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _git(cwd, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid',
                    '-c', 'commit.gpgsign=false', *args],
                   cwd=cwd, check=True, capture_output=True)


def test_a_staged_file_in_a_repo_without_commits_is_reviewed(tmp_path):
    from claude_sessions import review
    _git(tmp_path, 'init', '-q')
    (tmp_path / 'a.txt').write_bytes(b'hello\n')
    _git(tmp_path, 'add', 'a.txt')
    assert '+hello' in review.get_diff(str(tmp_path))


def test_a_staged_file_on_an_orphan_branch_is_reviewed(tmp_path):
    from claude_sessions import review
    _git(tmp_path, 'init', '-q')
    (tmp_path / 'base.txt').write_bytes(b'base\n')
    _git(tmp_path, 'add', 'base.txt')
    _git(tmp_path, 'commit', '-q', '-m', 'base')
    _git(tmp_path, 'checkout', '-q', '--orphan', 'fresh')
    _git(tmp_path, 'rm', '-q', '-f', 'base.txt')
    (tmp_path / 'new.txt').write_bytes(b'fresh\n')
    _git(tmp_path, 'add', 'new.txt')
    assert '+fresh' in review.get_diff(str(tmp_path))


def test_a_latch_lock_another_holder_wrote_meanwhile_is_not_removed(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    with quota._latch_lock():
        with open(lock, 'w') as f:
            f.write('later holder')
    with open(lock) as f:
        assert f.read() == 'later holder'
