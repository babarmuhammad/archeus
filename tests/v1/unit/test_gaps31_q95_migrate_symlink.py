import os
import subprocess

import pytest

from claude_sessions import migrate


def _link_dir(target, link):
    # a symlink, or on Windows a junction (needs no privilege); False if neither works
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        if os.name != 'nt':
            return False
    return subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                          capture_output=True).returncode == 0


def test_move_never_merges_through_a_symlinked_src(tmp_path):
    shared = tmp_path / 'shared'
    shared.mkdir()
    (shared / 'graph.json').write_text('precious', encoding='utf-8')
    old_memory = tmp_path / 'old' / 'memory'
    old_memory.parent.mkdir()
    if not _link_dir(str(shared), str(old_memory)):
        pytest.skip('no symlink or junction support')
    new_memory = tmp_path / 'new' / 'memory'
    new_memory.mkdir(parents=True)

    moved, failed = [], []
    migrate._move(str(old_memory), str(new_memory), moved, failed)

    assert (shared / 'graph.json').read_text(encoding='utf-8') == 'precious'
    assert os.path.exists(str(old_memory))
    assert moved == []
    assert [s for s, _r in failed] == [str(old_memory)]


def test_move_never_merges_through_a_symlinked_dst(tmp_path):
    old_memory = tmp_path / 'old' / 'memory'
    old_memory.mkdir(parents=True)
    (old_memory / 'lesson.md').write_text('lesson', encoding='utf-8')
    shared = tmp_path / 'shared'
    shared.mkdir()
    new_memory = tmp_path / 'new' / 'memory'
    new_memory.parent.mkdir()
    if not _link_dir(str(shared), str(new_memory)):
        pytest.skip('no symlink or junction support')

    moved, failed = [], []
    migrate._move(str(old_memory), str(new_memory), moved, failed)

    assert not (shared / 'lesson.md').exists(), 'the entry was written into the shared dir'
    assert (old_memory / 'lesson.md').read_text(encoding='utf-8') == 'lesson'
    assert moved == []
    assert [s for s, _r in failed] == [str(old_memory)]


def test_two_plain_directories_still_merge_entry_by_entry(tmp_path):
    src = tmp_path / 'old' / 'memory'
    dst = tmp_path / 'new' / 'memory'
    src.mkdir(parents=True)
    dst.mkdir(parents=True)
    (src / 'graph.json').write_text('{"entities": ["moved"]}', encoding='utf-8')
    (src / 'notes.md').write_text('# moved too', encoding='utf-8')
    (dst / 'dirty.log').write_text('live sidecar', encoding='utf-8')

    moved, failed = [], []
    migrate._move(str(src), str(dst), moved, failed)

    assert (dst / 'graph.json').read_text(encoding='utf-8') == '{"entities": ["moved"]}'
    assert (dst / 'notes.md').read_text(encoding='utf-8') == '# moved too'
    assert (dst / 'dirty.log').read_text(encoding='utf-8') == 'live sidecar'
    assert not src.exists()
    assert sorted(moved) == sorted([(str(src / 'graph.json'), str(dst / 'graph.json')),
                                    (str(src / 'notes.md'), str(dst / 'notes.md'))])
    assert failed == []

    src2 = tmp_path / 'old2' / 'memory'
    dst2 = tmp_path / 'new2' / 'memory'
    src2.mkdir(parents=True)
    dst2.mkdir(parents=True)
    (src2 / 'dirty.log').write_text('stale', encoding='utf-8')
    (dst2 / 'dirty.log').write_text('live', encoding='utf-8')

    moved2, failed2 = [], []
    migrate._move(str(src2), str(dst2), moved2, failed2)

    assert (dst2 / 'dirty.log').read_text(encoding='utf-8') == 'live'
    assert (src2 / 'dirty.log').read_text(encoding='utf-8') == 'stale'
    assert moved2 == []
    assert failed2 == []


def test_a_symlink_to_a_file_is_still_renamed_as_one_object(tmp_path):
    target = tmp_path / 'shared' / 'graph.json'
    target.parent.mkdir()
    target.write_text('precious bytes', encoding='utf-8')
    src_link = tmp_path / 'old' / 'memory'
    src_link.parent.mkdir()
    try:
        os.symlink(str(target), str(src_link))
    except OSError:
        pytest.skip('no symlink support')
    dst = tmp_path / 'new' / 'memory'
    dst.parent.mkdir()

    moved, failed = [], []
    migrate._move(str(src_link), str(dst), moved, failed)

    assert os.path.islink(str(dst))
    # Windows reports the target in its extended form, \\?\ in front
    assert os.readlink(str(dst)).removeprefix('\\\\?\\') == str(target)
    assert target.read_text(encoding='utf-8') == 'precious bytes'
    assert failed == []
    assert moved == [(str(src_link), str(dst))]


def test_a_missing_source_is_a_noop_not_a_failure(tmp_path):
    moved, failed = [], []
    migrate._move(str(tmp_path / 'nope'), str(tmp_path / 'dst'), moved, failed)
    assert moved == []
    assert failed == []
