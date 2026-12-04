import os
import subprocess

import pytest

from tools import set_domain as SD


def _repo_with_outside_link(tmp_path, monkeypatch):
    root = tmp_path / 'repo'
    (root / 'inside').mkdir(parents=True)
    (root / 'inside' / 'x.md').write_text('hello', encoding='utf-8')
    outside = tmp_path / 'outside'
    outside.mkdir()
    try:
        os.symlink(outside, root / 'linkdir', target_is_directory=True)
    except OSError:
        # a junction needs no symlink privilege on Windows
        junction = subprocess.run(['cmd', '/c', 'mklink', '/J', str(root / 'linkdir'), str(outside)],
                                  capture_output=True)
        if junction.returncode != 0:
            pytest.skip('neither symlinks nor junctions can be created on this machine')
    monkeypatch.setattr(SD, 'ROOT', str(root))
    monkeypatch.setattr(SD, '_git_ls_files',
                        lambda *flags: [] if flags else ['linkdir', 'inside/x.md'])


def test_link_skipped_lists_the_tracked_name_that_leaves_the_root(tmp_path, monkeypatch):
    _repo_with_outside_link(tmp_path, monkeypatch)
    assert SD.link_skipped() == ['linkdir']


def test_check_exits_1_and_names_the_skipped_link(tmp_path, monkeypatch, capsys):
    _repo_with_outside_link(tmp_path, monkeypatch)
    assert SD.main(['set_domain.py', '--check']) == 1
    assert 'linkdir' in capsys.readouterr().out
