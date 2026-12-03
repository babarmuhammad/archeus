"""T-3172: worklog._rel names a symlink that leaves the project by the real file.

A link inside the project pointing at an outside file used to be recorded
under the link's own name, as if the outside file lived in the project.
The link is faked through os.path.realpath so the test runs on accounts
that cannot create symlinks.
"""
import os

from claude_sessions import worklog


def test_symlink_out_of_the_project_is_named_by_its_real_file(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    link = proj / 'notes.txt'
    secret = tmp_path / 'out' / 'secret.txt'
    real = {str(link): str(secret)}
    orig = os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p: real.get(str(p), orig(p)))
    assert worklog._rel(str(link), str(proj)) == 'secret.txt'
