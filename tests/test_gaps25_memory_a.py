"""T-1745 · Round-28 gap probes for claude_sessions/memory.py: graph load and save
across the two mirrors, BOM and CR line endings, the shrink snapshot, the scan
guard, and the bounded helpers that feed a refresh.

Probes (line numbers at the pv20-fxi3 worktree):
 1. memory.py:90-99 with 133-150  a corrupt first graph.json loads as empty, and the
                                  save writes that empty graph over the healthy second
                                  mirror (strict xfail)
 2. memory.py:115-117             a BOM graph is read by load_memory but the shrink
                                  snapshot json.loads raises on U+FEFF and skips it
                                  (strict xfail)
 3. memory.py:90-99, jsonstore.py:33-41  BOM, CRLF and CR-only graphs load with their entities
 4. memory.py:57-63 with 133-150  empty project_path writes only under proj_folder, never the cwd
 5. memory.py:1011-1026           _reserve_for_new: half the budget to never-covered units,
                                  the rest keeps its order
 6. memory.py:733-746             _representative caps at MODULE_MAX_FILES, interface names first
 7. memory.py:749-758             _unit_corpus stops before PER_BATCH_CHARS and never cuts a file
 8. memory.py:265-294             scan_guard: live foreign holder raises MemoryBusy, nested is a
                                  no-op, own lock is cleared even when the body raises
 9. memory.py:906-935             _changed_units: a unit file that vanished before hashing does
                                  not raise and its unit is queued

Every path is under tmp_path. _mem_dirs is faked where two mirrors are needed,
diffview.record is a recorder, and _pid_alive is faked. No subprocess, no
network, no model call.
"""
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from claude_sessions import diffview, memory

GRAPH = memory.GRAPH_NAME
BOM = b'\xef\xbb\xbf'
XFAIL_LOAD = ('memory.py:90-99 load_memory returns the empty graph when the first '
              'graph.json is corrupt and never tries the second mirror; save_memory '
              '(memory.py:139-149) then writes that empty graph over the healthy copy. '
              'Not a fixture mistake: jsonstore quarantines the first file and the '
              'second is a real, valid graph.')
XFAIL_BOM = ('memory.py:115-117 reads the graph with encoding utf-8 and json.loads, which '
             'rejects a leading U+FEFF, so the shrink snapshot is silently skipped for a '
             'BOM graph that load_memory (jsonstore, utf-8-sig) reads fine. Not a fixture '
             'mistake: test 3 shows the same file loads.')


def _graph(names):
    return {'schema_version': memory.SCHEMA_VERSION,
            'entities': [{'name': n, 'type': 'concept', 'repo': 'r', 'module': 'm',
                          'summary': '', 'valid': True, 'hits': 0} for n in names]}


def _bytes(obj):
    return json.dumps(obj).encode('utf-8')


def _put(d, data):
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    (d / GRAPH).write_bytes(data)


def _names(d):
    p = Path(d) / GRAPH
    if not p.is_file():
        return []
    return [e['name'] for e in json.loads(p.read_bytes().decode('utf-8-sig'))['entities']]


def _write(path, text=''):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return str(path)


@pytest.fixture
def env(monkeypatch, tmp_path):
    a = tmp_path / 'a'
    b = tmp_path / 'b'
    recorded = []
    monkeypatch.setattr(memory, '_mem_dirs', lambda pp, pf: [str(a), str(b)])
    monkeypatch.setattr(diffview, 'record', lambda *args: recorded.append(args))
    return SimpleNamespace(a=a, b=b, recorded=recorded,
                           proj=str(tmp_path / 'proj'), folder=str(tmp_path / 'folder'))


@pytest.mark.xfail(strict=True, reason=XFAIL_LOAD)
def test_corrupt_first_mirror_does_not_erase_healthy_second(env):
    _put(env.a, b'not json {')
    _put(env.b, _bytes(_graph(['x'])))
    mem = memory.load_memory(env.proj, env.folder)
    memory.save_memory(env.proj, env.folder, mem)
    assert _names(env.b) == ['x']


@pytest.mark.xfail(strict=True, reason=XFAIL_BOM)
def test_bom_graph_gets_shrink_snapshot(env):
    _put(env.a, BOM + _bytes(_graph(['x', 'y', 'z'])))
    memory._snapshot_if_shrinking(env.proj, env.folder, _graph(['x', 'y']))
    assert env.recorded


@pytest.mark.parametrize('prefix,newline', [(BOM, b'\n'), (b'', b'\r\n'), (b'', b'\r')],
                         ids=['bom', 'crlf', 'cr-only'])
def test_graph_encodings_load_with_their_entities(env, prefix, newline):
    body = json.dumps(_graph(['x', 'y']), indent=2).replace('\n', newline.decode()).encode()
    _put(env.a, prefix + body)
    mem = memory.load_memory(env.proj, env.folder)
    assert [e['name'] for e in mem['entities']] == ['x', 'y']


def test_empty_project_path_writes_only_under_folder(monkeypatch, tmp_path):
    cwd = tmp_path / 'cwd'
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    folder = tmp_path / 'folder'
    assert memory.save_memory('', str(folder), _graph(['x'])) is True
    assert list(cwd.iterdir()) == []
    assert _names(os.path.join(str(folder), memory.MEM_SUBDIR)) == ['x']


def test_reserve_for_new_front_loads_half_the_budget():
    mem = {'entities': [{'repo': 'r', 'module': 'c0'}, {'repo': 'r', 'module': 'c1'}]}
    todo = [('r', 'c0', []), ('r', 'c1', []), ('r', 'n0', []),
            ('r', 'n1', []), ('r', 'n2', []), ('r', 'n3', [])]
    out = memory._reserve_for_new(todo, 4, mem)
    assert [u[1] for u in out] == ['n0', 'n1', 'c0', 'c1', 'n2', 'n3']
    assert memory._reserve_for_new(todo, 1, mem)[0][1] == 'n0'


def test_representative_caps_and_prefers_interface_names(tmp_path):
    files = [_write(tmp_path / 'pkg' / f'mod{i:02d}.py') for i in range(30)]
    files.append(_write(tmp_path / 'pkg' / 'service.py'))
    out = memory._representative(files)
    assert len(out) == memory.MODULE_MAX_FILES
    assert out[0].endswith('service.py')


def test_unit_corpus_stops_before_budget_and_keeps_files_whole(tmp_path):
    files = [_write(tmp_path / f'file{i:02d}.py', 'a' * 4000) for i in range(12)]
    corpus = memory._unit_corpus(str(tmp_path), files)
    assert len(corpus) <= memory.PER_BATCH_CHARS
    assert len(corpus) > memory.PER_BATCH_CHARS - 4100
    assert corpus.count('a') == 4000 * corpus.count('### FILE:')


@pytest.fixture
def guard_env(monkeypatch):
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_root', None)
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)


def _lock_file(proj):
    return os.path.join(str(proj), memory.MEM_SUBDIR, memory.SCAN_LOCK)


def test_scan_guard_refuses_live_foreign_holder(guard_env, tmp_path):
    proj = tmp_path / 'proj'
    _write(_lock_file(proj), json.dumps({'pid': 4242, 'started': '',
                                         'updated': time.time(), 'progress': 'other'}))
    with pytest.raises(memory.MemoryBusy):
        with memory.scan_guard(str(proj)):
            pass
    assert os.path.isfile(_lock_file(proj))


def test_scan_guard_nested_is_noop_and_outer_clears(guard_env, tmp_path):
    proj = str(tmp_path / 'proj')
    with memory.scan_guard(proj) as outer:
        assert outer.mine
        with memory.scan_guard(proj) as inner:
            assert not inner.mine
        assert os.path.isfile(_lock_file(proj))
    assert not os.path.exists(_lock_file(proj))


def test_scan_guard_clears_own_lock_on_error(guard_env, tmp_path):
    proj = str(tmp_path / 'proj')
    with pytest.raises(RuntimeError):
        with memory.scan_guard(proj):
            raise RuntimeError('boom')
    assert not os.path.exists(_lock_file(proj))
    assert os.path.abspath(proj) not in memory._scan_lock_roots


def test_changed_units_tolerates_a_file_that_vanished(tmp_path):
    root = str(tmp_path / 'repo')
    os.makedirs(root)
    gone = os.path.join(root, 'gone.py')
    mem = {'entities': [{'repo': 'r', 'module': 'm', 'name': 'x', 'valid': True}],
           'provenance': {'gone.py': {'hash': 'h', 'sig': None}}}
    todo, deleted, _cur = memory._changed_units(root, [('r', 'm', [gone])], mem)
    assert len(todo) == 1
    assert deleted == []
