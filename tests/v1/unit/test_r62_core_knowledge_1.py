"""T-3264 (PROPOSED-351-7): a meeting's date must be a date standing alone in
the name, not a four-two-two digit run inside a token.

The one pattern under test is `_DATE` at archeus/core/knowledge/ingest.py:23;
it is both the finder (ingest.py:60-61, `_real`-filtered) and the name cleaner
(ingest.py:54), so a match inside a version token dates the meeting *and* cuts
the version out of its name.

Probes, with the source line each one leans on:
- ingest.py:23 `standup-v1.2025-03-14-hotfix.md` is a version, not a held date:
  `held_at is None` with `allow_undated`, and the name keeps `v1.2025-03-14`.
- ingest.py:23 `sync-12026-05-04.md`: the match must not start inside a longer
  digit run; `held_at is None` with `allow_undated`.
- ingest.py:23 a date delimited by a hyphen or a space is still the meeting's
  date (the two spellings the existing suite relies on).
- ingest.py:61 a date in the first lines still dates the meeting.
- ingest.py:26-31 an impossible date is refused without the opt-in and kept as
  no date with it: `_real` stays in the loop.

No database, no clock, no network, no OS-specific call: real tmp files, the artifact store faked at the `ingest.artifacts` seam.
"""

import hashlib

import pytest

from archeus.core.knowledge import ingest


class _Artifacts:
    def put(self, data):
        return hashlib.sha256(data).hexdigest()


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(ingest, 'artifacts', _Artifacts())


def _write(path, data):
    path.write_bytes(data)
    return str(path)


def test_a_version_number_in_the_name_is_not_the_meetings_date(store, tmp_path):
    # ingest.py:23 — the dot before `2025` is a version separator, not a date delimiter.
    p = _write(tmp_path / 'standup-v1.2025-03-14-hotfix.md', b'notes\n')
    got = ingest.read_notes(p, allow_undated=True)
    assert got['held_at'] is None
    assert 'v1.2025-03-14' in got['name']


def test_a_longer_digit_run_is_not_the_meetings_date(store, tmp_path):
    # ingest.py:23 — the run must stand alone: `12026-05-04` is not `2026-05-04`.
    p = _write(tmp_path / 'sync-12026-05-04.md', b'notes\n')
    assert ingest.read_notes(p, allow_undated=True)['held_at'] is None


def test_a_date_delimited_by_a_hyphen_or_a_space_is_still_the_meetings_date(store, tmp_path):
    # ingest.py:23 — the two spellings the existing suite already relies on.
    p = _write(tmp_path / 'sync-2026-05-04.md', b'notes\n')
    got = ingest.read_notes(p)
    assert got['held_at'] == '2026-05-04'
    assert got['name'] == 'sync'
    p = _write(tmp_path / 'Sprint review 2026-05-01.md', b'notes\n')
    got = ingest.read_notes(p)
    assert got['held_at'] == '2026-05-01'
    assert got['name'] == 'Sprint review'


def test_a_date_in_the_first_lines_still_dates_the_meeting(store, tmp_path):
    # ingest.py:61 — the body branch reads the same pattern and must stay honest.
    p = _write(tmp_path / 'review.md', b'Held 2026-05-01 by the team\n')
    assert ingest.read_notes(p)['held_at'] == '2026-05-01'


def test_an_impossible_date_is_still_refused_rather_than_kept(store, tmp_path):
    # ingest.py:26-31 — `_real` still sits between a match and a stored fact.
    p = _write(tmp_path / 'review 2026-02-30.md', b'notes\n')
    with pytest.raises(ValueError):
        ingest.read_notes(p)
    assert ingest.read_notes(p, allow_undated=True)['held_at'] is None
