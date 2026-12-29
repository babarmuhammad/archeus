"""fyq641: a write under <project>/.archeus through a nested path seeds the marker.

_ensure_dir seeded the never-commit .gitignore only when the directory being
created was .archeus itself. A writer whose parent is a subdirectory (for
example .archeus/memory/) created .archeus without the marker.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as c


def test_a_nested_write_under_the_workdir_seeds_its_marker(tmp_path):
    proj = tmp_path / 'proj'
    c.write_atomic(str(proj / '.archeus' / 'memory' / 'note.md'), 'x\n')
    marker = proj / '.archeus' / '.gitignore'
    assert marker.read_text(encoding='utf-8').endswith('*\n')


def test_a_nested_write_into_an_existing_workdir_without_marker_seeds_it(tmp_path):
    proj = tmp_path / 'proj'
    (proj / '.archeus' / 'snapshots').mkdir(parents=True)
    c.write_atomic(str(proj / '.archeus' / 'snapshots' / 'a.txt'), 'x\n')
    assert (proj / '.archeus' / '.gitignore').is_file()
