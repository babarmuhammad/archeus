"""Guard for the mutant restore (triage r54 T-9069 F6, T-9070 F8): a failing write of one
restored file must not leave the other mutated files behind. Every file is restored, each
through a temp file and os.replace, and a file that could not be restored fails the run by
name. The write is faked; the guard is a fake."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), 'tools'))
import mutate_p11  # noqa: E402


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    return tmp_path


def test_a_failed_restore_does_not_stop_the_other_files(tree, monkeypatch):
    for name in ('a.py', 'b.py', 'c.py'):
        (tree / name).write_bytes((name[0] + ' = 1\n').encode('utf-8'))
    chosen = [('M1', 'mutate three', [
        ('a.py', 'a = 1', 'a = 2'), ('b.py', 'b = 1', 'b = 2'), ('c.py', 'c = 1', 'c = 2')], ['t'])]
    real_write = mutate_p11._write

    def flaky(path, text):
        if path.endswith('b.py') and text == 'b = 1\n':
            raise OSError('disk full')
        real_write(path, text)
    monkeypatch.setattr(mutate_p11, '_write', flaky)

    with pytest.raises(SystemExit, match='b.py'):
        mutate_p11.run_mutants(chosen, lambda tests: (1, ''))
    assert (tree / 'a.py').read_bytes() == b'a = 1\n'
    assert (tree / 'c.py').read_bytes() == b'c = 1\n'
    assert not (tree / 'b.py.mutant-tmp').exists()
