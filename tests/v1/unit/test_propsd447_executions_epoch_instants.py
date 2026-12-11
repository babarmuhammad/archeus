"""T-3346: `executions._epoch` must read a stamp through `instants.instant`, so the schedule
and the circuit breaker see one UTC instant and a stamp the domain refuses never reaches a
sort key.

Today `_epoch` parses with `datetime.fromisoformat` and calls `.timestamp()` on the result
and never consults `instants`, so two things a reader must not miss: a pre-1970 or
post-3000 stamp (which `instants.instant` returns None for) reaches the comparisons of
`_newest`/`breaker_state`/`accounts_tick` as a number (probes 1-2), and a naive stamp —
which `_TYPED` allows for `ended_at`/`started_at` — is read as the machine's wall clock
instead of UTC (probe 3). Probes 4-5 are the green controls: the delegation must not move a
legal stamp by one second, and a value that is not a time must keep raising `ValueError`,
the type the `unblock_at='not a time'` refusal path depends on.

`_epoch` is a pure function of its argument: no database, no process, no thread, no clock
sleep. The only seam is `TZ` plus `time.tzset()`, restored in the same probe.
"""

import sys
import time
from datetime import datetime, timezone

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import instants

TEN_UTC = datetime(2026, 11, 5, 10, 0, tzinfo=timezone.utc).timestamp()


def test_a_stamp_before_the_epoch_of_the_world_is_refused_by_name():
    """instants.py:20-22 (_FIRST): a pre-1970 stamp is not a time, so `_epoch` must refuse
    it by name instead of handing back a negative float to `at <= now` (executions.py:188)."""
    with pytest.raises(ValueError) as e:
        X._epoch('1969-12-31T23:59:59Z')
    assert '1969-12-31T23:59:59Z' in str(e.value)


def test_a_stamp_after_the_domain_window_is_refused_by_name():
    """instants.py:20-22 (_LAST): a post-3000 stamp is refused too, so it cannot become the
    `max(..., key=...)` winner of executions.py:199 or the `until` of :215."""
    with pytest.raises(ValueError) as e:
        X._epoch('3001-01-01T00:00:00Z')
    assert '3001-01-01T00:00:00Z' in str(e.value)


@pytest.mark.skipif(sys.platform.startswith('win'),
                    reason='tzset is not available on Windows; probes 1-2 own the window here')
def test_a_naive_stamp_is_read_as_utc_and_not_as_the_machines_clock(monkeypatch):
    """instants.py:43-45: a naive value is UTC, never local time (T-106 r4). With the
    machine eight hours behind UTC the naive spelling must still be 10:00 UTC; today
    `fromisoformat(...).timestamp()` reads it as 10:00 in the shifted zone and is out by
    eight hours. The `Z` spelling is the same instant either way, and is pinned here so a
    rewrite cannot fix one form and forget the other."""
    try:
        monkeypatch.setenv('TZ', 'Etc/GMT+8')
        time.tzset()
        assert X._epoch('2026-11-05T10:00:00') == TEN_UTC
        assert X._epoch('2026-11-05T10:00:00Z') == TEN_UTC
    finally:
        monkeypatch.undo()      # re-sets the previous TZ (pytest owns its value)
        time.tzset()


def test_a_valid_stamp_is_the_unchanged_utc_instant():
    """The delegation moves nothing: every legal stamp stays exactly where
    `instants.instant` puts it (compare tests/v1/unit/test_gaps43_q796_account_breaker_clock_a.py:99
    `X._epoch(X._iso(S)) == float(S)` for the same promise on the writer's own formats)."""
    for iso in ('2026-11-05T10:00:00Z', '2026-11-05T10:00:00.500Z', '2026-11-05T12:00:00+02:00'):
        assert X._epoch(iso) == instants.instant(iso).timestamp()


def test_garbage_is_still_a_value_error_of_the_same_kind():
    """A value that is not a time stays a `ValueError` naming it: `fromisoformat` raises
    that type today and the `unblock_at='not a time'` refusal is built on it, so the new
    `instant() is None` branch must raise the same kind, never TypeError/AttributeError."""
    for iso in ('not a time', ''):
        with pytest.raises(ValueError) as e:
            X._epoch(iso)
        assert repr(iso) in str(e.value)
