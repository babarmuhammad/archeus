import os

import pytest

from claude_sessions import workspace


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    return tmp_path


def test_failed_corrupt_copy_leaves_no_partial_backup(isolated, monkeypatch):
    project = isolated / 'proj'
    (project / '.archeus').mkdir(parents=True)
    manifest = project / '.archeus' / 'workspace-manifest.json'
    manifest.write_bytes(b'{ "operations": broken')

    def disk_full_midway(src, dst, *a, **k):
        with open(dst, 'wb') as f:
            f.write(b'{ "oper')
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(workspace.shutil, 'copyfile', disk_full_midway)
    monkeypatch.setattr(workspace.shutil, 'copy2', disk_full_midway)

    assert workspace.update_manifest(str(project), str(isolated / 'folder'), 'scaffold') is None
    assert manifest.read_bytes() == b'{ "operations": broken'
    assert not [f for f in os.listdir(project / '.archeus') if 'corrupt-' in f]
