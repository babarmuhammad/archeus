"""fyq680: the workdir marker is created exclusively and never through a symlink
(Qwen T-2494 F10): a dangling `.archeus/.gitignore` link must not make a write to
its target."""
import os

import pytest

from claude_sessions import config as C


def test_a_dangling_gitignore_link_is_not_written_through(tmp_path):
    work = tmp_path / 'proj' / '.archeus'
    work.mkdir(parents=True)
    target = tmp_path / 'elsewhere' / 'gitconfig'
    try:
        os.symlink(target, work / '.gitignore')
    except OSError:
        pytest.skip('creating symlinks needs privilege on this host')
    assert C.write_atomic(str(work / 'note.md'), 'x')
    assert not target.exists()
