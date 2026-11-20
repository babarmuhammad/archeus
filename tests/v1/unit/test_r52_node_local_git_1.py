"""R52 probes for Q162 (T-2216 F1): the project reads `end_state` and `diff_stat` run git
without the safe-argv wrapper, so a repository's own textconv driver runs. The driver is
a command that writes a marker file; the probe passes when the marker is not written.
Needs a real git on PATH.
"""

import os
import shutil
import subprocess
import sys

import pytest

from archeus.node.local import LocalNode

GIT = shutil.which('git')


def _git(repo, *args):
    subprocess.run([GIT, '-c', 'user.name=probe', '-c', 'user.email=probe@example.invalid',
                    *args], cwd=repo, check=True, capture_output=True)


@pytest.mark.skipif(GIT is None, reason='needs git on PATH')
@pytest.mark.xfail(strict=True, reason='archeus/node/local.py end_state (1173-1183) and diff_stat '
                   '(1157) run git diff and hash-object without _project_git, so the '
                   'repository configured diff.probe.textconv runs and writes the marker '
                   '(T-2216 F1)')
@pytest.mark.parametrize('read', ['end_state', 'diff_stat'])
def test_a_repository_textconv_driver_does_not_run_on_a_project_read(tmp_path, read):
    repo = tmp_path / 'repo'
    repo.mkdir()
    marker = tmp_path / 'ran.txt'
    run_marker = 'open(%r,' % marker.as_posix() + "'w').write('x')"
    py = sys.executable.replace('\\', '/')
    _git(repo, 'init', '-q')
    (repo / '.gitattributes').write_text('a.txt diff=probe\n', encoding='utf-8')
    (repo / 'a.txt').write_text('one\n', encoding='utf-8')
    _git(repo, 'add', '.gitattributes', 'a.txt')
    _git(repo, 'commit', '-q', '-m', 'base')
    _git(repo, 'config', 'diff.probe.textconv', '"%s" -c "%s"' % (py, run_marker))
    (repo / 'a.txt').write_text('two\n', encoding='utf-8')
    getattr(LocalNode, read)(str(repo))
    assert not marker.exists(), 'the repository textconv driver ran during %s' % read
