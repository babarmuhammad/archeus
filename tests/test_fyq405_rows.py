import os
import subprocess

import pytest

from archeus.core.execution import canonical


def _link_dir(link, target):
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        done = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                              capture_output=True)
        if done.returncode:
            pytest.skip('neither a symlink nor a junction can be made here')


def test_a_link_under_a_hidden_name_that_leaves_the_workspace_is_seen(tmp_path):
    ws, outside = tmp_path / 'ws', tmp_path / 'outside'
    ws.mkdir()
    outside.mkdir()
    (outside / 'secret').write_text('x', encoding='utf-8')
    _link_dir(ws / '.cache', outside)
    actions, unclassified = canonical.canonicalise('Glob', {'pattern': '**/secret'},
                                                   {'workdir': str(ws)})
    assert unclassified or any(os.path.isabs(p) for a in actions for p in a.paths), actions


def test_an_unreadable_directory_is_held_not_read_as_empty(tmp_path, monkeypatch):
    (tmp_path / 'locked').mkdir()
    real_scandir = os.scandir

    def denied(path='.'):
        if os.path.basename(str(path)) == 'locked':
            raise PermissionError(13, 'Permission denied', str(path))
        return real_scandir(path)
    monkeypatch.setattr(os, 'scandir', denied)
    _actions, unclassified = canonical.canonicalise('Glob', {'pattern': '**/*'},
                                                    {'workdir': str(tmp_path)})
    assert unclassified


def test_a_glob_under_a_missing_base_is_classified_not_held(tmp_path):
    actions, unclassified = canonical.canonicalise('Glob', {'path': 'nope', 'pattern': '*'},
                                                   {'workdir': str(tmp_path)})
    assert unclassified is False
    assert not any(os.path.isabs(p) for a in actions for p in a.paths)
