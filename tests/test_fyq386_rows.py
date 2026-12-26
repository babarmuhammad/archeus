"""fyq386 rows (dev tools): delta20 Codex findings on the fyq372 code. Each test fails on the
defect its row names. Links are made with a junction (no privilege needed) or a symlink, and
the test is skipped when neither can be made."""

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TOOLS))


def _load(name, path=None):
    spec = importlib.util.spec_from_file_location(name, path or TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mutate_p11 = _load('mutate_p11')

from tools.pv20_mxc import fixtures  # noqa: E402


def _dead_pid():
    p = subprocess.Popen([sys.executable, '-c', 'pass'])
    p.wait()
    return p.pid


def _link_dir(link, target):
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except OSError:
        pass
    if os.name == 'nt' and subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                                          capture_output=True).returncode == 0:
        return
    pytest.skip('cannot create a symlink or junction on this host')


# tools/mutate_p11.py: an empty lock is a claim being written, not a stale one (delta20 1)

def test_tree_lock_refuses_a_young_empty_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    (tmp_path / mutate_p11.LOCK).write_text('', encoding='ascii')
    with pytest.raises(SystemExit, match='another mutation run'):
        with mutate_p11.tree_lock():
            pass


def test_tree_lock_replaces_an_old_empty_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    lock = tmp_path / mutate_p11.LOCK
    lock.write_text('', encoding='ascii')
    old = time.time() - 3600
    os.utime(lock, (old, old))
    with mutate_p11.tree_lock():
        assert lock.read_text(encoding='ascii') == str(os.getpid())
    assert not lock.exists()


def test_tree_lock_release_leaves_a_lock_now_owned_by_another_run(monkeypatch, tmp_path):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    lock = tmp_path / mutate_p11.LOCK
    other = str(_dead_pid())
    with mutate_p11.tree_lock():
        lock.write_text(other, encoding='ascii')
    assert lock.read_text(encoding='ascii') == other


# tools/pv20_mxc/fixtures.py: a reused root is checked without following links (delta20 2)

FIXTURE_UUID = '0b1f1f0e-2c3d-4e5f-8a9b-0c1d2e3f4a5b'


def test_create_root_refuses_a_junction_root_with_a_matching_marker(tmp_path):
    base = tmp_path / 'base'
    base.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / '.pv20-created').write_text(json.dumps({'fixture_uuid': FIXTURE_UUID}),
                                           encoding='utf-8')
    _link_dir(base / FIXTURE_UUID, outside)
    with pytest.raises(fixtures.Refused):
        fixtures.create_root(str(base), FIXTURE_UUID)
    assert sorted(p.name for p in outside.iterdir()) == ['.pv20-created']


def test_create_root_refuses_a_link_among_the_existing_descendants(tmp_path):
    base = tmp_path / 'base'
    root = base / FIXTURE_UUID
    root.mkdir(parents=True)
    (root / '.pv20-created').write_text(json.dumps({'fixture_uuid': FIXTURE_UUID}),
                                        encoding='utf-8')
    outside = tmp_path / 'outside'
    outside.mkdir()
    _link_dir(root / 'responses', outside)
    with pytest.raises(fixtures.Refused):
        fixtures.create_root(str(base), FIXTURE_UUID)
    assert list(outside.iterdir()) == []


# tools/pv20_mxc/fixtures.py: a failed exclusive temp open never deletes another writer's temp (delta20 3)

def test_write_json_failed_temp_open_keeps_another_writers_temp(tmp_path, monkeypatch):
    fixed = UUID('12345678-1234-5678-1234-567812345678')
    monkeypatch.setattr(fixtures, 'uuid4', lambda: fixed, raising=False)
    target = tmp_path / 'data.json'
    other = tmp_path / ('data.json.%s.pv20-tmp' % fixed.hex)
    other.write_bytes(b'OTHER WRITER')
    with pytest.raises(FileExistsError):
        fixtures.write_json(target, {'a': 1})
    assert other.read_bytes() == b'OTHER WRITER'
    assert not target.exists()
