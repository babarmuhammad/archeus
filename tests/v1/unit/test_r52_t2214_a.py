"""R52 probes for T-2214 finding F6 (archeus/core/sessions/service.py _epoch).

_epoch gives the lower bound for a pi session's transcript search. A stamp it
cannot read gives 0.0, which searches all of time. These probes pin that a
well-formed ISO 8601 stamp, in a shape the codebase also writes elsewhere
(millisecond precision, UTC offset), gives its own instant. The stamp the service
writes today (whole seconds, Z) must keep giving the same value.
Pure function calls: no files, no processes, no network.
"""

from datetime import datetime, timezone

import pytest

from archeus.core.sessions import service


def _instant(*fields, tz=timezone.utc):
    return datetime(*fields, tzinfo=tz).timestamp()


def test_a_whole_second_utc_stamp_keeps_its_value():
    # the shape application/sessions.py _now() writes today
    assert service._epoch('2026-11-17T10:00:00Z') == _instant(2026, 11, 17, 10)


@pytest.mark.xfail(strict=True, reason='sessions/service.py _epoch parses with strptime '
                   'only, so a millisecond stamp (what core/domain/events.now_iso writes) '
                   'gives 0.0, the search-all bound, instead of its instant')
def test_a_millisecond_utc_stamp_gives_its_instant():
    got = service._epoch('2026-11-17T10:00:00.123Z')
    assert got == pytest.approx(_instant(2026, 11, 17, 10) + 0.123, abs=1e-3)


@pytest.mark.xfail(strict=True, reason='sessions/service.py _epoch parses with strptime '
                   'only, so an offset stamp gives 0.0, the search-all bound, instead of '
                   'the same instant as its UTC form')
def test_an_offset_stamp_gives_the_same_instant_as_its_utc_form():
    got = service._epoch('2026-11-17T12:00:00+02:00')
    assert got == _instant(2026, 11, 17, 10)
