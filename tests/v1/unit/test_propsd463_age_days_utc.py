"""T-3341 · _age_days must read its stamps as UTC, not through the local zone.

Finding T-9458 F9: the return at memory.py:1550-1559 combined `time.mktime`
(local-zone interpretation of the truncated UTC text, applying that zone's DST
rule for the stamp's own date) with the constant *standard* offset
`time.timezone`; during daylight-saving time the two no longer cancel and
every age in the module carried a spurious hour. The residue decides the two
deletion thresholds: `_INVALID_TTL_DAYS` (memory.py:55, the 30-day rule that
drops an invalidated fact in `_forget_locked`) and `_STALE_DAYS`
(memory.py:58, the 90-day rule that flags a live fact `stale`).

Red before the fix: probe 1 (the hour itself), probe 2 (the 30-day threshold)
and probe 3 (the 90-day threshold) fail, and in probe 5 the two DST arms
(mktime_off, timezone) = (7200, -3600) and (-14400, 18000) fail; the three
standard arms and probe 4 (guards and clamp) are green before and after.

The container's local zone is never read: both zone attributes are patched,
so this file gives the same answer in CI and on the owner's Windows box.
"""

import calendar
import time

import pytest

from claude_sessions import memory

NOW = 1_800_000_000


def _stamp(days_ago):
    return time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(NOW - days_ago * 86400))


def _fake_dst_zone(monkeypatch):
    """"The local zone claims this UTC wall clock is 02:00 local, DST offset
    +2" (`mktime` returns two hours ahead of true UTC) "while its standard
    offset is +1" (`time.timezone` is the negated standard offset, -3600)."""
    monkeypatch.setattr(memory.time, 'time', lambda: NOW)
    monkeypatch.setattr(memory.time, 'mktime', lambda t: calendar.timegm(t) - 7200)
    monkeypatch.setattr(memory.time, 'timezone', -3600)


def test_a_dst_local_zone_does_not_move_a_utc_stamp_by_an_hour(monkeypatch):
    """THE defect probe: a local zone whose DST offset (+2h) differs from the
    constant standard offset added by the old line (-(-1h)) used to inflate
    every age by the residue (here one hour). The stamp is UTC by
    construction (_iso writes offset-bearing UTC, [:19] drops it)."""
    _fake_dst_zone(monkeypatch)
    assert memory._age_days(_stamp(3)) == pytest.approx(3.0, abs=1e-9)


def test_the_thresholds_are_compared_on_the_utc_span(monkeypatch):
    """The consumer's stake at memory.py:1599: a fact invalidated 30 days
    minus one hour ago sits BELOW _INVALID_TTL_DAYS and must not be deleted.
    The fake DST hour used to push it over the line an hour early."""
    _fake_dst_zone(monkeypatch)
    stamp = time.strftime('%Y-%m-%dT%H:%M:%S',
                          time.gmtime(NOW - (memory._INVALID_TTL_DAYS * 86400 - 1800)))
    assert memory._age_days(stamp) < memory._INVALID_TTL_DAYS


def test_the_stale_boundary_is_not_crossed_by_the_local_zone(monkeypatch):
    """The other consumer at memory.py:1603: a live fact confirmed 90 days
    minus one hour ago must not be flagged stale by a fake DST hour."""
    _fake_dst_zone(monkeypatch)
    stamp = time.strftime('%Y-%m-%dT%H:%M:%S',
                          time.gmtime(NOW - (memory._STALE_DAYS * 86400 - 1800)))
    assert memory._age_days(stamp) < memory._STALE_DAYS


def test_the_clamp_and_the_guards_stay(monkeypatch):
    """GREEN control copied from tests/test_gaps11_memory_a.py:157-162 with
    the fake DST zone still applied: the fix cannot buy correctness by
    breaking the None guards or the max(0.0, ...) clamp."""
    _fake_dst_zone(monkeypatch)
    assert memory._age_days(None) is None
    assert memory._age_days('') is None
    assert memory._age_days('not a date') is None
    assert memory._age_days(12345) is None
    assert memory._age_days(_stamp(2)) == pytest.approx(2.0, abs=0.05)
    assert memory._age_days(_stamp(-3)) == 0.0
    # the [:19] truncation still reads the text, not the offset: the parse is
    # of '2026-01-01T09:15:00' as UTC wall clock, same tolerance style as the
    # owner file's control above
    truncated = calendar.timegm(
        time.strptime('2026-01-01T09:15:00', '%Y-%m-%dT%H:%M:%S'))
    assert memory._age_days('2026-01-01T09:15:00+00:00') == pytest.approx(
        (NOW - truncated) / 86400.0, abs=0.05)


@pytest.mark.parametrize('mktime_off, tz',
                         [(0, 0), (3600, -3600), (7200, -3600),
                          (-14400, 18000), (-18000, 18000)])
def test_the_answer_is_the_same_in_every_zone(monkeypatch, mktime_off, tz):
    """Five fake zones: UTC, an east standard hour, an east DST hour, a west
    DST hour and a west standard hour. The two DST arms are red before the
    fix (the offset mktime applied stopped cancelling the constant
    time.timezone the old line added); the three standard arms are green
    before and after, proving the fix does not move a value that was already
    right."""
    monkeypatch.setattr(memory.time, 'time', lambda: NOW)
    monkeypatch.setattr(memory.time, 'mktime',
                        lambda t: calendar.timegm(t) - mktime_off)
    monkeypatch.setattr(memory.time, 'timezone', tz)
    assert memory._age_days(_stamp(7)) == pytest.approx(7.0, abs=1e-9)
