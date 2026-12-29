"""T-3195: `Event.at` is validated — the envelope's instant is checked with the
predicate the tree already has, `instants.instant`, beside its eleven siblings in
`Event.__post_init__`.

The guard under test is the source slice `core/domain/events.py:197-248` at the
card's tip (the eleven `problems.append` checks of `__post_init__` and their
single `raise ValueError`; :197-250 at this checkout's tip) plus its one import.
Before the fix `at` was checked against none of it, so `'soon'`, `''`,
`'2026-13-45T99:00:00Z'` or `None` built a valid event that the P2 writer
stored, the outbox replayed and metrics/doctor aged (`instants.instant` answers
None for those, so every consumer degraded differently).

Branches selected (the card's five probes):
- refused instants: 'soon', '', '2026-13-45T99:00:00Z', None -> ValueError
  naming `at` among the problems;
- non-string instants: 1730000000, ['2026-10-18T01:00:00.000Z'] -> ValueError
  naming `at` (instants.instant already maps a non-string to None, so no extra
  type check belongs in `__post_init__`);
- accepted instants (the guard must not be stricter than the formats the tree
  writes): now_iso(), the seeded ms/Z form, an offset form, a naive form
  (instants' rule: naive is UTC), and a fraction shorter than three digits
  (`_micro` pads it);
- the envelope round trip through to_envelope/from_envelope, and from_envelope
  refusing a valid envelope whose `at` is replaced by 'soon';
- problem aggregation: a broken `at` and a broken visibility are named
  together in one ValueError, proving the new line joins the list.

The `_event(**kw)` helper, the pinned ULID and the synthetic ids are copied
from tests/v1/unit/test_gaps_core_domain_events.py (that file is never
imported). Pure values only: no database, no writer, no subprocess, no
network, no sleeps, no clock fiddling beyond the literal `at` strings.
"""

import pytest

from archeus.core.domain import events, ids
from archeus.core.domain.values import Ref

#: Pinned so every malformed variant below is a one-character edit of a known good id.
ULID = ids.new_ulid(at_ms=1_700_000_000_123, entropy=42)
PRN = 'prn_' + ULID
MSN = ids.new_id('mission')


def _event(**kw):
    """A valid `mission.state_changed` event with one thing broken (or changed)."""
    kw.setdefault('type', 'mission.state_changed')
    kw.setdefault('id', ULID)
    kw.setdefault('at', events.now_iso())
    kw.setdefault('subject', Ref('mission', MSN))
    kw.setdefault('actor', Ref('user_device', PRN))
    return events.Event(**kw)


def _refused(**kw):
    """Build an event that must be refused and return the message it refused with."""
    with pytest.raises(ValueError) as got:
        _event(**kw)
    return str(got.value)


def _raised(frame):
    """`from_envelope` of a frame that must be refused -> the message it refused with."""
    with pytest.raises(ValueError) as got:
        events.Event.from_envelope(frame)
    return str(got.value)


# ── 1. an `at` that is not an instant is refused (red before the fix) ─────────

def test_an_event_whose_instant_is_not_an_instant_is_refused():
    for bad in ('soon', '', '2026-13-45T99:00:00Z', None):
        msg = _refused(at=bad)
        assert 'at is not an instant' in msg, repr(bad)


# ── 2. a non-string `at` is a refused value, not a TypeError ─────────────────

def test_a_non_string_instant_is_refused_and_not_a_type_error():
    for bad in (1730000000, ['2026-10-18T01:00:00.000Z']):
        msg = _refused(at=bad)
        assert 'at is not an instant' in msg, repr(bad)


# ── 3. the guard is no stricter than the instants the tree writes ────────────

def test_every_instant_the_tree_writes_is_accepted():
    for good in (
        events.now_iso(),                      # what new_event() defaults to
        '2026-10-18T01:00:00.000Z',             # the seeded metrics/doctor format
        '2026-10-18T03:00:00.000+02:00',        # offset form
        '2026-10-18T01:00:00',                  # naive: UTC, never local time
        '2026-10-18T01:00:00.5Z',               # short fraction: _micro pads it
    ):
        e = _event(at=good)                    # must not raise
        assert e.at == good


# ── 4. the envelope round trip survives the new check ────────────────────────

def test_the_envelope_round_trip_survives_the_new_check():
    e = _event()
    assert events.Event.from_envelope(e.to_envelope()).at == e.at
    env = e.to_envelope()
    env['at'] = 'soon'
    msg = _raised(env)
    assert 'at is not an instant' in msg


# ── 5. the new line joins the problem list, it does not raise early ──────────

def test_the_problems_are_still_reported_together():
    msg = _refused(at='soon', visibility='sideways')
    assert 'at is not an instant' in msg
    assert 'visibility must be user or system' in msg
