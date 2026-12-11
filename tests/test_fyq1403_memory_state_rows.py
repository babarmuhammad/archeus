"""fyq1403: memory scan lock, connections entities, jsonstore save, history diff reads, temp dir, atomic replace."""
import json
import os
import tempfile
import threading
import time

import pytest

from claude_sessions import config, connections, diffview, gui_api, jsonstore, memory


def _lock_file(project):
    p = memory._scan_lock_path(str(project))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


@pytest.fixture
def lock_state():
    roots, owner = set(memory._scan_lock_roots), dict(memory._scan_lock_owner)
    yield
    memory._scan_lock_roots.clear()
    memory._scan_lock_roots.update(roots)
    memory._scan_lock_owner.clear()
    memory._scan_lock_owner.update(owner)


@pytest.mark.xfail(strict=True, reason='OWNER: test_gaps15_memory_a.py::test_garbage_lock_removed pins a young '
                   'unparsable lock as stale; treating it as in progress (T-2688 F5) needs that pin updated. '
                   'Recommendation: a young unparsable claim is in progress, and the pin uses an old mtime.')
def test_partial_json_claim_younger_than_window_is_in_progress(tmp_path, lock_state):
    # the no-hardlink fallback writes JSON in chunks; a kill mid-write leaves a non-empty partial file
    p = _lock_file(tmp_path)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('{"pid": 4242, "upd')
    assert memory._read_scan_lock(str(tmp_path)) == {}
    memory.clear_scan_lock(str(tmp_path))
    assert os.path.exists(p)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='coordinator deferral (fyq1486, T-2725 F1): a declined clear by the owning thread '
                          'drops its root now; this pin asserts the root stays. Remove the xfail when the pin is updated.')
def test_declined_clear_keeps_live_owner_bookkeeping(tmp_path, lock_state):
    # a young empty claim (no pid yet) is in progress: the clear is declined, so the owner's root must stay
    root = memory._lock_root(str(tmp_path))
    memory._scan_lock_roots.add(root)
    memory._scan_lock_owner[root] = threading.get_ident()
    p = _lock_file(tmp_path)
    open(p, 'w').close()
    memory.clear_scan_lock(str(tmp_path))
    assert os.path.exists(p)
    assert root in memory._scan_lock_roots
    assert memory._scan_lock_owner.get(root) == threading.get_ident()


def _entity(eid, name, **kw):
    e = {'id': eid, 'name': name, 'repo': 'r', 'module': 'm', 'type': 'concept'}
    e.update(kw)
    return e


def test_duplicate_entity_id_first_writer_wins(tmp_path, monkeypatch):
    g = {'entities': [_entity('e1', 'A', summary='first'), _entity('e1', 'B', summary='second')],
         'relations': []}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: g)
    out = connections.build_memory_hierarchy(str(tmp_path))
    node = next(n for n in out['nodes'] if n['id'] == 'e1')
    assert node['label'] == 'A'
    assert node['summary'] == 'first'


def test_relation_to_skipped_duplicate_entity_still_resolves(tmp_path, monkeypatch):
    # pin: the skipped duplicate's name still maps to the winning node, so its relations survive
    g = {'entities': [_entity('e1', 'A'), _entity('e1', 'B'), _entity('e2', 'C')],
         'relations': [{'source': 'B', 'target': 'C', 'rel': 'uses'}]}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: g)
    out = connections.build_memory_hierarchy(str(tmp_path))
    assert any(e['source'] == 'e1' and e['target'] == 'e2' for e in out['dep_edges'])


def test_save_clears_last_corruption(tmp_path, monkeypatch):
    monkeypatch.setattr(jsonstore, 'last_corruption', {})
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, '_os_error', set())
    f = tmp_path / 'state.json'
    f.write_text('{truncated', encoding='utf-8')
    jsonstore.load(str(f), default={})
    key = os.path.abspath(str(f))
    assert key in jsonstore.last_corruption
    assert jsonstore.save(str(f), {'a': 1}) is True
    assert key not in jsonstore.last_corruption


def test_snapshot_reads_graph_with_the_same_bytes_as_restore(tmp_path, monkeypatch):
    mem = tmp_path / 'mem'
    mem.mkdir()
    (mem / memory.GRAPH_NAME).write_bytes(
        b'{"entities": [{"name": "caf\xe9", "repo": "r"}, {"name": "b", "repo": "r"}], "relations": []}')
    monkeypatch.setattr(memory, '_mem_dirs', lambda p, f: [str(mem)])
    seen = {}
    monkeypatch.setattr(diffview, 'record', lambda p, f, key, old, new: seen.update(old=old))
    memory._snapshot_if_shrinking(str(tmp_path), None, {'entities': [{'name': 'b', 'repo': 'r'}]})
    assert '\udce9' in seen['old']


def test_history_diff_live_side_uses_restore_reader(tmp_path, monkeypatch):
    live = tmp_path / 'graph.json'
    raw = b'{"entities": [{"name": "caf\xe9", "repo": "r"}], "relations": []}'
    live.write_bytes(raw)
    snap = raw.decode('utf-8', errors='surrogateescape')
    monkeypatch.setattr(gui_api, '_known_project', lambda p: str(tmp_path))
    monkeypatch.setattr(gui_api, '_folder', lambda c, e: None)
    monkeypatch.setattr(diffview, 'read_version', lambda *a: snap)
    monkeypatch.setattr(diffview, 'target_path', lambda *a: str(live))
    res = gui_api.api_history_diff({'path': str(tmp_path), 'enc': 'x', 'key': 'memory_graph', 'ts': '1'}, {})
    assert not [l for l in res['diff'] if l.startswith(('+ ', '- '))]


def test_config_temp_dir_is_user_state_folder_on_posix(tmp_path, monkeypatch):
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path))
    monkeypatch.delenv('XDG_STATE_HOME', raising=False)
    want = os.path.join(str(tmp_path), '.local', 'state', 'archeus')
    assert config._temp_dir(os_name='posix') == want and os.path.isdir(want)
    monkeypatch.setenv('XDG_STATE_HOME', str(tmp_path / 'xdg'))
    assert config._temp_dir(os_name='posix') == os.path.join(str(tmp_path / 'xdg'), 'archeus')
    assert config._temp_dir(os_name='nt') == tempfile.gettempdir()


def test_write_atomic_late_retry_cannot_replace_newer_write(tmp_path, monkeypatch):
    target = tmp_path / 'settings.json'
    real_replace = os.replace
    failed = []

    def replace(src, dst):
        if not failed and threading.current_thread() is threading.main_thread():
            failed.append(src)
            raise PermissionError('reader holds the target')
        return real_replace(src, dst)

    def fake_sleep(_s):
        # the older writer is backing off; a newer writer lands on the same path meanwhile
        w = threading.Thread(target=config.write_atomic, args=(str(target), 'NEW'))
        w.start()
        w.join(0.3)
        fake_sleep.writer = w

    monkeypatch.setattr(os, 'replace', replace)
    monkeypatch.setattr(config.time, 'sleep', fake_sleep)
    assert config.write_atomic(str(target), 'OLD') is True
    fake_sleep.writer.join(5)
    assert target.read_text(encoding='utf-8') == 'NEW'
