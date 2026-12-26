"""fyq1486: S3 rows of Qwen review T-2725 (F1 and its sibling, F9, F11)."""
import json
import os
import threading
import time

import pytest

from archeus.core.execution import output
from claude_sessions import connections, memory


@pytest.fixture
def lock_state():
    roots, owner = set(memory._scan_lock_roots), dict(memory._scan_lock_owner)
    yield
    memory._scan_lock_roots.clear()
    memory._scan_lock_roots.update(roots)
    memory._scan_lock_owner.clear()
    memory._scan_lock_owner.update(owner)


def test_other_thread_clear_keeps_live_holder_lock_file(tmp_path, lock_state):
    # F1 sibling: our own pid in the file is not enough; only the thread that won the lock may clear it
    proj = str(tmp_path)
    assert memory.acquire_scan_lock(proj) is True
    t = threading.Thread(target=memory.clear_scan_lock, args=(proj,))
    t.start()
    t.join()
    assert os.path.exists(memory._scan_lock_path(proj))
    memory.clear_scan_lock(proj)


def test_owner_declined_clear_drops_its_bookkeeping(tmp_path, lock_state):
    # F1: the file now belongs to a live foreign pid, so the clear is declined; the owner thread
    # must still drop its root, or the next scan_guard on this thread skips the lock
    proj = str(tmp_path)
    assert memory.acquire_scan_lock(proj) is True
    p = memory._scan_lock_path(proj)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump({'pid': os.getppid(), 'updated': time.time(), 'started': '', 'progress': ''}, f)
    memory.clear_scan_lock(proj)
    assert memory._lock_root(proj) not in memory._scan_lock_roots
    with pytest.raises(memory.MemoryBusy):
        with memory.scan_guard(proj):
            pass


def test_unopenable_stream_reads_as_empty_not_an_error(tmp_path):
    # F9: a stream the process cannot open (here a directory: EACCES on Windows) is an empty answer
    stream = tmp_path / 'stream.jsonl'
    stream.mkdir()
    assert output._size(str(stream)) == 0
    assert output._window(str(stream), 0) == (0, False)


def test_duplicate_entity_id_adds_no_empty_module_group(tmp_path, monkeypatch):
    # F11: the second entity with a taken id must not create its module group with no children
    def ent(eid, name, module):
        return {'id': eid, 'name': name, 'repo': 'r', 'module': module, 'type': 'concept'}
    g = {'entities': [ent('e1', 'A', 'm1'), ent('e1', 'B', 'm2'), ent('e2', 'C', 'm1')],
         'relations': [{'source': 'B', 'target': 'C', 'rel': 'uses'}]}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: g)
    out = connections.build_memory_hierarchy(str(tmp_path))
    groups = {n['id'] for n in out['nodes'] if n.get('type') == 'module_group'}
    parents = {n.get('parent') for n in out['nodes']}
    assert [gid for gid in groups if gid not in parents] == []
    assert any(e['source'] == 'e1' and e['target'] == 'e2' for e in out['dep_edges'])
