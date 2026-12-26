"""POST /v1/meetings/import reads only files inside a known project root (owner
precedent, round 52: api_skill_install reads only from known project roots).
A path outside every root, a `..` escape and a link out of a root are 400s."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from archeus.core import ports, runtime
from v1.judge.http import TempCore
from v1.judge.support import FixtureRepo


def _core(archeus_home):
    return TempCore(archeus_home, ports=runtime.Ports(
        callers=[], preference=ports.FixedOwnCallPreference())).start()


def _root(tmp_path):
    return Path(FixtureRepo.create('layered-python', str(tmp_path)).path)


def _project(tc, root):
    r = tc.http('POST', '/v1/projects', body={'name': 'p', 'root_paths': [str(root)],
                                              'idempotency_key': 'p1'})
    assert r.status == 200
    return r.json()['project']['id']


def _import(tc, path, key):
    return tc.http('POST', '/v1/meetings/import', body={
        'path': str(path), 'held_at': '2026-09-01', 'idempotency_key': key})


def test_meeting_import_outside_project_roots_is_refused(archeus_home, tmp_path):
    root, outside = _root(tmp_path), tmp_path / 'outside'
    outside.mkdir()
    notes = outside / 'notes.md'
    notes.write_text('# Sync\n', encoding='utf-8')
    tc = _core(archeus_home)
    try:
        _project(tc, root)
        assert _import(tc, notes, 'm1').status == 400
    finally:
        tc.stop()


def test_meeting_import_inside_a_project_root_still_works(archeus_home, tmp_path):
    root = _root(tmp_path)
    (root / 'meetings').mkdir()
    notes = root / 'meetings' / 'sync.md'
    notes.write_text('# Sync\n', encoding='utf-8')
    tc = _core(archeus_home)
    try:
        _project(tc, root)
        ok = _import(tc, notes, 'm2')
        assert ok.status == 200 and ok.json()['meeting']['held_at'] == '2026-09-01'
    finally:
        tc.stop()


def test_meeting_import_dotdot_out_of_a_root_is_refused(archeus_home, tmp_path):
    root, outside = _root(tmp_path), tmp_path / 'outside'
    outside.mkdir()
    (outside / 'notes.md').write_text('# Sync\n', encoding='utf-8')
    tc = _core(archeus_home)
    try:
        _project(tc, root)
        escape = root / '..' / 'outside' / 'notes.md'
        assert _import(tc, escape, 'm3').status == 400
    finally:
        tc.stop()


def test_meeting_import_through_a_link_out_of_a_root_is_refused(archeus_home, tmp_path):
    root, outside = _root(tmp_path), tmp_path / 'outside'
    outside.mkdir()
    target = outside / 'notes.md'
    target.write_text('# Sync\n', encoding='utf-8')
    link = root / 'link.md'
    try:
        os.symlink(str(target), str(link))
    except OSError:
        pytest.skip('this account cannot create symbolic links')
    tc = _core(archeus_home)
    try:
        _project(tc, root)
        assert _import(tc, link, 'm4').status == 400
    finally:
        tc.stop()


@pytest.mark.skipif(sys.platform != 'win32', reason='directory junctions are Windows only')
def test_meeting_import_through_a_junction_out_of_a_root_is_refused(archeus_home, tmp_path):
    root, outside = _root(tmp_path), tmp_path / 'outside'
    outside.mkdir()
    (outside / 'notes.md').write_text('# Sync\n', encoding='utf-8')
    junction = root / 'jx'
    made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(junction), str(outside)],
                          capture_output=True)
    if made.returncode != 0:
        pytest.skip('this account cannot create directory junctions')
    tc = _core(archeus_home)
    try:
        _project(tc, root)
        assert _import(tc, junction / 'notes.md', 'm5').status == 400
    finally:
        tc.stop()
