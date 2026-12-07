import os
import subprocess

import pytest

from claude_sessions import session_menu
from claude_sessions.session_menu import _move_session, _same_file


def _dir_link(link, target):
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except OSError:
        pass
    if os.name == 'nt':
        r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return
    pytest.skip('this OS refuses to make a directory symlink or junction without admin rights')


def test_move_refuses_a_transcript_that_lives_outside_the_source_folder(tmp_path, monkeypatch):
    live = tmp_path / 'live'
    arch = live / 'archived'
    live.mkdir()
    outside = tmp_path / 'elsewhere' / 'rollout.jsonl'
    outside.parent.mkdir()
    outside.write_text('{}\n', encoding='utf-8')
    (live / 'abc.name').write_text('n', encoding='utf-8')
    monkeypatch.setattr(session_menu.store, 'transcript_path',
                        lambda folder, sid: str(outside))
    moved = []
    monkeypatch.setattr(session_menu.shutil, 'move',
                        lambda src, dst: moved.append((src, dst)))

    errs = _move_session(str(live), str(arch), 'abc')

    assert errs == ['rollout.jsonl: outside the project folder, not moved']
    assert moved == []
    assert outside.exists()
    assert (live / 'abc.name').exists()


def test_same_file_sees_a_directory_symlink_as_the_folder_it_points_to(tmp_path):
    real = tmp_path / 'store'
    real.mkdir()
    link = tmp_path / 'store-link'
    _dir_link(link, real)

    assert _same_file(str(link), str(real)) is True
    assert _same_file(str(link / 'abc.jsonl'), str(real / 'abc.jsonl')) is True
    assert _same_file(str(real / 'a.jsonl'), str(real / 'b.jsonl')) is False
