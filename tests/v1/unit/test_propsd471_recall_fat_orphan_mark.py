"""T-3333 (claude_sessions/recall.py, from T-9460 F5): when fold_hits cannot read
the sidecar it just renamed away, it marks that fold file with
`os.utime(mine, (0, 0))` (recall.py:499-505) to make it look ancient, so the very
next fold collects it through the orphan glob (recall.py:481-483) instead of
waiting for it to age past `cutoff = time.time() - FOLD_ORPHAN_AGE` (recall.py:479,
with FOLD_ORPHAN_AGE at recall.py:435). FAT and exFAT — the filesystems of the
portable drives, SD cards and USB sticks this app's home is routinely carried on —
date from 1980 and refuse any timestamp below that epoch: the call answers
OSError(22, 'Invalid argument'), the swallow at :503-504 keeps it silent, and the
fold file keeps its fresh mtime.

the epoch-0 mark *is* the recovery, and FAT/exFAT refuse pre-1980 times, so on
those volumes the unreadable fold file waits out `FOLD_ORPHAN_AGE` instead of
being collected by the next fold

Probes 2 and 3 are the red probes (the FAT-stamped file is not collected; the
mark asks for an unrepresentable time). Probes 1, 4, 5 and 6 are GREEN controls
on both sides of the fix: 1 = the same recovery on the container's own (modern)
filesystem, differing from probe 2 only in the patched `utime`; 4 = the two
freshness stamps at :463 and :474 must keep meaning "now" (times is None);
5 = the orphan cutoff itself is untouched; 6 = a filesystem that refuses every
utime still must not raise out of a fold (:464-465, :475-476, :503-504).

INFERRED, stated as such: there is no FAT mount in this container, so the
refusal is simulated from FAT/exFAT's 1980 epoch — the same limit that makes
`touch -d @0 file` fail with EINVAL on a mounted vfat volume — by a utime that
raises OSError(22) below 315532800 and defers to the real one above it.

Rig copied (never imported) from tests/test_gaps8_recall_a.py:27-42,44-54.
"""

import builtins
import glob
import os
import time

import pytest

from claude_sessions import recall

FAT_EPOCH = 315532800
real_utime = os.utime


@pytest.fixture
def sidecar(tmp_path, monkeypatch):
    p = str(tmp_path / 'mem' / recall.HITS_LOG)
    monkeypatch.setattr(recall, 'hits_log_path', lambda project_path, proj_folder: p)
    return p


def _entity(name, type_='component', **extra):
    e = {'name': name, 'type': type_, 'hits': 0}
    e.update(extra)
    return e


def _mem(*entities, counter=0):
    return {'entities': list(entities), 'session_counter': counter}


def fat_utime(path, times=None, **kw):
    if times is not None and min(float(t) for t in times) < FAT_EPOCH:
        raise OSError(22, 'Invalid argument', path)      # what FAT/exFAT answer for pre-1980
    return real_utime(path, times, **kw)


def _make_unreadable(monkeypatch, sidecar):
    """The unreadable-sidecar trick of tests/test_gaps8_recall_a.py:44-54, with a
    switch so a second fold can read the fold file the first fold left behind."""
    real_open = builtins.open
    blocked = [True]

    def unreadable(path, *args, **kwargs):
        if blocked[0] and os.fspath(path).startswith(sidecar + '.fold'):
            raise OSError('unreadable')
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(recall, 'open', unreadable, raising=False)
    return blocked


def _install_utime_recorder(monkeypatch):
    """Record every utime call the fold makes; still refuse pre-1980 times like FAT."""
    calls = []

    def recorder(path, times=None, **kw):
        calls.append((os.fspath(path), times))
        if times is not None and min(float(t) for t in times) < FAT_EPOCH:
            raise OSError(22, 'Invalid argument', path)
        return real_utime(path, times, **kw)

    monkeypatch.setattr(recall.os, 'utime', recorder)
    return calls


def test_an_unreadable_fold_is_counted_by_the_next_fold_on_a_modern_filesystem(sidecar, monkeypatch):
    """Control (green both sides): on the container's own filesystem the epoch mark
    works and the second fold counts the hits. Identical to probe 2 except that
    `utime` is not patched, which isolates the filesystem as the only variable."""
    recall._log_hits('', '', ['Parser'])
    blocked = _make_unreadable(monkeypatch, sidecar)
    mem_a = _mem(_entity('Parser'))
    assert recall.fold_hits('', '', mem_a) is False
    assert glob.glob(sidecar + '.fold.*') != []
    assert len(glob.glob(sidecar + '.fold.*')) == 1
    blocked[0] = False                                    # the sharing violation was one-off
    mem_b = _mem(_entity('Parser'))
    assert recall.fold_hits('', '', mem_b) is True
    assert mem_b['entities'][0]['hits'] == 1


def test_an_unreadable_fold_is_counted_by_the_next_fold_on_a_filesystem_without_pre_1980_times(sidecar, monkeypatch):
    """RED probe (the defect): the same two folds on a volume that refuses pre-1980
    times. Today the mark raises OSError(22), is swallowed at :503-504, the fold
    file keeps its fresh mtime and the next fold's orphan glob refuses it."""
    recall._log_hits('', '', ['Parser'])
    blocked = _make_unreadable(monkeypatch, sidecar)
    monkeypatch.setattr(recall.os, 'utime', fat_utime)    # patched from the start
    mem_a = _mem(_entity('Parser'))
    assert recall.fold_hits('', '', mem_a) is False
    assert len(glob.glob(sidecar + '.fold.*')) == 1
    blocked[0] = False
    mem_b = _mem(_entity('Parser'))
    assert recall.fold_hits('', '', mem_b) is True
    assert mem_b['entities'][0]['hits'] == 1


def test_the_mark_asks_for_a_time_the_filesystem_can_store(sidecar, monkeypatch):
    """RED probe (the direct pin): the times the fold requests for its unreadable
    fold file must be storable on FAT/exFAT (>= the 1980 epoch) and still old
    enough to pass the cutoff at :479 (< now - FOLD_ORPHAN_AGE)."""
    recall._log_hits('', '', ['Parser'])
    _make_unreadable(monkeypatch, sidecar)
    calls = _install_utime_recorder(monkeypatch)
    assert recall.fold_hits('', '', _mem(_entity('Parser'))) is False
    folds = glob.glob(sidecar + '.fold.*')
    assert len(folds) == 1
    marks = [times for path, times in calls
             if path == folds[0] and times is not None]
    assert marks, 'the orphan mark must be attempted on the fold file'
    for times in marks:
        assert FAT_EPOCH <= min(times) <= max(times) < time.time() - recall.FOLD_ORPHAN_AGE


def test_the_freshness_stamps_around_the_rename_still_mean_fresh(sidecar, monkeypatch):
    """Control (green both sides): the pre-rename stamp (:463) and the post-rename
    stamp (:474) must keep taking no `times` argument — 'now', so a concurrent
    fold does not steal a file it is still reading (:460-461, :471-473)."""
    recall._log_hits('', '', ['Parser'])
    _make_unreadable(monkeypatch, sidecar)
    calls = _install_utime_recorder(monkeypatch)
    assert recall.fold_hits('', '', _mem(_entity('Parser'))) is False
    folds = glob.glob(sidecar + '.fold.*')
    assert len(folds) == 1
    assert (sidecar, None) in calls, 'the pre-rename stamp must still mean fresh'
    assert (folds[0], None) in calls, 'the post-rename stamp must still mean fresh'


def test_a_genuinely_old_foreign_fold_is_collected_and_a_young_one_is_left(sidecar):
    """Control (green both sides): the orphan cutoff at :479-483 itself is untouched —
    an old foreign fold file is collected by the next fold, a young one is left
    alone, so a live concurrent fold's file is never stolen."""
    recall._log_hits('', '', ['Parser'])
    old_foreign = sidecar + '.fold.aaa'
    young_foreign = sidecar + '.fold.bbb'
    with open(old_foreign, 'w', encoding='utf-8') as f:
        f.write('Lexer\n')
    with open(young_foreign, 'w', encoding='utf-8') as f:
        f.write('Tokenizer\n')
    old = time.time() - recall.FOLD_ORPHAN_AGE - 10
    real_utime(old_foreign, (old, old))
    mem = _mem(_entity('Lexer'), _entity('Tokenizer'))
    assert recall.fold_hits('', '', mem) is True
    assert mem['entities'][0]['hits'] == 1, 'the old foreign fold is collected'
    assert mem['entities'][1]['hits'] == 0, 'the young fold is left to its live fold'
    assert os.path.isfile(young_foreign), 'a young fold file may belong to a live fold'


def test_a_filesystem_that_refuses_every_utime_still_does_not_raise(sidecar, monkeypatch):
    """Control (green both sides): the three `except OSError: pass` arms at
    :464-465, :475-476 and :503-504 stay arms — a read-only mount or a share with
    no set-times must not raise out of a fold, which is why the fix is not
    'remove the try'."""
    def raise_always(path, times=None, **kw):
        raise OSError(1, 'Operation not permitted', path)

    recall._log_hits('', '', ['Parser'])
    _make_unreadable(monkeypatch, sidecar)
    monkeypatch.setattr(recall.os, 'utime', raise_always)
    assert recall.fold_hits('', '', _mem(_entity('Parser'))) is False
    assert glob.glob(sidecar + '.fold.*') != []
