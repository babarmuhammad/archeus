"""Triage r59 rows G38 (mxc deniedPaths) and G39 (heartbeat channel reader). Fakes only:
no AppContainer, Job, ACL or admin API is touched; links are faked through os.lstat.
"""

import os
import stat
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.node import mxc, mxc_heartbeat

ENV = {'SYSTEMROOT': 'C:\\Windows', 'LOCALAPPDATA': 'C:\\Users\\x\\AppData\\Local'}


def policy(tmp_path, **changes):
    (tmp_path / 'work').mkdir(exist_ok=True)
    args = dict(workspace=str(tmp_path / 'work'), cwd=str(tmp_path / 'work'),
                command_line='agent.exe /d /c echo fixture', env=ENV, timeout_ms=1000)
    args.update(changes)
    return mxc.compile_policy(**args)


# ── T-9202 F1 (H22): a deniedPaths entry is alias-scanned like a grant ──

def test_a_denied_path_that_is_a_junction_is_refused(tmp_path, monkeypatch):
    link = str(tmp_path / 'secrets')
    (tmp_path / 'secrets').mkdir()
    real_lstat = os.lstat

    def fake_lstat(path, *args, **kwargs):
        if os.fspath(path) == link:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777, st_file_attributes=0x400)
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(mxc.os, 'lstat', fake_lstat)
    monkeypatch.setattr(mxc.linkscan, 'check_grants', lambda roots, error: None)
    with pytest.raises(mxc.MxcUnavailable, match='alias in grant'):
        policy(tmp_path, denied=[link])


def test_a_denied_path_that_does_not_exist_yet_is_still_accepted(tmp_path):
    made = policy(tmp_path, denied=[str(tmp_path / 'not-there-yet')])
    assert made.raw['filesystem']['deniedPaths'] == [str(tmp_path / 'not-there-yet')]


# ── T-9240 F1 (G38): one grant scan is bounded ──

def test_a_grant_with_more_entries_than_the_scan_cap_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(mxc, 'MAX_GRANT_ENTRIES', 3, raising=False)
    work = tmp_path / 'work'
    work.mkdir()
    for index in range(5):
        (work / ('f%d.txt' % index)).write_text('x')
    with pytest.raises(mxc.MxcUnavailable, match='too large to scan'):
        policy(tmp_path)


# ── T-9202 F2 (H23): one damaged channel line does not wedge the reader ──

def _beat(seq):
    return ('{"kind":"beat","seq":%d,"sent_at":%d.0}\n' % (seq, seq)).encode()


def test_a_damaged_line_is_skipped_and_the_good_lines_around_it_are_read(tmp_path):
    channel = mxc_heartbeat.Channel(tmp_path / 'chan')
    with open(channel.path, 'wb') as stream:
        stream.write(_beat(1) + b'{"kind":"beat","seq":1}\n' + _beat(2))
    assert [m['seq'] for m in channel.read()] == [1, 2]
    assert channel.damaged == 1
    channel.append({'kind': 'beat', 'seq': 3, 'sent_at': 3.0})
    assert [m['seq'] for m in channel.read()] == [3]
    assert channel.damaged == 1
