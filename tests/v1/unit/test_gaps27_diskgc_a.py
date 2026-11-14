"""T-1811 - gap probes for claude_sessions/diskgc.py, safety and boundaries.

Existing coverage this file does not repeat: tests/test_gaps6_claude_sessions_diskgc_a.py
and _b.py (policy clamp, reference scan, sidecars, junction refusal, exact cutoff
for projects/ only, error swallowing), tests/test_gaps21_diskgc_a.py (negative
days, directory named like a transcript, top-level referenced snapshot, list-shaped
sidecars, string retention) and tests/test_clientstate.py.

Probes here, safety first:

 1. :155-162  a file symlink inside an account, pointing outside, is refused on apply
 2. :118-122  an old symlink to an outside file is reported as reclaimable (defect)
 3. :113      a symlinked folder under file-history/ is not walked
 4. :118      a dangling link is skipped without an error
 5. :118,155  a candidate swapped for an outside link after its stat is not removed
 6. :155      a trailing separator on the account still removes its own files
 7. :184-191  a project-folder alias inside the account is counted once (defect)
 8. :52,53    an account that does not exist yields zeros and creates nothing
 9. :119,144  future mtimes are never candidates
10. :119      the store-tree exact cutoff is kept, one second older is counted
11. :82-92    a tag or .name in one project protects its session in another folder
12. :41-44    NaN retention falls back to the default
13. :42       Infinity retention falls back to the default (defect: OverflowError)
14. :113-115  a referenced session's snapshot folder is protected in every store tree
15. :91,75-86 a dry run does not move a corrupt tags.json aside (defect)
16. :160,167  the empty store and project folders survive an applied sweep

Seams: `diskgc.time` is a fake clock; `_c.log` and `events.record` record instead of
writing an event store; `_c.all_config_dirs` returns nothing so no probe can reach the
real account homes. Every file lives under tmp_path. Symlinks are made with os.symlink
and the test is skipped where the OS refuses (no spawned processes, no junctions).
"""

import os

import pytest

from claude_sessions import diskgc, events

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
def _isolated(monkeypatch):
    monkeypatch.setattr(diskgc, 'time', FakeClock())
    monkeypatch.setattr(diskgc._c, 'log', RecordingLog())
    monkeypatch.setattr(diskgc._c, 'all_config_dirs', lambda: [])
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)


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


def link(target, path, directory=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, path, target_is_directory=directory)
    except OSError as exc:
        pytest.skip('symlinks unavailable here: %s' % exc)
    return path


def test_a_file_symlink_pointing_outside_is_refused_on_apply(tmp_path, acct):
    """Leans on diskgc.py:155-162 (_remove realpath containment) and :144-149
    (_prune_transcripts follows the link via _stat, so the candidate reaches _remove)."""
    outside = put(tmp_path / 'outside' / 'secret.jsonl', days=40)
    link(str(outside), acct / 'projects' / 'D--x' / 'aaaa.jsonl')
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert outside.exists()
    assert any('refusing to delete outside' in e for e in diskgc._c.log.errors)
    assert r['applied'] is True


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/diskgc.py:118-122 and :143-147 - '
                          '_stat follows the link, so an outside target is counted as '
                          'reclaimable bytes and files that _remove will refuse to delete')
def test_an_old_symlink_to_an_outside_file_is_not_reported_as_reclaimable(tmp_path, acct):
    """Leans on diskgc.py:143-147 (size and count taken from the followed stat) and
    :155-162 (the same path is refused at removal). Dry run should report only what a
    real sweep can delete."""
    outside = put(tmp_path / 'outside' / 'secret.jsonl', days=40)
    link(str(outside), acct / 'projects' / 'D--x' / 'aaaa.jsonl')
    r = diskgc.run(days=30, cfgdir=str(acct))
    assert r['files'] == 0
    assert r['bytes'] == 0


def test_a_symlinked_folder_under_a_store_is_not_walked(tmp_path, acct):
    """Leans on diskgc.py:113 (os.walk without followlinks, so a linked folder is
    listed in dirs but never descended) and :111-125 (the walk only ever touches names)."""
    outside_dir = tmp_path / 'outside'
    secret = put(outside_dir / 'deep' / 'old.bin', days=400)
    link(str(outside_dir), acct / 'file-history' / 'linked', directory=True)
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert secret.exists()
    assert r['files'] == 0


def test_a_dangling_link_is_skipped_without_an_error(acct):
    """Leans on diskgc.py:118-120 (_stat returns None, the file is skipped) and :165-169."""
    link(str(acct / 'missing-target.bin'), acct / 'paste-cache' / 'gone.bin')
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert r['files'] == 0
    assert diskgc._c.log.errors == []


def test_a_candidate_swapped_for_an_outside_link_after_its_stat_is_not_removed(
        tmp_path, acct, monkeypatch):
    """Leans on diskgc.py:144-149 (stat, then candidate) and :155-162 (containment is
    checked on the realpath at removal time, so a swap between the two is caught)."""
    outside = put(tmp_path / 'outside' / 'secret.jsonl', days=400)
    victim = put(acct / 'projects' / 'D--x' / 'bbbb.jsonl', days=400)
    real_stat = diskgc._stat

    def stat_then_swap(p):
        st = real_stat(p)
        if os.path.basename(p) == 'bbbb.jsonl' and not os.path.islink(p):
            os.unlink(p)
            link(str(outside), victim)
        return st

    monkeypatch.setattr(diskgc, '_stat', stat_then_swap)
    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert outside.exists()


def test_a_trailing_separator_on_the_account_still_removes_its_own_files(acct):
    """Leans on diskgc.py:155 (realpath normalises the trailing separator before the
    root is built) and :53 (the explicit cfgdir is used as given)."""
    old = put(acct / 'projects' / 'D--x' / 'aaaa.jsonl', days=40)
    diskgc.run(days=30, apply=True, cfgdir=str(acct) + os.sep)
    assert not old.exists()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/diskgc.py:184-191 and :134 - _subdirs '
                          'accepts a project alias that resolves inside the same '
                          'projects/ folder, so _prune_transcripts walks and counts its '
                          'transcripts a second time')
def test_a_project_folder_alias_inside_the_account_counts_each_transcript_once(acct):
    """Leans on diskgc.py:184-191 (a child whose realpath has the same parent is
    accepted) and :134-147 (every accepted folder's .jsonl files are counted). The gaps6a
    premise 'store totals add once each' is the expectation."""
    put(acct / 'projects' / 'D--b' / 'bbbb.jsonl', days=40)
    link(str(acct / 'projects' / 'D--b'), acct / 'projects' / 'D--a', directory=True)
    r = diskgc.run(days=30, cfgdir=str(acct))
    assert r['files'] == 1


def test_a_missing_account_reports_zeros_and_creates_nothing(tmp_path):
    """Leans on diskgc.py:58-60 (the reference scan, the store walk and the listings on a
    nonexistent folder return empty) and :179-191 (_subdirs swallows the listing error)."""
    missing = tmp_path / 'never-created'
    r = diskgc.run(days=30, apply=True, cfgdir=str(missing))
    assert (r['files'], r['bytes'], r['kept']) == (0, 0, 0)
    assert r['accounts'][0]['stores'] == []
    assert not missing.exists()


def test_future_mtimes_are_never_candidates(acct):
    """Leans on diskgc.py:119 (st_mtime >= cutoff, so a future mtime is kept) and :144."""
    future = [
        put(acct / 'file-history' / 's1' / 'h.bin', days=-10),
        put(acct / 'paste-cache' / 'p.bin', days=-10),
        put(acct / 'projects' / 'D--x' / 'aaaa.jsonl', days=-10),
    ]
    r = diskgc.run(days=1, apply=True, cfgdir=str(acct))
    assert all(p.exists() for p in future)
    assert r['files'] == 0


def test_store_tree_exact_cutoff_is_kept_and_one_second_older_is_counted(acct):
    """Leans on diskgc.py:119 (strict less-than on the cutoff in the tree walk, which
    gaps6b only pins for projects/ transcripts) and :122 (candidate counts)."""
    cutoff = FIXED_NOW - 30 * DAY
    at = put(acct / 'paste-cache' / 'at.bin')
    os.utime(at, (cutoff, cutoff))
    older = put(acct / 'paste-cache' / 'older.bin')
    os.utime(older, (cutoff - 1, cutoff - 1))

    dry = diskgc.run(days=30, cfgdir=str(acct))
    assert (dry['files'], dry['bytes']) == (1, 10)

    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert at.exists()
    assert not older.exists()


def test_a_tag_or_name_in_one_project_protects_the_session_in_every_folder(acct):
    """Leans on diskgc.py:86-92 (tags and .name sidecars add to one account-wide set)
    and :139-141 (membership is checked against that set, not per folder)."""
    write_text(acct / 'projects' / 'D--x' / 'tags.json', '{"aaaa": ["keep"]}')
    put(acct / 'projects' / 'D--y' / 'bbbb.name', data=b'')
    stale_a = put(acct / 'projects' / 'D--y' / 'aaaa.jsonl', days=40)
    stale_b = put(acct / 'projects' / 'D--x' / 'bbbb.jsonl', days=40)
    r = diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert stale_a.exists()
    assert stale_b.exists()
    assert r['kept'] == 2


def test_a_nan_retention_value_falls_back_to_the_default(acct):
    """Leans on diskgc.py:41-44 (int(nan) raises ValueError, which is caught)."""
    write_text(acct / 'settings.json', '{"cleanupPeriodDays": NaN}')
    assert diskgc.policy_days(str(acct)) == diskgc.DEFAULT_DAYS


@pytest.mark.xfail(strict=True, raises=OverflowError,
                   reason='defect: claude_sessions/diskgc.py:41-44 - int(inf) raises '
                          'OverflowError, which the except clause (TypeError, ValueError) '
                          'does not catch, so a settings.json holding Infinity aborts the sweep')
def test_an_infinite_retention_value_falls_back_to_the_default(acct):
    """Leans on diskgc.py:41-44. json.loads accepts the Infinity token, so the value
    reaches int() unchanged. The gaps6a premise is that unusable values fall back to
    DEFAULT_DAYS and never widen the sweep."""
    write_text(acct / 'settings.json', '{"cleanupPeriodDays": Infinity}')
    assert diskgc.policy_days(str(acct)) == diskgc.DEFAULT_DAYS


def test_a_referenced_session_snapshot_folder_is_protected_in_every_store(acct):
    """Leans on diskgc.py:113-115 (the referenced-folder filter applies to every
    PRUNABLE tree, not only file-history) and :72-93 (the .name marks the session)."""
    put(acct / 'projects' / 'D--x' / 'aaaa.name', data=b'mine')
    kept_paste = put(acct / 'paste-cache' / 'aaaa' / 'p.bin', days=400)
    kept_shell = put(acct / 'shell-snapshots' / 'aaaa' / 's.sh', days=400)
    stale = put(acct / 'session-env' / 'bbbb' / 'e.json', days=400)
    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert kept_paste.exists()
    assert kept_shell.exists()
    assert not stale.exists()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/diskgc.py:91 and :81 - a dry run reads '
                          'through jsonstore.load, which moves a corrupt tags.json or '
                          'last-session.json aside (jsonstore.py:75-86), so the preview '
                          'changes the account')
def test_a_dry_run_does_not_move_a_corrupt_state_file_aside(acct):
    """Leans on diskgc.py:47-55 (run is a dry run unless apply=True) and :88-92 (the
    tags read). The module docstring promises that a dry run deletes nothing and
    reports only what it would do; a rename is not in that list, so this is a judgement
    the owner may overrule."""
    tags = write_text(acct / 'projects' / 'D--x' / 'tags.json', '{not json')
    diskgc.run(days=30, cfgdir=str(acct))
    assert tags.exists()


def test_empty_store_and_project_folders_survive_an_applied_sweep(acct):
    """Leans on diskgc.py:111-125 (the walk removes files only, never a directory) and
    :134-150 (_prune_transcripts only removes .jsonl files)."""
    empty_store = acct / 'paste-cache' / 'empty'
    empty_store.mkdir(parents=True)
    empty_project = acct / 'projects' / 'D--empty'
    empty_project.mkdir(parents=True)
    emptied = acct / 'file-history' / 's1'
    put(emptied / 'h.bin', days=400)

    diskgc.run(days=30, apply=True, cfgdir=str(acct))

    assert empty_store.is_dir()
    assert empty_project.is_dir()
    assert emptied.is_dir()
    assert list(emptied.iterdir()) == []
