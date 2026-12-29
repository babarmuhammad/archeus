"""Q121 (owner r60): a date right after a lone version `v` (the name start or a non-letter
before it) is not a meeting date; any other letter before a date stays accepted (Q108)."""

import hashlib

import pytest

from archeus.core.knowledge import ingest


class _Artifacts:
    def put(self, data):
        return hashlib.sha256(data).hexdigest()


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(ingest, 'artifacts', _Artifacts())


@pytest.mark.parametrize('name', ['v2024-01-31.md', 'release-v2024-01-31.md', 'notes_v2024-01-31.md'])
def test_a_lone_version_v_before_a_date_is_not_the_meeting_date(store, tmp_path, name):
    p = tmp_path / name
    p.write_text('body\n', encoding='utf-8')
    with pytest.raises(ValueError):
        ingest.read_notes(str(p))


@pytest.mark.parametrize('name', ['Meeting2024-01-31.md', 'devv2024-01-31.md', 'Mv2024-01-31.md'])
def test_other_letters_before_a_date_are_still_accepted(store, tmp_path, name):
    p = tmp_path / name
    p.write_text('body\n', encoding='utf-8')
    assert ingest.read_notes(str(p))['held_at'] == '2024-01-31'


def test_a_v_starting_a_body_line_is_not_the_meeting_date(store, tmp_path):
    p = tmp_path / 'notes.md'
    p.write_text('v2024-01-31 release review\nbody\n', encoding='utf-8')
    with pytest.raises(ValueError):
        ingest.read_notes(str(p))
