"""R52 probe for Q162 (T-2216 F1): `end_state` runs git diff without the safe-argv wrapper,
so a repository's own textconv driver runs. The driver is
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
@pytest.mark.xfail(strict=True, reason='archeus/node/local.py end_state (1173-1176) runs git diff '
                   'without _project_git, so the repository configured diff.probe.textconv runs '
                   'and writes the marker (T-2216 F1); diff_stat is not affected by textconv')
def test_a_repository_textconv_driver_does_not_run_on_end_state(tmp_path):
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
    LocalNode.end_state(str(repo))
    assert not marker.exists(), 'the repository textconv driver ran during end_state'
