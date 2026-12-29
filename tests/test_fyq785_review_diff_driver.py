import os
import shutil
import subprocess

import pytest

from claude_sessions import review


@pytest.mark.skipif(shutil.which('git') is None, reason='git is not on PATH')
def test_review_diff_does_not_run_a_repo_diff_driver(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    marker = tmp_path / 'driver_ran'
    env = {**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t',
           'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@t'}

    def git(*args):
        subprocess.run(['git', *args], cwd=str(repo), env=env, check=True, capture_output=True)

    git('init')
    (repo / '.gitattributes').write_text('*.txt diff=evil\n')
    (repo / 'f.txt').write_text('one\n')
    git('add', '.')
    git('commit', '-m', 'init')
    git('config', 'diff.evil.textconv', f"touch '{marker.as_posix()}' && cat")
    (repo / 'f.txt').write_text('two\n')

    diff = review.get_diff(str(repo))

    assert '+two' in diff
    assert not marker.exists()
