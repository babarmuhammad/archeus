"""T-3172 · worklog._rel must compare realpaths, not abspaths.

Source lines (claude_sessions/worklog.py, this worktree):
 1. :109-127  _rel() tests containment with os.path.abspath on BOTH sides and
              never resolves symlinks: a symlink INSIDE the project whose
              target lies OUTSIDE passes the prefix test, and the outside file
              is then presented under a friendly project-relative name
              ('notes.txt'), defeating the basename fallback that exists to
              avoid leaking outside paths. (QWEN-REVIEW-T-9212 F5, low.)
 2. :109-127  a plain file inside the project must keep its relative spelling
              ('app/api.py') — the fix must not blunt the normal case.
 3. :109-127  a project reached through a directory symlink must still read
              inside paths, because BOTH sides are realpath'd: this is why the
              fix must resolve both sides, not just the candidate.

Every path lives under tmp_path. Symlinks are created with os.symlink and
skipped where the account cannot make them. No process, no socket, no real
home directory.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

from claude_sessions import worklog


def _symlink(target, link, directory=False):
    try:
        os.symlink(str(target), str(link), target_is_directory=directory)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f'{e}: this account cannot create symlinks')


def test_a_symlink_out_of_the_project_falls_back_to_the_basename(tmp_path):
    proj = tmp_path / 'proj'
    (proj / 'app').mkdir(parents=True)
    outside = tmp_path / 'outside'
    outside.mkdir()
    secret = outside / 'secret.txt'
    secret.write_text('secret\n')
    _symlink(secret, proj / 'notes.txt')
    # The REAL file lives outside the project, so the friendly relative
    # spelling must not be handed to it: the basename of the real target,
    # not of the link, is what a reader may see.
    assert worklog._rel(str(proj / 'notes.txt'), str(proj)) == 'secret.txt'


def test_a_plain_file_inside_the_project_keeps_its_relative_name(tmp_path):
    proj = tmp_path / 'proj'
    (proj / 'app').mkdir(parents=True)
    inside = os.path.join(str(proj), 'app', 'api.py')
    assert worklog._rel(inside, str(proj)) == 'app/api.py'
    if os.name == 'nt':
        # Mixed separators only where '\' is a separator at all; elsewhere a
        # backslash is an ordinary filename character.
        mixed = str(proj) + '\\app/api.py'
        assert worklog._rel(mixed, str(proj)) == 'app/api.py'


def test_a_project_reached_through_a_symlink_still_reads_inside_paths(tmp_path):
    real = tmp_path / 'real-proj'
    (real / 'app').mkdir(parents=True)
    (real / 'app' / 'api.py').write_text('print()\n')
    link = tmp_path / 'link-proj'
    _symlink(real, link, directory=True)
    addressed = os.path.join(str(link), 'app', 'api.py')
    assert worklog._rel(addressed, str(link)) == 'app/api.py'
