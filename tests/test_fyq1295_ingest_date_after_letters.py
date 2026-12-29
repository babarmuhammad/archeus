"""Q108 (a): a date glued after letters in a note file name is the meeting's date;
a date glued after a digit or a dot is not (version numbers, longer digit runs)."""

import hashlib

import pytest

from archeus.core.knowledge import ingest


class _Artifacts:
    def put(self, data):
        return hashlib.sha256(data).hexdigest()


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(ingest, 'artifacts', _Artifacts())


def test_a_date_glued_after_letters_is_the_meetings_date(store, tmp_path):
    p = tmp_path / 'Meeting2024-01-31.md'
    p.write_bytes(b'notes\n')
    got = ingest.read_notes(str(p))
    assert got['held_at'] == '2024-01-31'
    assert got['name'] == 'Meeting'


@pytest.mark.parametrize('file_name', ['v1.2025-03-14.md', 'x12024-01-31.md'])
def test_a_date_glued_after_a_dot_or_a_digit_is_not_the_meetings_date(store, tmp_path, file_name):
    p = tmp_path / file_name
    p.write_bytes(b'notes\n')
    assert ingest.read_notes(str(p), allow_undated=True)['held_at'] is None
