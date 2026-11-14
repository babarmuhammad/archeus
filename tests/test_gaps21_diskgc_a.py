"""T-1668 — round-24 gap probes for claude_sessions/diskgc.py.

Probes for branches the existing gaps6 files do not pin:

 1. :55-56   an explicit negative `days` (what gui_api.py:2014 passes through
             from a POST body) is truthy, so it replaces the policy and moves
             the cutoff into the future. A transcript written yesterday is then
             a candidate. Strict xfail: the module docstring promises that
             deletion is bounded by the account's own policy.
 2. :131-143 a DIRECTORY named like a transcript inside projects/ is not a file.
             The docstring says projects/ is pruned per FILE. Strict xfail: the
             walk counts it as a candidate.
 3. :98,109  a snapshot under file-history/<id>/ for a session the user named is
             removed once old. The module docstring says a referenced session is
             never touched. Strict xfail: _prune_tree never consults `referenced`.
 4. :70-91   a last-session.json or tags.json that holds a list instead of an
             object is moved aside by jsonstore and protects nothing, and the
             sweep still completes.
 5. :37-43   a cleanupPeriodDays written as a string number is read as that number.

Seams: `diskgc.time` is a fake clock, `jsonstore._quarantine` is recorded so no
event store is written, and every file lives under tmp_path. Removal is real,
but only on files inside tmp_path.
"""

import json
import os

import pytest

from claude_sessions import diskgc, jsonstore

FIXED_NOW = 1_700_000_000
DAY = 86400


class FakeClock:
    @staticmethod
    def time():
        return float(FIXED_NOW)


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(diskgc, 'time', FakeClock())


@pytest.fixture
def quarantined(monkeypatch):
    moved = []
    monkeypatch.setattr(jsonstore, '_quarantine', lambda p: moved.append(p))
    return moved


@pytest.fixture
def acct(tmp_path):
    d = tmp_path / 'acct'
    d.mkdir()
    return d


def put(path, data=b'x' * 10, days=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if days is not None:
        t = FIXED_NOW - days * DAY
        os.utime(path, (t, t))
    return path


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding='utf-8')
    return path


@pytest.mark.xfail(
    strict=True,
    reason='diskgc.py:55-56 days=-5 is truthy, so limit=-5 and the cutoff '
           'moves to now+5d; a file from yesterday is removed. Reached from '
           'gui_api.py:2014 int(body["days"]) with no lower bound')
def test_a_negative_explicit_days_never_deletes_a_file_from_yesterday(
        acct, clock):
    proj = acct / 'projects' / 'D--x'
    young = put(proj / 'bbbb.jsonl', days=1)
    diskgc.run(days=-5, apply=True, cfgdir=str(acct))
    assert young.exists()


@pytest.mark.xfail(
    strict=True,
    reason='diskgc.py:131-143 _prune_transcripts counts any entry ending in '
           '.jsonl, directories included, and the docstring at :124-126 says '
           'the sweep is per FILE; the directory is counted as one file')
def test_a_directory_named_like_a_transcript_is_neither_counted_nor_removed(
        acct, clock):
    folder = acct / 'projects' / 'D--x' / 'cccc.jsonl'
    put(folder / 'inner.txt', days=400)
    os.utime(folder, (FIXED_NOW - 400 * DAY,) * 2)
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert folder.is_dir()
    assert r['files'] == 0


@pytest.mark.xfail(
    strict=True,
    reason='diskgc.py:98-101 and :109-121: _prune_tree removes every old file '
           'under file-history/ without consulting `referenced`, although the '
           'module docstring at :9-10 says a referenced session is never '
           'touched; the snapshot of a named session is removed')
def test_a_snapshot_of_a_named_session_survives_an_applied_sweep(
        acct, clock):
    put(acct / 'projects' / 'D--x' / 'aaaa.name', data=b'mine')
    snap = put(acct / 'file-history' / 'aaaa' / 'h.bin', days=400)
    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert snap.exists()


def test_list_shaped_sidecars_protect_nothing_and_the_sweep_still_completes(
        acct, clock, quarantined):
    write_json(acct / 'projects' / 'last-session.json', ['aaaa'])
    proj = acct / 'projects' / 'D--x'
    write_json(proj / 'tags.json', ['bbbb'])
    old = put(proj / 'bbbb.jsonl', days=400)
    other = put(proj / 'cccc.jsonl', days=400)
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert not old.exists() and not other.exists()
    assert r['kept'] == 0
    assert sorted(os.path.basename(p) for p in quarantined) == [
        'last-session.json', 'tags.json']


def test_a_string_retention_number_is_read_as_that_number(acct):
    write_json(acct / 'settings.json', {'cleanupPeriodDays': '12'})
    assert diskgc.policy_days(str(acct)) == 12
