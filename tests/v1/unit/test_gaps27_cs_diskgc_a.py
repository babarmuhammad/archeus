"""T-1866 - gap probes for claude_sessions/diskgc.py, deletion safety at the edges.

Existing coverage this file does not repeat: tests/test_gaps6_claude_sessions_diskgc_a.py
and _b.py, tests/test_gaps21_diskgc_a.py, tests/v1/unit/test_gaps27_diskgc_a.py
(T-1811) and tests/test_clientstate.py.

Passing probes pin edge behaviour the existing files leave open:
 1. :53,167  a '..' inside the account argument resolves to the real account; a
             sibling folder is untouched
 2. :53,167  '[' and ']' in the account path and file names do not widen the sweep
 3. :172     removing a hard-linked name leaves the other name's data intact
 4. :140-141 a transcript two folders deep under projects/ is never a candidate
 5. :81      an account argument that is a regular file is a no-op

Strict xfails are real defects in the source:
 A. :81-82, jsonstore.py:45-47  an unreadable last-session.json protects nothing
 B. :92-94, jsonstore.py:45-47  an unreadable tags.json protects nothing
 C. :53,167  an empty or '.' account root sweeps the working directory
 D. :42,58   an absurd finite cleanupPeriodDays is not replaced by the default

Seams: `diskgc.time` is a fake clock; `_c.log` records; `_c.all_config_dirs` returns
nothing and `_c.config_dir` points into tmp_path, so no probe reaches a real home.
jsonstore's `open` is replaced by a fake that denies one named file. Every file lives
under tmp_path.
"""

import builtins
import os

import pytest

from claude_sessions import diskgc, jsonstore

FIXED_NOW = 1_700_000_000
DAY = 86400


class FakeClock:
    @staticmethod
    def time():
        return float(FIXED_NOW)


class RecordingLog:
    def __init__(self):
        self.errors = []

    def error(self, msg, *args):
        self.errors.append(msg % args)


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(diskgc, 'time', FakeClock())
    monkeypatch.setattr(diskgc._c, 'log', RecordingLog())
    monkeypatch.setattr(diskgc._c, 'all_config_dirs', lambda: [])
    monkeypatch.setattr(diskgc._c, 'config_dir', str(tmp_path / 'home'))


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


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def deny_reads_of(monkeypatch, suffix):
    real_open = builtins.open

    def fake_open(path, *args, **kwargs):
        if str(path).endswith(suffix):
            raise PermissionError(13, 'denied')
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(jsonstore, 'open', fake_open, raising=False)


def test_a_dotdot_in_the_account_path_resolves_to_the_real_account(tmp_path, acct):
    inner = acct / 'x'
    inner.mkdir()
    victim = put(acct / 'file-history' / 'old.bin', days=400)
    sibling = put(tmp_path / 'other' / 'file-history' / 'old.bin', days=400)
    r = diskgc.run(days=30, apply=True, cfgdir=str(inner / '..'))
    assert not victim.exists()
    assert sibling.exists()
    assert r['files'] == 1


def test_glob_metacharacters_in_the_account_path_and_names_do_not_widen_the_sweep(tmp_path):
    acct = tmp_path / 'acct[1]'
    acct.mkdir()
    victim = put(acct / 'file-history' / 'old[0].bin', days=400)
    fresh = put(acct / 'file-history' / 'new[0].bin', days=1)
    sibling = put(tmp_path / 'acct[2]' / 'file-history' / 'old.bin', days=400)
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert not victim.exists()
    assert fresh.exists()
    assert sibling.exists()
    assert r['files'] == 1


def test_removing_a_hard_linked_name_leaves_the_other_name_intact(tmp_path, acct):
    outside = put(tmp_path / 'outside' / 'data.bin', days=400)
    name = acct / 'paste-cache' / 'h.bin'
    name.parent.mkdir(parents=True)
    try:
        os.link(outside, name)
    except OSError as exc:
        pytest.skip('hard links unavailable here: %s' % exc)
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert not name.exists()
    assert outside.read_bytes() == b'x' * 10
    assert r['files'] == 1


def test_a_transcript_two_folders_deep_is_never_a_candidate(acct):
    deep = put(acct / 'projects' / 'D--x' / 'sub' / 'aaaa.jsonl', days=400)
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert deep.exists()
    assert r['files'] == 0


def test_a_regular_file_passed_as_the_account_is_a_no_op(tmp_path):
    f = put(tmp_path / 'not-a-folder.txt', days=400)
    r = diskgc.run(days=30, apply=True, cfgdir=str(f))
    assert f.exists()
    assert (r['files'], r['bytes'], r['kept']) == (0, 0, 0)


@pytest.mark.xfail(strict=True, reason=(
    "diskgc.py:81-82 and jsonstore.py:45-47: an unreadable last-session.json "
    "(OSError) yields an empty reference set, so the transcript it names is "
    "deleted on apply; jsonstore.unreadable is never consulted"))
def test_a_locked_last_session_marker_still_protects_the_session_it_names(
        acct, monkeypatch):
    write_text(acct / 'projects' / 'last-session.json',
               '{"D--x": {"session_id": "aaaa"}}')
    keep = put(acct / 'projects' / 'D--x' / 'aaaa.jsonl', days=400)
    deny_reads_of(monkeypatch, 'last-session.json')
    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert keep.exists()


@pytest.mark.xfail(strict=True, reason=(
    "diskgc.py:92-94 and jsonstore.py:45-47: an unreadable tags.json (OSError) "
    "yields no tags, so a tagged session's transcript is deleted on apply; "
    "jsonstore.unreadable is never consulted"))
def test_an_unreadable_tags_file_still_protects_the_session_it_tags(acct, monkeypatch):
    write_text(acct / 'projects' / 'D--x' / 'tags.json', '{"aaaa": true}')
    keep = put(acct / 'projects' / 'D--x' / 'aaaa.jsonl', days=400)
    deny_reads_of(monkeypatch, 'tags.json')
    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert keep.exists()


@pytest.mark.xfail(strict=True, reason=(
    "diskgc.py:53 and :167: an empty or '.' cfgdir resolves to the process working "
    "directory (realpath of '' or '.'), so an applied sweep deletes cwd/file-history "
    "and cwd/projects files; store.projects_root('') also reads the real config dir"))
@pytest.mark.parametrize('root', ['', '.'])
def test_an_empty_or_dot_account_root_never_sweeps_the_working_directory(
        tmp_path, monkeypatch, root):
    cwd = tmp_path / 'cwd'
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    stores = put(cwd / 'file-history' / 'old.bin', days=400)
    transcript = put(cwd / 'projects' / 'D--x' / 'aaaa.jsonl', days=400)
    diskgc.run(days=30, apply=True, cfgdir=root)
    assert stores.exists()
    assert transcript.exists()


@pytest.mark.xfail(strict=True, reason=(
    "diskgc.py:42: int() accepts any finite JSON number, so cleanupPeriodDays 1e308 "
    "stays an unbounded int where Infinity falls back to DEFAULT_DAYS; diskgc.py:58 "
    "then overflows the float clock and the sweep raises"))
def test_an_absurd_finite_retention_value_falls_back_to_the_default(acct):
    write_text(acct / 'settings.json', '{"cleanupPeriodDays": 1e308}')
    assert diskgc.policy_days(str(acct)) == diskgc.DEFAULT_DAYS
