"""T-9460 F1: `quota._window_reset_ts` (claude_sessions/quota.py:347-356) parsed the
poller's reset string with `datetime.fromisoformat(...).timestamp()` instead of the
repo's shared instant parser, so a far-future reset erased the quota latch it just
wrote and a naive reset was read in the machine's zone.

The reset is the provider's `resets_at` text passed through verbatim by
`worst_window`; the value `_window_reset_ts` returns is the whole span of the
cross-process latch `note_limit` writes. The latch is read back through
`_latch_get`, whose `_MAX_LATCH` ceiling is the reason a far-future stamp is not
merely a cosmetic wrong number — quota.py:278 refuses any entry whose `until` is
beyond now + 30 days and answers `(0.0, False)`, so the account that was just
refused is reported clean and goes straight back into `headroom()` and the picker.

RED before the fix: probes 1 and 2 (far-future reset erases the latch and puts the
account back in play) and probe 3 (naive reset read in the machine's local zone).
Probes 4, 5 and 6 are controls: probe 4 pins agreement with
`archeus.core.domain.instants.instant` on every reset shape (on this interpreter
the out-of-range and pre-epoch rows are the divergent ones), probe 5 pins the
fail-open and the ordinary latch, probe 6 pins that a non-string reset answers 0.0
and never raises out of the guard.

Latch rig copied (never imported) from tests/test_fyq493_rows.py:130-140: every
test patches `quota.latch_file` to a path under tmp_path — the default is under
the temp root and an absolute path outside it would make the write refuse to
create the folder and `note_limit` would answer False — clears the read cache
`quota._latch = (0.0, {})` first and pops `quota._observed` / `quota._window_observed`
for the key before the assertion that is supposed to be answered by the file.
"""

import calendar
import os
import time
from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.domain import instants
from claude_sessions import quota


@pytest.fixture
def latch(monkeypatch, tmp_path):
    """The latch rig of tests/test_fyq493_rows.py:130-140 (copied, never imported)."""
    monkeypatch.setattr(quota, 'latch_file', lambda: str(tmp_path / 'latch.json'))
    monkeypatch.setattr(quota, '_latch', (0.0, {}))
    monkeypatch.setattr(quota, '_observed', {})
    monkeypatch.setattr(quota, '_window_observed', {})
    return str(tmp_path / 'latch.json')


def _patch_window(monkeypatch, reset):
    """Patch the poller's cache slot — pct 0.0 so nothing downstream can satisfy an
    assertion by the 'window is full' route."""
    monkeypatch.setattr(quota, 'worst_window',
                        lambda cfgdir=None: (0.0, 'week', reset))


# ── probe 1: THE defect — a far-future reset erases the latch (RED before the fix) ──

def test_a_reset_beyond_the_latch_ceiling_still_latches_the_account(latch, monkeypatch, tmp_path):
    _patch_window(monkeypatch, '9999-12-31T23:59:59+00:00')
    cfg = str(tmp_path / 'acct')
    assert quota.note_limit(cfgdir=cfg, window=True) is True
    until, was_window = quota._latch_get(quota._key(cfg))
    # RED today: _latch_get drops the entry at quota.py:278 and answers (0.0, False)
    # — the account a 429 was just *seen* on is reported clean. After the fix the
    # stamp is not a time, _window_reset_ts answers 0.0 and `until` is the
    # documented fail-open, now + _DECIDED_TTL.
    assert was_window is True and time.time() <= until <= time.time() + 1800


# ── probe 2: the public face of probe 1 (RED before the fix) ─────────────────────────

def test_a_reset_beyond_the_latch_ceiling_does_not_put_the_account_back_in_play(latch, monkeypatch, tmp_path):
    _patch_window(monkeypatch, '9999-12-31T23:59:59+00:00')
    cfg = str(tmp_path / 'acct')
    assert quota.note_limit(cfgdir=cfg, window=True) is True
    # the assertion must be answered by the FILE, not by the in-process dicts
    quota._observed.pop(quota._key(cfg), None)
    quota._window_observed.pop(quota._key(cfg), None)
    # RED today: False — the latch is unreadable and pct is 0.0 so reason() finds
    # nothing. Green after the fix. Assert on the boolean only, never a reason string.
    assert quota.is_exhausted(cfg) is True


# ── probe 3: THE second probe — a naive reset in the machine's zone (RED before the fix) ──

@pytest.fixture
def posix_tz_utc_plus_2():
    """TZ='ABC-2': a POSIX zone string (UTC+2, no DST), so no tzdata file is consulted
    and the answer does not depend on the image's zone table. `monkeypatch` does not
    know that `tzset` must follow the variable, so it is restored by hand."""
    if not hasattr(time, 'tzset'):  # Windows: the C runtime has no tzset, so the local zone cannot be moved here
        pytest.skip('time.tzset is POSIX only')
    old = os.environ.get('TZ')
    os.environ['TZ'] = 'ABC-2'
    time.tzset()
    yield
    if old is None:
        del os.environ['TZ']
    else:
        os.environ['TZ'] = old
    time.tzset()


def test_a_naive_reset_is_the_same_instant_the_banner_shows(posix_tz_utc_plus_2, monkeypatch, tmp_path):
    _patch_window(monkeypatch, '2099-01-02T03:04:05')
    # RED today: fromisoformat hands back a naive datetime and .timestamp() reads it
    # as local time — seven thousand two hundred seconds early on a UTC+2 host —
    # while usage._fmt_reset shows the operator the text and statusline shows them
    # the instant() reading. After the fix the naive stamp is UTC, as instants.py states.
    assert quota._window_reset_ts(cfgdir=str(tmp_path / 'acct')) \
        == calendar.timegm((2099, 1, 2, 3, 4, 5, 0, 0, 0))


# ── probe 4: version/platform agreement with the shared parser (table control) ────────

RESET_SHAPES = (
    '2026-01-02T03:04:05+00:00',
    '2026-01-02T03:04:05Z',
    '2026-01-02T03:04:05.5Z',
    '2026-01-02T03:04:05.1234567+00:00',
    '2026-01-02T24:00:00+00:00',
    '2026-01-02T03:04:05-05:00',
    '1969-12-31T23:59:59+00:00',
    '9999-12-31T23:59:59+00:00',
    'not a time',
    '',
)


@pytest.mark.parametrize('shape', RESET_SHAPES)
def test_every_reset_shape_answers_the_shared_parser(monkeypatch, tmp_path, shape):
    _patch_window(monkeypatch, shape)
    at = instants.instant(shape)
    want = at.timestamp() if at is not None else 0.0
    # the point is the equality, not any one row: the guard, the banner and the docs
    # must say the same thing on 3.10 through 3.14
    assert quota._window_reset_ts(cfgdir=str(tmp_path / 'acct')) == want


# ── probe 5: GREEN control — not-a-time answers 0.0, an ordinary latch is untouched ──

def test_a_reset_that_is_not_a_time_answers_zero_and_the_ordinary_latch_is_untouched(latch, monkeypatch, tmp_path):
    _patch_window(monkeypatch, '')
    assert quota._window_reset_ts(cfgdir=str(tmp_path / 'acct')) == 0.0
    _patch_window(monkeypatch, 'yesterday')
    assert quota._window_reset_ts(cfgdir=str(tmp_path / 'acct')) == 0.0

    reset = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    _patch_window(monkeypatch, reset)
    cfg = str(tmp_path / 'acct')
    want = instants.instant(reset).timestamp()
    assert quota.note_limit(cfgdir=cfg, window=True) is True
    quota._observed.pop(quota._key(cfg), None)
    until, was_window = quota._latch_get(quota._key(cfg))
    # a real latch is still a real latch: the fix must not shorten it
    assert was_window is True and abs(until - want) <= 2.0


# ── probe 6: GREEN control — a non-string reset answers 0.0 and never raises ─────────

def test_a_non_string_reset_from_a_malformed_provider_answer_answers_zero(latch, monkeypatch, tmp_path):
    for junk in (12345, {'z': 1}):
        _patch_window(monkeypatch, junk)
        assert quota._window_reset_ts(cfgdir=str(tmp_path / 'acct')) == 0.0

    _patch_window(monkeypatch, {'z': 1})
    cfg = str(tmp_path / 'acct')
    assert quota.note_limit(cfgdir=cfg, window=True) is True
    until, was_window = quota._latch_get(quota._key(cfg))
    # never raises out of the guard: today the AttributeError is luck (swallowed by
    # a bare except), after the fix `instant` refuses at its isinstance test
    assert was_window is True and time.time() <= until <= time.time() + 1800
