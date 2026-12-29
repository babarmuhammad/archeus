"""Gap tests for memory.py change signatures, changed-unit detection and the
freshness stamp (_file_sig, _changed_units, _stamp_fresh).

Units and graphs are built under tmp_path. The content hash is the real
sha256 of the bytes written, and the hash count goes through a wrapper around
workspace._sha256_file. update_manifest and the log are recorders.
"""
import hashlib
import os
from pathlib import Path

import pytest

from claude_sessions import memory, workspace


def _write(path, text='hello'):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return str(path)


def _sha(text='hello'):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


@pytest.fixture
def root(tmp_path):
    r = tmp_path / 'repo'
    r.mkdir()
    return str(r)


@pytest.fixture
def hashes(monkeypatch):
    calls = []
    real = workspace._sha256_file

    def counting(path):
        calls.append(path)
        return real(path)
    monkeypatch.setattr(workspace, '_sha256_file', counting)
    return calls


def test_file_sig_present_and_missing(tmp_path):
    f = _write(tmp_path / 'a.py')
    st = os.stat(f)
    assert memory._file_sig(f) == [st.st_mtime_ns, st.st_size]
    assert memory._file_sig(str(tmp_path / 'missing.py')) is None


def test_changed_units_fast_path_skips_hash(root, hashes):
    f = _write(os.path.join(root, 'a.py'))
    sig = memory._file_sig(f)
    rel = memory._rel(root, f)
    mem = {'entities': [{'repo': 'r', 'module': 'm'}],
           'provenance': {rel: {'hash': 'HH', 'sig': sig}}}
    todo, deleted, cur = memory._changed_units(root, [('r', 'm', [f])], mem)
    assert hashes == []
    assert todo == []
    assert deleted == []
    assert cur == {rel: {'hash': 'HH', 'sig': sig}}


def test_changed_units_touch_without_change(root, hashes):
    f = _write(os.path.join(root, 'a.py'))
    rel = memory._rel(root, f)
    sig = memory._file_sig(f)
    mem = {'entities': [{'repo': 'r', 'module': 'm'}],
           'provenance': {rel: {'hash': _sha(), 'sig': [0, 0]}}}
    todo, deleted, cur = memory._changed_units(root, [('r', 'm', [f])], mem)
    assert len(hashes) == 1
    assert todo == []
    assert cur == {rel: {'hash': _sha(), 'sig': sig}}


def test_changed_units_new_file_is_todo(root, hashes):
    f = _write(os.path.join(root, 'a.py'))
    rel = memory._rel(root, f)
    units = [('r', 'm', [f])]
    todo, deleted, cur = memory._changed_units(root, units, {})
    assert todo == units
    assert deleted == []
    assert cur[rel]['hash'] == _sha()


def test_changed_units_deleted_reported(root, hashes):
    f = _write(os.path.join(root, 'a.py'))
    rel = memory._rel(root, f)
    gone = memory._rel(root, os.path.join(root, 'gone.py'))
    mem = {'entities': [{'repo': 'r', 'module': 'm'}],
           'provenance': {rel: {'hash': _sha(), 'sig': memory._file_sig(f)},
                          gone: {'hash': 'x', 'sig': None}}}
    todo, deleted, cur = memory._changed_units(root, [('r', 'm', [f])], mem)
    assert todo == []
    assert deleted == [gone]


def test_changed_units_key_drift_and_empty_graph(root, hashes):
    f = _write(os.path.join(root, 'a.py'))
    g = _write(os.path.join(root, 'b.py'))
    prov = {memory._rel(root, f): {'hash': _sha(), 'sig': memory._file_sig(f)},
            memory._rel(root, g): {'hash': _sha(), 'sig': memory._file_sig(g)}}
    units = [('r', 'm', [f]), ('r', 'm', [g])]

    drift = {'entities': [{'repo': 'other', 'module': 'x'}], 'provenance': prov}
    todo, _, _ = memory._changed_units(root, units, drift)
    assert todo == [('r', 'm', [f])]

    empty = {'entities': [], 'provenance': prov}
    todo, _, _ = memory._changed_units(root, units, empty)
    assert todo == []


def test_changed_units_vanished_file_marked_changed(root, hashes):
    gone = os.path.join(root, 'gone.py')
    rel = memory._rel(root, gone)
    mem = {'entities': [{'repo': 'r', 'module': 'm'}],
           'provenance': {rel: {'hash': 'abc', 'sig': [1, 2]}}}
    todo, deleted, cur = memory._changed_units(root, [('r', 'm', [gone])], mem)
    assert todo == [('r', 'm', [gone])]
    assert cur == {rel: {'hash': '', 'sig': None}}


def test_stamp_fresh_calls_manifest(monkeypatch):
    calls = []
    monkeypatch.setattr(workspace, 'update_manifest',
                        lambda *a, **k: calls.append((a, k)))
    memory._stamp_fresh('P', 'F')
    assert calls == [(('P', 'F', 'memory'), {})]


def test_stamp_fresh_swallows_and_logs(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError('manifest locked')
    monkeypatch.setattr(workspace, 'update_manifest', boom)
    logged = []
    monkeypatch.setattr(memory._c.log, 'exception',
                        lambda msg, *a, **k: logged.append(msg))
    memory._stamp_fresh('P', 'F')
    assert logged == ['memory: freshness stamp failed']


def test_changed_units_no_provenance_no_units():
    assert memory._changed_units('/unused', [], {}) == ([], [], {})
