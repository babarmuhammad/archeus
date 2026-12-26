"""A folder that arrives with its own `.git` (a zip, a copy) brings git settings nobody read,
and they can name programs. The world worker inspects a project as soon as it is added."""
import subprocess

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


def test_a_head_only_git_can_tell_is_read_from_git(tmp_path, archeus_home, monkeypatch):
    root = _project(tmp_path)
    monkeypatch.setattr(inspection, '_read', lambda path, **kw: 'ref: refs/heads/kept-elsewhere\n'
                        if path.endswith('HEAD') else '')
    assert inspection.head_revision(str(root)) == _git(root, 'rev-parse', 'HEAD')
