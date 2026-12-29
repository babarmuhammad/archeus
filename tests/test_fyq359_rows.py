"""Triage r54 rows built on the fyq359 branch: the quarantine ledger reads only what was
appended since the last pass (T-9050 #8), a confined walk refuses a root that vanished
(T-9050 #4), and a runtime stage refuses once leftover attempts pile up (T-9052 #8).
Nothing here deletes a leftover.

Seams: the quarantine log is a tmp_path file, the runtime folder is a tmp_path folder.
"""

import hashlib
import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.infra import paths
from archeus.node import isolation
from archeus.node import staging


def _released(execution_id):
    return json.dumps({'op': 'released', 'execution_id': execution_id, 'at': 1.0},
                      sort_keys=True) + '\n'


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    log = tmp_path / 'quarantine.jsonl'
    monkeypatch.setattr(isolation, 'quarantine_log', lambda: str(log))
    obj = object.__new__(isolation.Isolation)
    obj.faults, obj._released, obj._confined = {}, set(), set()
    obj._reconciled, obj.invalid, obj.notes = {}, {}, []
    obj._note = obj.notes.append
    obj._report_invalid = lambda key, problem: obj.invalid.setdefault(key, problem)
    obj._boundary = object()
    obj._ledger_pos, obj._ledger_lines, obj._ledger_seen = 0, 0, {}
    obj._ledger_file, obj._ledger_lock = None, threading.RLock()
    return obj, log


def test_the_ledger_parses_only_the_lines_appended_since_the_last_pass(ledger, monkeypatch):
    obj, log = ledger
    first, second = 'exe_' + '0' * 26, 'exe_' + '1' * 26
    log.write_text(_released(first), encoding='utf-8')
    parsed = []
    real_loads = json.loads

    def counting(text, **kwargs):
        parsed.append(text)
        return real_loads(text, **kwargs)
    monkeypatch.setattr(isolation.json, 'loads', counting)

    assert set(obj._ledger()) == {first}
    assert len(parsed) == 1
    with open(log, 'a', encoding='utf-8') as f:
        f.write(_released(second))
    assert set(obj._ledger()) == {first, second}
    assert len(parsed) == 2
    assert obj._ledger()[second][0] == 2          # the absolute line number survives


def test_an_untrusted_newer_line_keeps_the_released_memo(ledger):
    obj, log = ledger
    eid = 'exe_' + '2' * 26
    log.write_text(_released(eid), encoding='utf-8')
    obj._released.add(eid)
    obj._ledger()
    assert eid in obj._released                   # still the newest line: memo stays
    with open(log, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'op': 'mxc_reconcile', 'execution_id': eid}) + '\n')
    obj._ledger()
    assert eid in obj._released                   # an untrusted line revokes nothing (T2313-F8)


def test_a_root_that_vanished_before_the_walk_is_not_counted_as_empty(tmp_path):
    with pytest.raises(OSError):
        isolation._tree_bytes([str(tmp_path / 'gone')])


@pytest.fixture
def home(tmp_path, monkeypatch):
    base = tmp_path / 'home'
    runtime = base / 'runtime'
    runtime.mkdir(parents=True)
    monkeypatch.setattr(paths, 'archeus_home', lambda *a, **k: str(base))
    monkeypatch.setattr(paths, 'runtime_dir', lambda *a, **k: str(runtime))
    return runtime


@pytest.fixture
def runtime_source(tmp_path):
    src = tmp_path / 'install'
    (src / 'Lib').mkdir(parents=True)
    (src / 'python.exe').write_bytes(b'exe')
    (src / ('python%d%d.dll' % sys.version_info[:2])).write_bytes(b'dll')
    (src / 'Lib' / 'os.py').write_bytes(b'# os\n')
    hook = tmp_path / 'hook.py'
    hook.write_bytes(b'print(1)\n')
    return str(src), str(hook)


def _leftovers(runtime, digest, count):
    for i in range(count):
        os.mkdir(os.path.join(runtime, '.tmp-%s-%d-%02x' % (digest, 1000 + i, i)))


def _digest(src, hook):
    manifest = staging._plan(src, hook, sys.version_info[:2])[3]
    return hashlib.sha256(manifest).hexdigest()


def test_a_stage_with_four_leftover_attempts_refuses_and_names_the_folder(
        home, runtime_source, monkeypatch):
    src, hook = runtime_source
    digest = _digest(src, hook)
    _leftovers(home, digest, 4)
    with pytest.raises(staging.StageError) as err:
        staging.stage(src, hook)
    assert str(home) in str(err.value)
    assert len([n for n in os.listdir(home) if n.startswith('.tmp-')]) == 4


def test_a_stage_with_three_leftover_attempts_still_builds(home, runtime_source):
    src, hook = runtime_source
    _leftovers(home, _digest(src, hook), 3)
    final = staging.stage(src, hook)
    assert os.path.basename(final) == _digest(src, hook)
    assert len([n for n in os.listdir(home) if n.startswith('.tmp-')]) == 3


def test_leftovers_of_another_runtime_do_not_count(home, runtime_source):
    src, hook = runtime_source
    _leftovers(home, 'e' * 64, 5)
    assert staging.stage(src, hook)
