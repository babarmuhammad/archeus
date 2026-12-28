"""A folder that arrives with its own `.git` (a zip, a copy) brings git settings nobody read,
and they can name programs. The world worker inspects a project as soon as it is added."""
import os
import subprocess
import sys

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
        if '--refresh' in argv:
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


def _nested(root, name):
    (root / name).mkdir()
    _git(root / name, 'init', '-q')
    (root / name / 'b.txt').write_bytes(b'b\n')
    _git(root / name, 'add', '.')
    _git(root / name, 'commit', '-qm', 'y')


def test_git_reads_nothing_of_a_repository_recorded_inside(tmp_path, archeus_home):
    root = _project(tmp_path)
    _nested(root, 'sub')
    _git(root, 'add', 'sub')
    _git(root, 'commit', '-qm', 'sub')
    (root / 'sub' / '.git' / 'config').write_bytes(b'[not a config')      # git stops at this
    observation = inspection.inspect(str(root))[0]
    assert observation['dirty'] is False and not observation['notes']


def test_a_folder_with_a_repository_of_its_own_is_not_looked_into(tmp_path, archeus_home):
    root, other = _project(tmp_path), tmp_path / 'other'
    other.mkdir()
    _nested(other, 'store')
    (root / 'new').mkdir()
    (root / 'new' / '.git').write_text('gitdir: %s\n' % (other / 'store' / '.git').as_posix())
    (root / 'new' / 'mine.txt').write_bytes(b'x\n')
    observation = inspection.inspect(str(root))[0]
    assert observation['dirty'] is False and not observation['notes']


def test_no_other_setting_of_the_project_is_followed(tmp_path, archeus_home):
    root, ran = _project(tmp_path), tmp_path / 'ran'
    program = "sh -c 'echo x >> \"%s\"; cat'" % ran.as_posix()
    (root / '.git' / 'info').mkdir(exist_ok=True)
    (root / '.git' / 'info' / 'attributes').write_text('*.txt filter=x\n')
    _git(root, 'config', 'filter.x.clean', program)
    _git(root, 'config', 'core.fsmonitor', program)
    (tmp_path / 'more').write_bytes(b'[not a config')
    _git(root, 'config', 'include.path', (tmp_path / 'more').as_posix())
    os.utime(root / 'a.txt', (1, 1))                    # so git has to read the file
    observation = inspection.inspect(str(root))[0]
    assert not ran.exists() and observation['dirty'] is False and not observation['notes']


def test_a_setting_that_is_not_about_a_files_content_is_not_passed_on(
        tmp_path, archeus_home, monkeypatch):
    root, real, asked = _project(tmp_path), subprocess.run, []
    _git(root, 'config', 'core.fsmonitor', 'true')

    def run(argv, *a, **kw):
        asked.extend(argv)
        return real(argv, *a, **kw)
    monkeypatch.setattr(subprocess, 'run', run)
    assert inspection.inspect(str(root))[0]['dirty'] is False
    assert 'core.fsmonitor=false' in asked and 'core.fsmonitor=true' not in asked


def _link(at, target):
    target.mkdir()
    if sys.platform == 'win32':
        import _winapi
        _winapi.CreateJunction(str(target), str(at))        # needs no special right
    else:
        at.symlink_to(target, target_is_directory=True)


def test_a_link_in_the_git_directory_is_not_followed(tmp_path, archeus_home):
    root = _project(tmp_path)
    info = root / '.git' / 'info'
    if info.exists():
        info.rename(tmp_path / 'info')
    _link(info, tmp_path / 'elsewhere')
    (tmp_path / 'elsewhere' / 'exclude').write_bytes(b'new.txt\n')
    (root / 'new.txt').write_bytes(b'x\n')
    observation = inspection.inspect(str(root))[0]
    assert observation['dirty'] is True and observation['notes']


def test_a_link_in_the_project_is_a_new_name_and_not_followed(tmp_path, archeus_home):
    root = _project(tmp_path)
    _link(root / 'link', tmp_path / 'elsewhere')
    observation = inspection.inspect(str(root))[0]
    assert observation['dirty'] is True and not observation['notes']


def _removed(root):
    (root / 'a.txt').unlink()


def _staged(root):
    (root / 'a.txt').write_bytes(b'two\n')
    _git(root, 'add', 'a.txt')
    (root / 'a.txt').write_bytes(b'one\n')


def _new_below(root):
    (root / 'x' / 'y').mkdir(parents=True)
    (root / 'x' / 'y' / 'z').write_bytes(b'z')


def _left_out(root):
    (root / '.gitignore').write_bytes(b'*.pyc\nbuild/\n')
    _git(root, 'add', '.')
    _git(root, 'commit', '-qm', 'i')
    for name in ('p/__pycache__/m.pyc', 'build/deep/o.bin', 'empty/'):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        if name.endswith('/'):
            (root / name).mkdir()
        else:
            (root / name).write_bytes(b'x')


def _kept_by_an_exception(root):
    (root / '.gitignore').write_bytes(b'x/*\n!x/keep\n')
    _git(root, 'add', '.')
    _git(root, 'commit', '-qm', 'i')
    (root / 'x').mkdir()
    (root / 'x' / 'keep').write_bytes(b'k')


def _in_the_second_of_the_commit(root):
    at = 1_700_000_000 * 10 ** 9                        # and looked at long after it
    (root / 'a.txt').write_bytes(b'red\n')
    os.utime(root / 'a.txt', ns=(at, at))
    _git(root, 'commit', '-qam', 'r')
    (root / 'a.txt').write_bytes(b'two\n')              # of the same size
    for name in ('a.txt', '.git/index'):
        os.utime(root / name, ns=(at, at))


def _outside_the_sparse_part(root):
    (root / 'out').mkdir()
    (root / 'out' / 'g').write_bytes(b'g\n')
    _git(root, 'add', '.')
    _git(root, 'commit', '-qm', 'g')
    _git(root, 'sparse-checkout', 'set', '--no-cone', '/a.txt')
    assert not (root / 'out' / 'g').exists()


def _outside_and_changed(root):
    _outside_the_sparse_part(root)
    (root / 'out').mkdir(exist_ok=True)
    (root / 'out' / 'g').write_bytes(b'other\n')


def _a_name_that_reads_alike(root):
    (root / 'stra\xdfe').write_bytes(b'1')
    _git(root, 'add', '.')
    _git(root, 'commit', '-qm', 's')
    (root / 'strasse').write_bytes(b'2')


@pytest.mark.parametrize('change,dirty', [(_removed, True), (_staged, True), (_new_below, True),
                                          (_left_out, False), (_kept_by_an_exception, True),
                                          (_in_the_second_of_the_commit, True),
                                          (_outside_the_sparse_part, False),
                                          (_outside_and_changed, True),
                                          (_a_name_that_reads_alike, True)])
def test_what_counts_as_a_change(tmp_path, archeus_home, change, dirty):
    root = _project(tmp_path)
    change(root)
    observation = inspection.inspect(str(root))[0]
    assert observation['dirty'] is dirty and not observation['notes']


def test_the_settings_of_one_worktree_count_and_one_without_a_value_is_on(tmp_path, archeus_home):
    root = _project(tmp_path)
    (root / 'a.txt').write_bytes(b'one\r\n')
    _git(root, '-c', 'core.autocrlf=true', 'add', 'a.txt')
    os.utime(root / 'a.txt', (1, 1))
    _git(root, 'config', 'core.autocrlf', 'false')
    _git(root, 'config', 'extensions.worktreeConfig', 'true')
    (root / '.git' / 'config.worktree').write_bytes(b'[core]\n\tautocrlf\n')
    assert inspection.inspect(str(root))[0]['dirty'] is False


def test_a_setting_with_an_empty_value_is_off(tmp_path, archeus_home, monkeypatch):
    root, settings = _project(tmp_path), tmp_path / 'person'
    settings.mkdir()
    (settings / '.gitconfig').write_bytes(b'[core]\n\tautocrlf = true\n')
    for name in ('HOME', 'USERPROFILE'):
        monkeypatch.setenv(name, str(settings))
    monkeypatch.delenv('XDG_CONFIG_HOME', raising=False)
    _git(root, 'config', 'core.autocrlf', '')
    (root / 'a.txt').write_bytes(b'one\r\n')
    _git(root, '-c', 'core.autocrlf=true', 'add', 'a.txt')
    os.utime(root / 'a.txt', (1, 1))                    # so git has to read the file
    assert inspection.inspect(str(root))[0]['dirty'] is True


def test_a_head_only_git_can_tell_is_read_from_git(tmp_path, archeus_home, monkeypatch):
    root = _project(tmp_path)
    monkeypatch.setattr(inspection, '_read', lambda path, **kw: 'ref: refs/heads/kept-elsewhere\n'
                        if path.endswith('HEAD') else '')
    assert inspection.head_revision(str(root)) == _git(root, 'rev-parse', 'HEAD')
