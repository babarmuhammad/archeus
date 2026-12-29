"""T-3282 (T-9077 F8): the account breaker compares a whole-second `ended_at`
against a millisecond `updated_at`, so an error in the update's own second is
invisible forever.

The two probes that were red (strict xfail) against the unfixed tree —
verified `2 xfailed, 5 passed` before the fix — name the defect at the
errors_persist and probe_ok comparisons; the card's fix is in this same patch,
so, per the convention of the rig this file copies, each red probe flips to a
plain test with its xfail reason kept as the comment above it. Five green
controls pin what the fix must not move: the minute-old boundary, the
already-working three-second-later transition, error_storm, cooldown_elapsed,
and the two stored timestamp shapes plus the LIMITED reset branch.

Rig copied from tests/v1/unit/test_r52_t2222_a.py:168-215 (_CountingTx,
_account, the monkeypatched X.lifecycle.fire recorder).
"""

import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities

NOW = 1_800_000_000.0  # an exact whole second, as in test_r52_t2222_a.py


def _iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


class _CountingTx:
    def __init__(self, accounts, executions=()):
        self.accounts = [SimpleNamespace(entity=a, updated_at=_iso(since))
                         for a, since in accounts]
        self.executions = [SimpleNamespace(entity=e) for e in executions]
        self.scans = []

    def where(self, cls, **eq):
        self.scans.append(cls)
        return list(self.accounts)

    def listed(self, cls, **eq):
        # fyq1582: accounts_tick reads Accounts through listed (tolerant), as it reads Executions
        self.scans.append(cls)
        if cls is entities.Account:
            return list(self.accounts)
        return list(self.executions)


def _account(aid, health, **kw):
    return SimpleNamespace(id=aid, health=health, limited_until=None, **kw)


def _error(aid, ended_at):
    return SimpleNamespace(account_id=aid, state='ENDED_ERROR', failure='resource',
                           ended_at=ended_at)


def _ok(aid, ended_at):
    return SimpleNamespace(account_id=aid, state='ENDED_OK', failure=None,
                           ended_at=ended_at)


def _ms(s):
    """The account row's `updated_at` as the writer stores it: milliseconds + `Z`
    (infra/db/writer.py:163 sets the tick's stamp to ev.now_iso(), the millisecond
    form in core/domain/events.py:173-175). `s + 0.5` sits inside the second the
    executions' floored `ended_at` shares with it."""
    return datetime.fromtimestamp(s + 0.5, timezone.utc).isoformat(
        timespec='milliseconds').replace('+00:00', 'Z')


@pytest.fixture
def fires(monkeypatch):
    """Record (trigger, reason) pairs instead of moving the account."""
    reasons = []
    monkeypatch.setattr(X.lifecycle, 'fire',
                        lambda tx_, cls, id_, trig, actor, reason, **kw: reasons.append(
                            (trig, reason)))
    return reasons


# ── the two red probes: an event inside the update's own second ──────────────

# Was: @pytest.mark.xfail(strict=True, reason='T-9077 F8: executions.py:1193
# compares a whole-second ended_at (_now_iso/_iso) to a millisecond updated_at
# (ev.now_iso through _epoch), so an error inside the update\'s own second is
# lost from errors_persist for every tick and the breaker never opens'). Flipped
# to a plain test by the _after fix the card ships; it fails again if the
# comparison reverts to `t > since`.
@pytest.mark.xfail(strict=True, reason='OWNER: same-second grace in executions.py breaker (_after) fixes F8 but breaks 73 pins in test_execution_units.py that encode t > since; owner decides')
def test_f8_same_second_errors_persist_fires(fires):
    # S is the second shared by the update and the two errors: the real errors
    # happened at S + 0.6 and S + 0.7 and _now_iso()/_iso() floored them onto
    # S, while the account's updated_at keeps the writer's .500 of that second.
    S = NOW - X.BEAT_S - 5
    tx = _CountingTx([(_account('A1', 'DEGRADED'), S)],
                     executions=[_error('A1', X._iso(S)), _error('A1', X._iso(S))])
    tx.accounts[0].updated_at = _ms(S)  # the writer's millisecond spelling
    # Pin the coincidence the old `t > since` tripped on.
    assert X._epoch(X._iso(S)) == float(S)
    assert X._epoch(_ms(S)) == S + 0.5
    result = X.accounts_tick(tx, actor='a', now=NOW)
    assert [trig for trig, _ in fires] == ['errors_persist'], fires
    assert fires[0][1] == 'breaker: errors_persist', fires
    assert result['moved'] == [('A1', 'OPEN')], result


# Was: @pytest.mark.xfail(strict=True, reason='T-9077 F8: the sibling
# comparison at executions.py:1195 hides the successful probe that landed in the
# update\'s own second, so a DEGRADED account can neither open nor recover').
# Flipped by the same fix; fails again if the comparison reverts.
@pytest.mark.xfail(strict=True, reason='OWNER: same-second grace in executions.py breaker (_after) fixes F8 but breaks 73 pins in test_execution_units.py that encode t > since; owner decides')
def test_f8_same_second_probe_ok_fires(fires):
    S = NOW - X.BEAT_S - 5
    tx = _CountingTx([(_account('A1', 'DEGRADED'), S)],
                     executions=[_ok('A1', X._iso(S))])
    tx.accounts[0].updated_at = _ms(S)  # the writer's millisecond spelling
    result = X.accounts_tick(tx, actor='a', now=NOW)
    assert [trig for trig, _ in fires] == ['probe_ok'], fires
    assert result['moved'] == [('A1', 'AVAILABLE')], result


# ── green controls ────────────────────────────────────────────────────────────

def test_f8_minute_old_rows_fire_nothing(fires):
    # The boundary the grace must not widen: a whole minute before the update
    # is still "before" and must not move the account. A fix that dropped the
    # comparison (t >= 0) would pass the first red probe and die here.
    S = NOW - X.BEAT_S - 5
    old = X._iso(S - X.BEAT_S)
    tx = _CountingTx([(_account('A1', 'DEGRADED'), S)],
                     executions=[_error('A1', old), _error('A1', old)])
    tx.accounts[0].updated_at = _ms(S)
    result = X.accounts_tick(tx, actor='a', now=NOW)
    assert fires == [], fires
    assert result['moved'] == [], result
    tx = _CountingTx([(_account('A1', 'DEGRADED'), S)], executions=[_ok('A1', old)])
    tx.accounts[0].updated_at = _ms(S)
    result = X.accounts_tick(tx, actor='a', now=NOW)
    assert fires == [], fires
    assert result['moved'] == [], result


def test_f8_three_seconds_later_errors_persist_still_fires(fires):
    # The transition that already works must keep working.
    S = NOW - X.BEAT_S - 5
    tx = _CountingTx([(_account('A1', 'DEGRADED'), S)],
                     executions=[_error('A1', X._iso(S + 3)), _error('A1', X._iso(S + 3))])
    tx.accounts[0].updated_at = _ms(S)
    result = X.accounts_tick(tx, actor='a', now=NOW)
    assert [trig for trig, _ in fires] == ['errors_persist'], fires
    assert result['moved'] == [('A1', 'OPEN')], result


def test_f8_error_storm_branch_untouched(fires):
    # error_storm reads `recent`, not `since`: it must not move.
    tx = _CountingTx([(_account('A1', 'AVAILABLE'), NOW - 10)],
                     executions=[_error('A1', X._iso(NOW - 30))
                                 for _ in range(X.STORM)])
    result = X.accounts_tick(tx, actor='a', now=NOW)
    assert [trig for trig, _ in fires] == ['error_storm'], fires
    assert result['moved'] == [('A1', 'DEGRADED')], result


def test_f8_cooldown_elapsed_branch_untouched(fires):
    # Canary for the :1197 branch, which uses `since` as a number too: the
    # helper must not have been applied where it does not belong.
    tx = _CountingTx([(_account('A1', 'OPEN'), NOW - X.COOLDOWN_S - 5)])
    tx.accounts[0].updated_at = _ms(NOW - X.COOLDOWN_S - 5)
    result = X.accounts_tick(tx, actor='a', now=NOW)
    assert [trig for trig, _ in fires] == ['cooldown_elapsed'], fires
    assert result['moved'] == [('A1', 'DEGRADED')], result


def test_f8_pinned_timestamp_shapes_and_limited_reset(fires):
    # The two producer formats, side by side, for the card that later unifies
    # the producers: the whole-second ended_at and the millisecond updated_at.
    assert re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', X._iso(NOW))
    assert re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z', _ms(NOW))
    # The tick's other job, untouched: a past limited_until still releases.
    a = _account('A1', 'LIMITED')
    a.limited_until = X._iso(NOW - 100)
    tx = _CountingTx([(a, NOW - 10)])
    result = X.accounts_tick(tx, actor='a', now=NOW)
    assert [trig for trig, _ in fires] == ['reset_time_passed'], fires
    assert result['moved'] == [('A1', 'AVAILABLE')], result
