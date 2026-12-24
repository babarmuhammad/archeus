"""`diff.external` names a program git runs for every changed file, with no attribute needed. An
agent can write it into the repository's configuration; Core's own git calls must not run it."""
import subprocess
import sys

import pytest

from archeus.node import local
from archeus.node.local import LocalNode

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='the guarded call needs Windows')


def git(root, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args],
                          cwd=str(root), check=True, capture_output=True, text=True).stdout


@pytest.fixture
def planted(tmp_path):
    """A repository with a change, whose configuration names a program; `ran` appears if it runs."""
    root, ran, program = tmp_path / 'repo', tmp_path / 'ran', tmp_path / 'ext.py'
    program.write_text('open(%r, "w").close()\n' % str(ran))
    root.mkdir()
    git(root, 'init', '-q')
    (root / 'a.txt').write_text('one\n')
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'base')
    git(root, 'config', 'diff.external', '"%s" "%s"' % (
        sys.executable.replace('\\', '/'), program.as_posix()))
    git(root, 'config', 'diff.trustExitCode', 'true')
    (root / 'a.txt').write_text('two\n')
    git(root, 'diff')
    assert ran.exists()         # the program does run for an unguarded call
    ran.unlink()
    return root, ran


@pytest.mark.parametrize('call', [
    lambda root: LocalNode.end_state(root),
    lambda root: LocalNode.diff_stat(root),
    lambda root: LocalNode.git_diff(root, 'HEAD~1', 'HEAD'),
    lambda root: local._project_git(root, ['diff', '--cached', '--quiet']),
    lambda root: local._project_git(root, ['-c', 'core.quotePath=false', 'diff', 'HEAD~1', 'HEAD']),
], ids=['end_state', 'diff_stat', 'git_diff', 'quiet', 'after_an_option'])
def test_no_diff_of_core_runs_the_repositorys_program(planted, call):
    root, ran = planted
    git(root, 'commit', '-qam', 'second')
    (root / 'a.txt').write_text('three\n')
    git(root, 'add', '-A')
    ran.unlink(missing_ok=True)
    assert call(str(root))
    assert not ran.exists()


def test_the_state_at_the_end_still_follows_the_change(planted):
    root, _ = planted
    before = LocalNode.end_state(str(root))
    (root / 'a.txt').write_text('three\n')
    assert before and LocalNode.end_state(str(root)) not in (None, before)


def test_a_branch_called_diff_is_only_a_name(planted):
    root, _ = planted
    r = local._project_git(str(root), ['branch', 'diff'])
    assert r.returncode == 0 and 'diff' in git(root, 'branch')
