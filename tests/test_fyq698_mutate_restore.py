"""fyq698 triage: mutate_p18 restores every mutated file even when one restore
fails, and says so loudly (review T-9334 F1)."""

import importlib
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))


def test_restore_keeps_going_and_reports_a_file_it_could_not_write(monkeypatch, tmp_path):
    p18 = importlib.import_module('mutate_p18')
    bad, good = str(tmp_path / 'bad.py'), str(tmp_path / 'good.py')
    files = {bad: ('orig-1', 'mut-1'), good: ('orig-2', 'mut-2')}
    written, dropped = [], []

    def fake_write(path, text):
        if path == bad:
            raise OSError('locked by an indexer')
        written.append((path, text))

    monkeypatch.setattr(p18.mutate_p11, '_write', fake_write)
    monkeypatch.setattr(p18.mutate_p11, '_drop_pyc', dropped.append)
    with pytest.raises(SystemExit, match='NOT RESTORED'):
        p18._restore(files)
    assert written == [(good, 'orig-2')]
    assert dropped == [bad, good]
