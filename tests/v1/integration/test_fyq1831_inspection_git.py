"""A folder that arrives with its own `.git` (a zip, a copy) brings git settings nobody read,
and they can name programs. The world worker inspects a project as soon as it is added."""
import os
import subprocess

import pytest

from archeus.core.world import inspection


def _git(root, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args],
                          cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def _project(tmp_path):
    root = tmp_path / 'arrived'
    root.mkdir()
    _git(root, 'init', '-q')
    (root / 'a.txt').write_bytes(b'one\n')
    _git(root, 'add', '.')
    _git(root, 'commit', '-qm', 'x')
    return root


def test_an_inspection_starts_no_program_the_project_names(tmp_path, archeus_home):
    root, ran = _project(tmp_path), tmp_path / 'ran'
    (root / '.gitattributes').write_text('*.txt filter=x\n')
    _git(root, 'config', 'filter.x.clean', "sh -c 'echo x >> \"%s\"; cat'" % ran.as_posix())
    (root / 'a.txt').write_bytes(b'two\n')            # of the same size, so git has to read it
    observation, _payload = inspection.inspect(str(root))
    assert not ran.exists() and observation['dirty'] and not observation['notes']


def test_an_inspection_still_tells_a_clean_tree_from_a_changed_one(tmp_path, archeus_home):
    root = _project(tmp_path)
    assert inspection.inspect(str(root))[0]['dirty'] is False
    (root / 'new.txt').write_bytes(b'x\n')
    assert inspection.inspect(str(root))[0]['dirty'] is True


def test_a_person_can_change_the_projects_git_settings_during_an_inspection(
        tmp_path, archeus_home, monkeypatch):
    """`git push -u` right after a commit writes them, and a commit is what starts one."""
    root, real, asked = _project(tmp_path), subprocess.run, []

    def run(argv, *a, **kw):
        if 'status' in argv:
            asked.append(real(['git', 'config', 'branch.main.remote', 'origin'], cwd=root,
                              capture_output=True).returncode)
        return real(argv, *a, **kw)
    monkeypatch.setattr(subprocess, 'run', run)
    observation = inspection.inspect(str(root))[0]
    assert asked == [0] and observation['dirty'] is False and not observation['notes']


@pytest.mark.parametrize('autocrlf,dirty', [('true', False), ('false', True)])
def test_an_inspection_follows_the_projects_own_line_endings(
        tmp_path, archeus_home, autocrlf, dirty):
    root = _project(tmp_path)
    _git(root, 'config', 'core.autocrlf', autocrlf)
    (root / 'a.txt').write_bytes(b'one\r\n')
    _git(root, '-c', 'core.autocrlf=true', 'add', 'a.txt')
    os.utime(root / 'a.txt', (1, 1))                    # so git has to read the file
    assert inspection.inspect(str(root))[0]['dirty'] is dirty


def test_an_inspection_follows_the_persons_line_endings(tmp_path, archeus_home, monkeypatch):
    root, settings = _project(tmp_path), tmp_path / 'person'
    settings.mkdir()
    (settings / '.gitconfig').write_bytes(b'[core]\n\tautocrlf = true\n')
    for name in ('HOME', 'USERPROFILE'):
        monkeypatch.setenv(name, str(settings))
    monkeypatch.delenv('XDG_CONFIG_HOME', raising=False)
    (root / 'a.txt').write_bytes(b'one\r\n')
    _git(root, '-c', 'core.autocrlf=true', 'add', 'a.txt')
    os.utime(root / 'a.txt', (1, 1))
    assert inspection.inspect(str(root))[0]['dirty'] is False


def test_a_file_the_project_leaves_out_on_this_computer_is_no_change(tmp_path, archeus_home):
    root = _project(tmp_path)
    (root / '.git' / 'info').mkdir(exist_ok=True)
    (root / '.git' / 'info' / 'exclude').write_bytes(b'mine.txt\n')
    (root / 'mine.txt').write_bytes(b'x\n')
    assert inspection.inspect(str(root))[0]['dirty'] is False


def test_a_linked_worktree_is_inspected_as_its_own_tree(tmp_path, archeus_home):
    root, tree = _project(tmp_path), tmp_path / 'tree'
    _git(root, 'worktree', 'add', '-q', str(tree))
    (root / 'a.txt').write_bytes(b'two\n')
    observation = inspection.inspect(str(tree))[0]
    assert observation['dirty'] is False and not observation['notes']


def test_a_head_only_git_can_tell_is_read_from_git(tmp_path, archeus_home, monkeypatch):
    root = _project(tmp_path)
    monkeypatch.setattr(inspection, '_read', lambda path, **kw: 'ref: refs/heads/kept-elsewhere\n'
                        if path.endswith('HEAD') else '')
    assert inspection.head_revision(str(root)) == _git(root, 'rev-parse', 'HEAD')
