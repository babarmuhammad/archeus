"""PROPOSED-199-8: read_notes refuses what is not a regular notes file.

A directory and (on POSIX) a FIFO are refused by the os.path.isfile guard already,
so neither can block or be read as notes; this pins that. A symlink to a file
outside the roots is followed by design: which path a user may import is an owner
decision (see the earlier review), so it is not pinned or changed here.
"""
import os

import pytest

from archeus.core.knowledge import ingest


def test_a_directory_is_refused_not_read(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    with pytest.raises(ValueError, match='not a file'):
        ingest.read_notes(str(tmp_path), '2026-12-03')


def test_a_missing_path_is_refused(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    with pytest.raises(ValueError, match='not a file'):
        ingest.read_notes(str(tmp_path / 'absent.md'), '2026-12-03')


@pytest.mark.skipif(os.name == 'nt', reason='os.mkfifo is POSIX only')
def test_a_fifo_is_refused_not_opened(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    fifo = str(tmp_path / 'notes.md')
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match='not a file'):
        ingest.read_notes(fifo, '2026-12-03')


def test_a_symlink_to_outside_is_owner_decision(tmp_path):
    target = tmp_path / 'outside.md'
    target.write_text('# x\n', encoding='utf-8')
    try:
        os.symlink(str(target), str(tmp_path / 'link.md'))
    except OSError as err:
        pytest.skip('cannot create symlink on this OS: %s' % err)
    pytest.skip('OWNER: a symlink to a user-chosen file is followed by design')
