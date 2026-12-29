"""fyq1585 (triage-qwen-T-2770 rows F2, F4, F6): the reference pass of diskgc.

F2 (S1): a reader that moved last-session.json aside (quarantine) left diskgc
    seeing "absent and clean", so the sweep deleted the transcripts of the ids
    that file had named. The account must be skipped.
F4 (S3): the read must return its own verdict; diskgc must not read a global
    mark after the call.
F6 (S2): a listing error in the reference pass must block the account, not
    drop the ids it would have named.

Everything runs in tmp_path; the account is a plain directory.
"""

import json
import os
import time

import pytest

from claude_sessions import diskgc, jsonstore

DAY = 86400


def _old(path, days=400):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'x' * 10)
    t = time.time() - days * DAY
    os.utime(path, (t, t))
    return path


@pytest.fixture(autouse=True)
def _clean_marks():
    yield
    jsonstore.last_corruption.clear()
    jsonstore.unreadable.clear()
    jsonstore._os_error.clear()
    jsonstore._reason.clear()


def test_a_last_session_moved_aside_by_another_reader_blocks_the_sweep(tmp_path):
    acct = tmp_path / 'acct'
    root = acct / 'projects'
    last = root / 'last-session.json'
    last.parent.mkdir(parents=True)
    last.write_text('[{"session_id": "aaaa"', encoding='utf-8')   # truncated
    # another reader (quarantine=True, as sessions._read_store does) moves it aside
    assert jsonstore.load(str(last), default=[], expect=(list, dict)) == []
    assert not last.exists()
    transcript = _old(root / 'D--x' / 'aaaa.jsonl')

    with pytest.raises(diskgc._Unreadable):
        diskgc._referenced_sessions(str(acct))

    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert transcript.is_file()
    assert r['accounts'][0]['skipped']


def test_the_reference_read_reports_its_own_verdict(tmp_path, monkeypatch):
    acct = tmp_path / 'acct'
    last = acct / 'projects' / 'last-session.json'
    last.parent.mkdir(parents=True)
    last.write_text('[{"session_id": "aaaa"', encoding='utf-8')   # kept in place
    real_load = jsonstore.load

    def load_then_clear_the_mark(*a, **k):
        data = real_load(*a, **k)
        jsonstore.unreadable.clear()     # another thread's good read, after our call
        return data

    monkeypatch.setattr(jsonstore, 'load', load_then_clear_the_mark)
    with pytest.raises(diskgc._Unreadable):
        diskgc._referenced_sessions(str(acct))


def test_a_listing_error_in_the_reference_pass_blocks_the_account(tmp_path, monkeypatch):
    acct = tmp_path / 'acct'
    proj = acct / 'projects' / 'D--x'
    (proj / 'aaaa.name').parent.mkdir(parents=True)
    (proj / 'aaaa.name').write_bytes(b'named')
    transcript = _old(proj / 'aaaa.jsonl')
    real_listdir = os.listdir

    def listdir(p):
        if os.path.basename(p) == 'D--x':
            raise PermissionError(13, 'denied')
        return real_listdir(p)

    monkeypatch.setattr(diskgc.os, 'listdir', listdir)
    with pytest.raises(diskgc._Unreadable):
        diskgc._referenced_sessions(str(acct))
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert transcript.is_file()
    assert r['accounts'][0]['skipped']
