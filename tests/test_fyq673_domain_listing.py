"""fyq673: the domain tools' git listing carries a timeout and never writes outside ROOT.

set_domain's `git ls-files` had no timeout, so a stuck git hung the CI gate
(its sibling _rename_brand refuses after GIT_TIMEOUT_S). And a tracked name
whose directory is a link out of the repository was written through the link:
islink only looks at the last component.
"""

import os
import subprocess

import pytest

from tools import _rename_brand as RB
from tools import set_domain as SD


@pytest.mark.parametrize('mod', [SD, RB])
def test_the_listing_has_a_timeout_and_refuses_when_git_hangs(monkeypatch, mod):
    seen = {}

    def hang(*a, **k):
        seen['timeout'] = k.get('timeout')
        raise subprocess.TimeoutExpired(a[0], 1)

    monkeypatch.setattr(mod.subprocess, 'run', hang)
    with pytest.raises(SystemExit, match='timed out'):
        list(mod.tracked_text_files())
    assert seen['timeout'], 'git ls-files must carry a timeout'


@pytest.mark.parametrize('mod', [SD, RB])
def test_a_name_that_resolves_outside_root_is_not_yielded(tmp_path, monkeypatch, mod):
    root = tmp_path / 'repo'
    (root / 'inside').mkdir(parents=True)
    (root / 'inside' / 'x.md').write_text('claudectl', encoding='utf-8')
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'y.md').write_text('claudectl', encoding='utf-8')
    try:
        os.symlink(outside, root / 'linkdir', target_is_directory=True)
    except OSError:
        if os.name != 'nt':
            raise
        # a junction needs no symlink privilege; islink() does not see it, realpath() does
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(root / 'linkdir'), str(outside)],
                       check=True, capture_output=True)
    monkeypatch.setattr(mod, 'ROOT', str(root))
    monkeypatch.setattr(mod.subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(
        a, 0, stdout=b'linkdir/y.md\0inside/x.md\0'))
    assert list(mod.tracked_text_files()) == ['inside/x.md']


def test_the_real_listing_still_yields_tracked_files():
    names = list(SD.tracked_text_files())
    assert 'archeus/__init__.py' in names
