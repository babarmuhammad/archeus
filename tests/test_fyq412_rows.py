import os
import subprocess

import pytest

from archeus.core.execution import canonical as C


def _junction(link, target):
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _glob(tmp_path, pattern):
    return C.canonicalise('Glob', {'path': '.', 'pattern': pattern}, {'workdir': str(tmp_path)})


def test_glob_with_many_hidden_entries_and_few_matches_is_not_held(tmp_path):
    objects = tmp_path / '.git' / 'objects'
    objects.mkdir(parents=True)
    for i in range(2500):
        (objects / ('o%d' % i)).write_text('x', encoding='utf-8')
    (tmp_path / 'notes.md').write_text('x', encoding='utf-8')
    actions, unclassified = _glob(tmp_path, '**/*.md')
    assert not unclassified
    assert actions[0].paths[1:] == ()


def test_glob_with_more_outside_entries_than_the_match_cap_is_held(monkeypatch, tmp_path):
    if os.name != 'nt':
        pytest.skip('junction')
    outside = tmp_path / 'outside'
    outside.mkdir()
    ws = tmp_path / 'ws'
    ws.mkdir()
    monkeypatch.setattr(C, '_GLOB_MATCH_CAP', 2)
    for i in range(3):
        target = tmp_path / ('t%d' % i)
        target.mkdir()
        _junction(ws / ('j%d' % i), target)
    _actions, unclassified = _glob(ws, '**/*')
    assert unclassified


def test_junction_out_of_workspace_is_reported_and_not_walked(tmp_path):
    if os.name != 'nt':
        pytest.skip('junction')
    ws = tmp_path / 'ws'
    ws.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'secret.txt').write_text('x', encoding='utf-8')
    _junction(ws / 'link', outside)
    actions, unclassified = _glob(ws, '**/*')
    assert not unclassified
    paths = actions[0].paths
    assert any(os.path.normcase(str(p)) == os.path.normcase(str(ws / 'link')) for p in paths)
    assert not any('secret.txt' in str(p) for p in paths)


def test_junction_back_into_workspace_does_not_hold_the_walk(tmp_path):
    if os.name != 'nt':
        pytest.skip('junction')
    (tmp_path / 'a.md').write_text('x', encoding='utf-8')
    _junction(tmp_path / 'loop', tmp_path)
    _actions, unclassified = _glob(tmp_path, '**/*.md')
    assert not unclassified


def test_unreadable_subdirectory_still_holds_the_glob(monkeypatch, tmp_path):
    (tmp_path / 'a.md').write_text('x', encoding='utf-8')

    def walk(top, onerror=None, **_kw):
        onerror(PermissionError(13, 'denied', top))
        return iter(())

    monkeypatch.setattr(C.os, 'walk', walk)
    _actions, unclassified = _glob(tmp_path, '**/*.md')
    assert unclassified


def test_a_link_out_of_the_workspace_inside_a_hidden_folder_is_reported(monkeypatch, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    ws = tmp_path / 'ws'
    hidden = ws / '.cache' / 'deep'
    hidden.mkdir(parents=True)
    for i in range(5):
        (hidden / ('f%d' % i)).write_text('x', encoding='utf-8')
    if os.name == 'nt':
        _junction(hidden / 'link', outside)
    else:
        os.symlink(outside, hidden / 'link')
    monkeypatch.setattr(C, '_GLOB_STAR_CAP', 3)
    actions, unclassified = _glob(ws, '**/*.md')
    assert not unclassified
    assert [os.path.basename(str(p)) for p in actions[0].paths[1:]] == [
        'link' if os.name == 'nt' else 'outside']


def test_hidden_entries_still_count_against_the_large_cap(monkeypatch, tmp_path):
    hidden = tmp_path / '.git'
    hidden.mkdir()
    for i in range(5):
        (hidden / ('o%d' % i)).write_text('x', encoding='utf-8')
    monkeypatch.setattr(C, '_GLOB_CAP', 3)
    _actions, unclassified = _glob(tmp_path, '**/*.md')
    assert unclassified


@pytest.mark.parametrize('pattern', ['.git/**', '**/.git/*', '{.git,src}/**', '.*/**'])
def test_a_pattern_that_names_a_hidden_folder_is_counted_in_full(monkeypatch, tmp_path, pattern):
    hidden = tmp_path / '.git'
    hidden.mkdir()
    for i in range(5):
        (hidden / ('o%d' % i)).write_text('x', encoding='utf-8')
    monkeypatch.setattr(C, '_GLOB_STAR_CAP', 3)
    _actions, unclassified = _glob(tmp_path, pattern)
    assert unclassified
