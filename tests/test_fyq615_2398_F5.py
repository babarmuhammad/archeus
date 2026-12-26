"""2398.F5 sub-point: the editor candidates must not resolve to a program in the cwd.

On Windows before Python 3.12 `shutil.which` searches the current directory
first, and archeus's cwd can be an untrusted checkout. `proc.which` exists for
exactly this reason; `_editor_candidates` must use it.
"""
import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq615_home_')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

import pytest  # noqa: E402

from claude_sessions import config  # noqa: E402


@pytest.mark.skipif(os.name != 'nt', reason='the cwd is searched by shutil.which on Windows only')
def test_editor_candidates_never_resolve_a_program_in_the_cwd(tmp_path, monkeypatch):
    (tmp_path / 'code.cmd').write_text('@echo off\r\n')
    (tmp_path / 'vim.exe').write_bytes(b'MZ')
    empty = tmp_path / 'empty_path_dir'
    empty.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('PATH', str(empty))
    monkeypatch.delenv('VISUAL', raising=False)
    monkeypatch.delenv('EDITOR', raising=False)
    here = os.path.normcase(os.path.realpath(str(tmp_path)))
    hits = [c for c in config._editor_candidates()
            if c and os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(c)))) == here]
    assert hits == []
