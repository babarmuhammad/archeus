"""Gap tests for memory.py graph snapshot on shrink and the save fan-out
(_snapshot_if_shrinking, save_memory).

Both memory folders are tmp_path subfolders through a _mem_dirs fake, and
diffview.record is a recorder. The graph write is the real atomic writer, so
it runs inside tmp_path only.
"""
import json
import os
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import diffview, memory

GRAPH = memory.GRAPH_NAME


@pytest.fixture
def env(monkeypatch, tmp_path):
    a = tmp_path / 'a'
    b = tmp_path / 'b'
    recorded = []
    monkeypatch.setattr(memory, '_mem_dirs', lambda pp, pf: [str(a), str(b)])
    monkeypatch.setattr(diffview, 'record', lambda *args: recorded.append(args))
    return SimpleNamespace(a=a, b=b, recorded=recorded,
                           proj=str(tmp_path / 'proj'), folder=str(tmp_path / 'folder'))


def _graph(names):
    return {'entities': [{'name': n, 'repo': 'r', 'module': 'm'} for n in names]}


def _put(folder, graph, text=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / GRAPH).write_text(text if text is not None else json.dumps(graph),
                                encoding='utf-8')
    return (folder / GRAPH).read_text(encoding='utf-8')


def test_snapshot_no_prior_graph(env):
    new = _graph(['x'])
    assert memory.save_memory(env.proj, env.folder, new) is True
    assert env.recorded == []
    assert json.loads((env.a / GRAPH).read_text(encoding='utf-8')) == new
    assert json.loads((env.b / GRAPH).read_text(encoding='utf-8')) == new


@pytest.mark.parametrize('new_names', [['x', 'y'], ['x', 'y', 'z']])
def test_snapshot_skipped_when_not_shrinking(env, new_names):
    _put(env.a, _graph(['x', 'y']))
    memory._snapshot_if_shrinking(env.proj, env.folder, _graph(new_names))
    assert env.recorded == []


def test_snapshot_on_shrink_records_old_text(env):
    old_text = _put(env.a, _graph(['x', 'y', 'z']))
    new = _graph(['x', 'y'])
    memory._snapshot_if_shrinking(env.proj, env.folder, new)
    assert env.recorded == [(env.proj, env.folder, 'memory_graph',
                             old_text, json.dumps(new, indent=1))]


@pytest.mark.parametrize('bad', ['not json {', '[1, 2]'])
def test_snapshot_corrupt_old_file_returns(env, bad):
    _put(env.a, None, text=bad)
    memory._snapshot_if_shrinking(env.proj, env.folder, _graph([]))
    assert env.recorded == []
    assert memory.save_memory(env.proj, env.folder, _graph(['x'])) is True


def test_snapshot_failure_never_blocks_save(env, monkeypatch):
    _put(env.a, _graph(['x', 'y', 'z']))

    def boom(*args):
        raise RuntimeError('diff store down')
    monkeypatch.setattr(diffview, 'record', boom)
    new = _graph(['x'])
    assert memory.save_memory(env.proj, env.folder, new) is True
    assert json.loads((env.a / GRAPH).read_text(encoding='utf-8')) == new


def test_save_memory_fan_out_and_partial_success(env, monkeypatch):
    real = _c.write_json_atomic

    def only_b(path, obj, **kw):
        if str(path).startswith(str(env.a)):
            return False
        return real(path, obj, **kw)
    monkeypatch.setattr(_c, 'write_json_atomic', only_b)
    new = _graph(['x'])
    assert memory.save_memory(env.proj, env.folder, new) is True
    assert not (env.a / GRAPH).exists()
    assert json.loads((env.b / GRAPH).read_text(encoding='utf-8')) == new


def test_save_memory_all_writes_fail_returns_false(env):
    env.a.write_text('a file where a folder should be', encoding='utf-8')
    env.b.write_text('a file where a folder should be', encoding='utf-8')
    assert memory.save_memory(env.proj, env.folder, _graph(['x'])) is False


def test_snapshot_uses_first_existing_graph(env):
    b_text = _put(env.b, _graph(['x', 'y', 'z']))
    new = _graph(['x'])
    memory._snapshot_if_shrinking(env.proj, env.folder, new)
    assert env.recorded == [(env.proj, env.folder, 'memory_graph',
                             b_text, json.dumps(new, indent=1))]


@pytest.mark.xfail(strict=True, reason=(
    'memory.py:120-121 compares entity counts, so a save that evicts N and adds N '
    'takes no snapshot; the _snapshot_if_shrinking docstring (memory.py:105-111) '
    'says eviction must be snapshotted. Real path: _refresh_locked adds entities '
    'and _consolidate evicts them (memory.py:1476-1488) before save_memory at '
    'memory.py:1291'))
def test_snapshot_net_count_probe(env):
    old_text = _put(env.a, _graph(['x1', 'x2', 'x3']))
    new = _graph(['y1', 'y2', 'y3'])
    memory._snapshot_if_shrinking(env.proj, env.folder, new)
    assert env.recorded == [(env.proj, env.folder, 'memory_graph',
                             old_text, json.dumps(new, indent=1))]


def test_snapshot_mem_dirs_raise_swallowed(monkeypatch, env):
    def raising(pp, pf):
        raise RuntimeError('no folders')
    monkeypatch.setattr(memory, '_mem_dirs', raising)
    assert memory._snapshot_if_shrinking(env.proj, env.folder, _graph([])) is None
    assert env.recorded == []
