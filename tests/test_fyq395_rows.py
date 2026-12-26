"""fyq395 rows (triage r55, T-2320): each test fails on the defect its row names."""

import importlib.util
import re
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TOOLS))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mutate_p18 = _load('mutate_p18')


# F2 flowgraph._events_memo: eviction is check-then-del with no lock on a threaded server

def test_concurrent_event_memo_eviction_never_raises_and_stays_capped(monkeypatch, tmp_path):
    from claude_sessions import flowgraph
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO', {})
    paths = []
    for i in range(12):
        p = tmp_path / ('t%d.jsonl' % i)
        p.write_text('', encoding='utf-8')
        paths.append(str(p))
    errors = []
    barrier = threading.Barrier(8)

    def worker():
        try:
            barrier.wait()
            for _ in range(30):
                for p in paths:
                    flowgraph._events_memo(p, 'claude')
        except Exception as e:
            errors.append(e)

    old = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
    finally:
        sys.setswitchinterval(old)
    assert not errors, errors[:3]
    assert len(flowgraph._TAIL_MEMO) <= flowgraph._TAIL_MEMO_CAP


# F3 tools/mutate_p18.py: a pytest exit other than 0 or 1 is BROKEN, never SURVIVED

@pytest.mark.parametrize('code, verdict', [(0, 'SURVIVED'), (1, 'killed'), (2, 'BROKEN'),
                                           (5, 'BROKEN'), (-11, 'BROKEN')])
def test_a_mutant_run_with_an_exit_other_than_0_or_1_is_broken(monkeypatch, capsys, code, verdict):
    monkeypatch.setattr(mutate_p18, 'MUTATIONS', [('X1', 'a mutant', [], ['t.py::a'])])
    results = iter([(0, ''), (code, 'collection error')])
    monkeypatch.setattr(mutate_p18, '_run', lambda tests, fail_fast=True: next(results))
    monkeypatch.setattr(mutate_p18, '_needs_build', lambda tests: False)
    rc = mutate_p18._suite([])
    assert re.search(r'^X1\s+%s\b' % verdict, capsys.readouterr().out, re.M)
    assert rc == (0 if verdict == 'killed' else 1)


# F5 memdirty_hook.record: a line break in the raw path must be refused before normalisation

def test_a_newline_in_the_path_writes_nothing(monkeypatch, tmp_path):
    from claude_sessions import memdirty_hook
    log = tmp_path / 'dirty.log'
    monkeypatch.setattr(memdirty_hook, 'dirty_log_path', lambda cwd: str(log))
    memdirty_hook.record(str(tmp_path), 'a\n/..')
    assert not log.exists()
