"""fyq1765 (owner 118): the manager's usage pass moves a registered account between
AVAILABLE and CONSTRAINED ("Near its ceiling"), and a task routed on it gets the smaller
model. A new account's tasks ceiling is 80 - 10 - 10 = 60, so the mark is 55."""

import time
from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.application import attention, errors, lifecycle, resources
from archeus.core.domain import entities
from archeus.core.execution import manager as M
from archeus.core.routing import router as R
from archeus.core.routing.usage import FakeUsageFeed
from archeus.harnesses.base import ModelInfo
from archeus.harnesses.fake import FakeHarness

from v1.integration.test_policy import task
from v1.integration.test_routing import Rig

MODELS = (ModelInfo('m-small', 'small'), ModelInfo('m-mid', 'mid'))


@pytest.fixture
def r(db):
    return Rig(db, adapters=[FakeHarness(models=MODELS)])


def _manager(r):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.db, m.usage, m.actor = r.db, r.feed, r.system
    return m


def _health(r, aid):
    (a,) = r.all(entities.Account, id=aid)
    return a.health


def _fire(r, aid, *triggers):
    def go(tx, *, actor):
        for t in triggers:
            lifecycle.fire(tx, entities.Account, aid, t, actor=actor, reason='test')
    r.do(go)


def _stamp(delta_s):
    return (datetime.now(timezone.utc) + timedelta(seconds=delta_s)).isoformat()


def test_usage_near_the_ceiling_routes_the_smaller_model_until_it_drops(r):
    acct = r.account('A')
    r.feed.set(acct, '5h', 45)
    _manager(r)._ask_usage()
    assert _health(r, acct) == 'CONSTRAINED'
    mid = r.ready(task('t1', 'write_repo', min_model_tier='mid'))
    r.dispatch(mid)
    (rd,) = r.rds(mission_id=mid)
    assert (rd.selected, rd.model) == (acct, 'm-small')
    r.feed.set(acct, '5h', 44.9)
    _manager(r)._ask_usage()
    assert _health(r, acct) == 'AVAILABLE'
    reasons = [e['payload']['reason'] for e in _account_moves(r)]
    assert reasons[-2:] == [
        'usage 45% is near its 60% ceiling for tasks (near from 45%)',
        'usage 44.9% is no longer near its 60% ceiling for tasks (near from 45%)']


def _account_moves(r):
    return r.events('account_health.state_changed')


def test_an_unchanged_account_writes_nothing(r):
    low, high = r.account('A'), r.account('B')
    r.feed.set(low, '5h', 10)
    r.feed.set(high, '5h', 90)
    m = _manager(r)
    m._ask_usage()
    head = r.head()
    m._ask_usage()
    assert (_health(r, low), _health(r, high)) == ('AVAILABLE', 'CONSTRAINED')
    assert r.head() == head and r.all(entities.UsageSnapshot) == []


def test_no_reading_and_a_reset_window_never_constrain_and_a_reset_releases(r):
    acct = r.account('A')
    m = _manager(r)
    r.feed.default_pct = None
    m._ask_usage()
    assert _health(r, acct) == 'AVAILABLE'
    # a window past its length, then one whose reset time has passed
    old = FakeUsageFeed(clock=lambda: time.time() - 6 * 3600)
    old.set(acct, '5h', 99)
    passed = FakeUsageFeed()
    passed.set(acct, '5h', 99, resets_at=_stamp(-60))
    for feed in (old, passed):
        m.usage = feed
        m._ask_usage()
        assert _health(r, acct) == 'AVAILABLE'
        r.feed.set(acct, '5h', 99)
        m.usage = r.feed
        m._ask_usage()
        assert _health(r, acct) == 'CONSTRAINED'
        m.usage = FakeUsageFeed(default_pct=None)     # silent: says nothing either way
        m._ask_usage()
        assert _health(r, acct) == 'CONSTRAINED'
        m.usage = feed
        m._ask_usage()
        assert _health(r, acct) == 'AVAILABLE'


def test_a_reset_window_leaves_the_one_still_running_to_count(r):
    acct = r.account('A')
    r.feed.set(acct, '5h', 99, resets_at=_stamp(-60))
    r.feed.set(acct, '7d', 56, resets_at=_stamp(3600))
    _manager(r)._ask_usage()
    assert _health(r, acct) == 'CONSTRAINED'


def test_a_reading_that_only_went_stale_does_not_move_the_account(r):
    acct = r.account('A')
    feed = FakeUsageFeed(clock=lambda: time.time() - 200)
    feed.set(acct, '5h', 44)
    m = _manager(r)
    m.usage = feed
    m._ask_usage()
    assert _health(r, acct) == 'AVAILABLE'


def test_a_stored_reading_counts_when_the_feed_is_silent(r):
    acct = r.account('A')
    r.feed.set(acct, '5h', 56)
    r.do(resources.observe, readings={acct: r.feed.read({'id': acct})})
    m = _manager(r)
    m.usage = FakeUsageFeed(default_pct=None)
    m._ask_usage()
    assert _health(r, acct) == 'CONSTRAINED'


def test_a_changed_ceiling_takes_effect_at_the_next_pass(r):
    acct = r.account('A')
    r.feed.set(acct, '5h', 56)
    m = _manager(r)
    m._ask_usage()
    r.do(resources.set_resource_policy, who=r.user, account_id=acct, allocation_pct=95)
    m._ask_usage()
    assert _health(r, acct) == 'AVAILABLE'
    r.do(resources.set_resource_policy, who=r.user, account_id=acct, allocation_pct=80)
    m._ask_usage()
    assert _health(r, acct) == 'CONSTRAINED'


@pytest.mark.parametrize('path,state', [
    (('window_exhausted',), 'LIMITED'), (('error_storm',), 'DEGRADED'),
    (('error_storm', 'errors_persist'), 'OPEN'), (('user_disables',), 'DISABLED')])
def test_no_other_state_is_touched(r, path, state):
    acct = r.account('A')
    unverified = r.account('U', auth=None)
    _fire(r, acct, *path)
    for pct in (99, 1):
        r.feed.default_pct = pct
        _manager(r)._ask_usage()
        assert (_health(r, acct), _health(r, unverified)) == (state, 'UNVERIFIED')


def test_one_accounts_lost_race_or_bad_row_does_not_stop_the_others(r, monkeypatch):
    ids_ = [r.account(x) for x in 'ABC']
    r.feed.default_pct = 90
    m = _manager(r)
    real = resources.usage_move

    def bad(conn, account_id, *a):
        if account_id == ids_[0]:
            raise ValueError('a row that will not decode')
        return real(conn, account_id, *a)

    def do(command, **kw):
        if kw['account_id'] == ids_[1]:
            raise errors.LOST_RACE[0].__new__(errors.LOST_RACE[0])
        return M.ExecutionManager._do(m, command, **kw)
    monkeypatch.setattr(resources, 'usage_move', bad)
    m._do = do
    m._ask_usage()
    assert [_health(r, x) for x in ids_] == ['AVAILABLE', 'AVAILABLE', 'CONSTRAINED']


def test_an_account_near_its_ceiling_can_still_be_disabled_and_asks_for_nobody(r):
    acct = r.account('A')
    r.feed.set(acct, '5h', 90)
    _manager(r)._ask_usage()
    assert 'CONSTRAINED' not in dict(attention.ACCOUNT)
    r.do(resources.set_account_enabled, who=r.user, account_id=acct, enabled=False)
    assert _health(r, acct) == 'DISABLED'


@pytest.mark.parametrize('cap, mark', [(60, 45), (30, 15), (16, 8), (15, 7.5), (10, 5)])
def test_a_small_ceiling_keeps_a_part_that_is_not_near(cap, mark):
    # 15 points below a ceiling of 15 is every reading, 0 % included
    assert R.near_from(cap) == mark


def test_an_account_with_a_small_ceiling_leaves_constrained_again(r):
    acct = r.account('A', allocation_pct=15, reserve_pct=0, brain_reserve_pct=0)
    m = _manager(r)
    for pct, health in ((0, 'AVAILABLE'), (9, 'CONSTRAINED'), (2, 'AVAILABLE')):
        r.feed.set(acct, '5h', pct)
        m._ask_usage()
        assert _health(r, acct) == health, pct
