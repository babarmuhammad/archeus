"""Triage r59 group G47 (fyq490): red tests first.

Seams: the quarantine log and isolation dir are tmp_path files; ARCHEUS_HOME points at a
tmp folder so nothing reads or writes the real Archeus home.
"""

import os

import pytest

from archeus.node import isolation


@pytest.mark.skipif(os.name != 'nt', reason='trailing dot and space are Windows aliases')
def test_a_trailing_dot_or_space_alias_is_within_its_directory(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    base = str(tmp_path / 'proj')
    assert isolation._within(base + '\\sub.\\x', base + '\\sub')
    assert isolation._within(base + '\\sub \\x', base + '\\sub')
    assert not isolation._within(base + '\\sub2\\x', base + '\\sub')


def test_a_ledger_append_is_flushed_to_disk(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    synced = []
    monkeypatch.setattr(isolation, 'isolation_dir', lambda: str(tmp_path))
    monkeypatch.setattr(isolation, 'quarantine_log', lambda: str(tmp_path / 'q.jsonl'))
    monkeypatch.setattr(isolation.os, 'fsync', lambda fd: synced.append(fd))
    isolation._append_ledger('{}\n')
    assert len(synced) == 1
