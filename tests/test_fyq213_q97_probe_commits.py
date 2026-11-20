"""fyq213 probe for owner answer Q97: claude_md_commits = 0 must mean no recent
commits in the generated CLAUDE.md block, not 7. Strict xfail until the fix
flips it. Uses a real throwaway git repo in tmp_path.
"""

import subprocess

import pytest

from claude_sessions import claude_md


@pytest.mark.xfail(strict=True, reason="Q97: commits 0 is read as unset (`or 7`) and the block lists seven commits")
def test_q97_zero_commits_lists_no_commit(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=probe', '-c', 'user.email=probe@probe.invalid',
                    'commit', '-q', '--allow-empty', '-m', 'zzprobe-commit'], check=True)
    block = claude_md._build_autogen_block(str(repo), None, commits=0)
    assert 'zzprobe-commit' not in block
