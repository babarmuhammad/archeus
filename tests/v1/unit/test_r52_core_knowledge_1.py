"""archeus/core/knowledge/ingest.py: reading a meeting's notes file for import (name, date,
size bound, path and held_at inputs). Files live under tmp_path; no store, no database."""

import pytest

from archeus.core.knowledge import ingest
from archeus.infra.artifacts import store


@pytest.fixture
def notes_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    return home


def _write(tmp_path, name, text=b'', size=None):
    path = tmp_path / name
    path.write_bytes(text if size is None else b'a' * size)
    return str(path)


def test_an_impossible_date_in_the_name_is_skipped_for_a_real_one_in_the_body(tmp_path, notes_home):
    path = _write(tmp_path, '2026-02-30 sync.md', b'intro\nheld 2026-03-04\n')
    assert ingest.read_notes(path)['held_at'] == '2026-03-04'


def test_a_name_that_is_only_a_date_keeps_the_stem_as_its_name(tmp_path, notes_home):
    path = _write(tmp_path, '2026-01-05.md', b'no heading here\n')
    got = ingest.read_notes(path)
    assert (got['name'], got['held_at']) == ('2026-01-05', '2026-01-05')


def test_a_heading_with_a_control_character_loses_it_from_the_name(tmp_path, notes_home):
    path = _write(tmp_path, 'n.md', '# Sync\x07 plan\n'.encode('utf-8'), None)
    got = ingest.read_notes(path, '2026-01-05')
    assert got['name'] == 'Sync plan'


def test_a_file_with_no_date_anywhere_is_refused_and_says_to_give_one(tmp_path, notes_home):
    path = _write(tmp_path, 'standup.md', b'nothing dated\n')
    with pytest.raises(ValueError, match='held_at'):
        ingest.read_notes(path)


def test_an_undated_import_that_opts_in_is_held_at_none_and_reads_no_clock(tmp_path, notes_home):
    path = _write(tmp_path, 'standup.md', b'nothing dated\n')
    assert ingest.read_notes(path, allow_undated=True)['held_at'] is None


def test_an_explicit_held_at_is_kept_verbatim_over_a_date_in_the_file(tmp_path, notes_home):
    path = _write(tmp_path, '2026-01-05.md', b'x\n')
    assert ingest.read_notes(path, '2026-06-07')['held_at'] == '2026-06-07'


def test_an_empty_held_at_is_refused_rather_than_read_as_undated(tmp_path, notes_home):
    path = _write(tmp_path, '2026-01-05.md', b'x\n')
    with pytest.raises(ValueError, match='empty'):
        ingest.read_notes(path, '')


def test_a_notes_file_one_byte_over_the_cap_is_refused_before_it_is_read(tmp_path, notes_home):
    path = _write(tmp_path, '2026-01-05.md', size=ingest.MAX_NOTES_BYTES + 1)
    with pytest.raises(ValueError, match='over'):
        ingest.read_notes(path)


def test_a_directory_or_a_non_text_path_is_not_a_file(tmp_path, notes_home):
    with pytest.raises(ValueError, match='not a file'):
        ingest.read_notes(str(tmp_path))
    with pytest.raises(ValueError, match='not a file'):
        ingest.read_notes(None)


def test_the_stored_notes_are_the_bytes_read_and_their_digest(tmp_path, notes_home):
    data = b'# Sync\nheld 2026-01-05\n'
    path = _write(tmp_path, 'sync.md', data)
    got = ingest.read_notes(path)
    assert got['sha256'] == store.put(data, home=str(notes_home)) and got['size'] == len(data)
    assert store.get(got['sha256'], home=str(notes_home)) == data
