"""Guards for the mutation runner (triage fyq723, review T-9410 F2, F5, F6): a run killed
mid-mutant leaves a journal of the originals that the next run restores before it starts;
a hung guard after its kill does not block the run forever; a stale .pyc that cannot be
removed fails the restore instead of passing silently. The guards are fakes."""

import importlib.util
import os
import subprocess
import sys

import pytest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
sys.path.insert(0, TOOLS)
import mutate_p11  # noqa: E402


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    return tmp_path


def test_a_killed_run_leaves_a_journal_that_the_next_tree_lock_restores(tree):
    (tree / 'a.py').write_bytes(b'a = 2\n')
    (tree / mutate_p11.JOURNAL).write_text('{"a.py": "a = 1\\n"}', encoding='utf-8')
    with mutate_p11.tree_lock():
        assert (tree / 'a.py').read_bytes() == b'a = 1\n'
    assert not (tree / mutate_p11.JOURNAL).exists()
    assert not (tree / mutate_p11.LOCK).exists()


def test_the_journal_holds_the_originals_while_a_mutant_is_applied(tree):
    (tree / 'a.py').write_bytes(b'a = 1\n')
    seen = []

    def guard(tests):
        with open(tree / mutate_p11.JOURNAL, encoding='utf-8') as f:
            seen.append(f.read())
        assert (tree / 'a.py').read_bytes() == b'a = 2\n'
        return 1, ''

    chosen = [('M1', 'mutate a', [('a.py', 'a = 1', 'a = 2')], ['t'])]
    assert mutate_p11.run_mutants(chosen, guard) == 0
    assert seen == ['{"a.py": "a = 1\\n"}']
    assert (tree / 'a.py').read_bytes() == b'a = 1\n'
    assert not (tree / mutate_p11.JOURNAL).exists()


def test_a_bytecode_file_that_cannot_be_removed_is_an_error(tree):
    src = tree / 'a.py'
    src.write_bytes(b'a = 1\n')
    cached = importlib.util.cache_from_source(str(src))
    os.makedirs(cached)
    with open(os.path.join(cached, 'stuck'), 'w') as f:
        f.write('x')
    with pytest.raises(OSError):
        mutate_p11._drop_pyc(str(src))


def test_restore_reports_a_file_whose_bytecode_could_not_be_dropped(tree):
    src = tree / 'a.py'
    src.write_bytes(b'a = 2\n')
    cached = importlib.util.cache_from_source(str(src))
    os.makedirs(cached)
    with open(os.path.join(cached, 'stuck'), 'w') as f:
        f.write('x')
    assert mutate_p11.restore({str(src): ('a = 1\n', 'a = 2\n')}) == [str(src)]
    assert src.read_bytes() == b'a = 1\n'


def test_a_guard_that_survives_its_kill_does_not_hang_the_run(monkeypatch):
    class Stuck:
        pid = 1

        def communicate(self, timeout=None):
            if timeout is None:
                raise AssertionError('waited without a bound after the kill')
            raise subprocess.TimeoutExpired('x', timeout)

    monkeypatch.setattr(mutate_p11.subprocess, 'Popen', lambda *a, **k: Stuck())
    monkeypatch.setattr(mutate_p11, 'kill_tree', lambda p: None)
    with pytest.raises(subprocess.TimeoutExpired):
        mutate_p11.run_guard(['x'], timeout=0)
