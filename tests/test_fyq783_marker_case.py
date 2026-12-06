"""fyq783: a case-folded workdir name on Windows still gets the never-commit marker.

Windows folds case, so a directory named `.Archeus` is the workdir to the OS.
_ensure_dir compared the basename byte-exact and walked past it, so nested
writes under it never seeded the marker. POSIX is case-sensitive: there the
name is a different folder and no marker is expected.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as c


@pytest.mark.skipif(os.name != 'nt', reason='case folding is a Windows (and macOS) rule')
def test_a_case_folded_workdir_name_seeds_its_marker(tmp_path):
    proj = tmp_path / 'proj'
    c.write_atomic(str(proj / '.Archeus' / 'memory' / 'note.md'), 'x\n')
    assert (proj / '.Archeus' / '.gitignore').is_file()
