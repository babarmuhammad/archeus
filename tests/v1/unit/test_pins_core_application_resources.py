"""T-407 hand-mutant pins on archeus/core/application/resources.py.

Every test here was written after reading the module in full and every test
that mentions it, and asking: would any existing test still fail if this
condition were inverted, removed or loosened? The UNCOVERED conditions are
pinned below, each with the mutation it catches. Each test fails on that
mutation and passes on the real source.

Platform-neutral: no OS calls, no sleeps, no network, no real process, every
instant fixed by the test through explicit `Z` ISO strings (the same seam the
existing tests use: the real writer on the ARCHEUS_HOME the v1 conftest pins
into the test's temp directory, scripted principals, rows stamped with their
own `created_at`). No test here relies on the machine's clock, its case
folding or its OS error text.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import commands, resources
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

HARNESS = 'fake'
#: every test decides at this instant and writes the rows' own created_at, so
#: no assertion moves with the clock or the platform of the machine reading it
NOW = resources._epoch('2026-09-16T10:00:00.000Z')
TODAY = resources._iso(NOW)[:10]


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def actors(db):
    def principal(kind, scopes):
        return Ref(kind, db.writer.execute(commands.register_principal, {
            'kind': kind, 'scopes': list(scopes)})['id'])
    return SimpleNamespace(
        user=principal('user_device', ('observe', 'control', 'approve', 'admin')),
        system=principal('system', ('system',)))


def do(db, command, **kw):
    return db.writer.execute(command, dict(kw))


def read(db, fn, *a, **kw):
    with db.read() as conn:
        return fn(conn, *a, **kw)


def account(db, actors, label='A', auth=True):
    probe = {'ok': True, 'detail': 'the probe said so'} if auth else None
    return do(db, resources.register_account, actor=actors.user, harness_id=HARNESS,
              label=label, auth_kind='api_key', auth=probe,
              home_ref='/logins/' + ids.new_ulid())['id']


def _world(db, actors):
    """A mission, a plan and one task on the real database; returns their ids."""
    mid, pid, tid = (ids.new_id(k) for k in ('mission', 'plan', 'task'))

    def run(tx, **_):
        tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                   objective='o', state='EXECUTING'), actor=actors.system)
        tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=actors.system)
        tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                                kind='code_change', state='RUNNING', max_attempts=3),
                  actor=actors.system)
        tx.append(new_event('mission.updated', Ref('mission', mid), actors.system, payload={})
                  )
    db.writer.execute(run, {})
    return mid, pid, tid


def put_decision(db, actors, *, subject, result, at=None, **fields):
    """One recorded RouteDecision, its created_at written by the test and not
    by the writer's clock (the same seam test_gaps_core_application_resources
    uses), so the day scans and the latest-decision reads are fixed points."""
    rd = entities.RouteDecision(id=ids.new_id('route_decision'), subject=subject,
                                decided_by='router', result=result, requirements={},
                                input_snapshot={}, **fields)

    def run(tx, **_):
        tx.insert(rd, actor=actors.system)
        tx.append(new_event('route.decided', Ref('route_decision', rd.id), actors.system,
                            payload={'result': result}))
        if at is not None:
            iso = resources._iso(at)
            tx.conn.execute('UPDATE route_decisions SET created_at = ?, updated_at = ? '
                            'WHERE id = ?', (iso, iso, rd.id))
    do(db, run)
    return rd.id


# ── 1. resources.py:91 — one home, one account: the guard is for local accounts ─
# Mutation caught: dropping `o.node_id is None` (or reading it inverted) makes a
# node's account block a local registration of the same home (and stops making a
# local duplicate raise). No existing test names node_id on an Account: the
# home-spelling test (test_gaps27_core_app_resources_outcomes_b.py:143) only ever
# compares two locally registered accounts.

def test_a_node_account_does_not_block_registering_that_home(db, actors):
    home = 'one/login/home'

    def seed(tx, **_):
        nid = ids.new_id('account')
        # a node account carries its raw home_ref without the canonical key: the
        # one-home scan falls back to canonical_home(o.home_ref), which the
        # `node_id is None` clause must still skip
        tx.insert(entities.Account(id=nid, harness_id=HARNESS, label='node',
                                   auth_kind='api_key', node_id=ids.new_id('execution_node'),
                                   home_ref=home), actor=actors.system)
        tx.append(new_event('account.registered', Ref('account', nid),
                            actors.system, payload={'harness_id': HARNESS}))
    do(db, seed)
    out = do(db, resources.register_account, actor=actors.user, harness_id=HARNESS,
             label='local', auth_kind='api_key', home_ref=home, auth=None)
    assert out['id']                                              # nothing refused
    # the control: a second LOCAL account of that same home is still refused
    with pytest.raises(ValueError, match='one home'):
        do(db, resources.register_account, actor=actors.user, harness_id=HARNESS,
           label='copy', auth_kind='api_key', home_ref=home, auth=None)


# ── 2. resources.py:120 — the `enabled` half of `if enabled and auth is not None` ─
# Mutation caught: dropping `enabled and` fires the probe's answer on a DISABLE
# too, so a user disabling an account with an ok probe in hand would bring it
# back AVAILABLE (or raise on the missing edge). The existing test
# (test_gaps_core_application_resources.py:157) only ever passes `auth` with
# enabled=True, so it reads the same either way.

def test_disabling_an_account_never_records_the_probes_answer(db, actors):
    acc = account(db, actors, label='B')
    out = do(db, resources.set_account_enabled, actor=actors.user, account_id=acc,
             enabled=False, auth={'ok': True, 'detail': 'the probe said so'})
    assert out['health'] == 'DISABLED'                  # a disable is not a health claim
    # the control: on enable the probe's answer still decides
    out = do(db, resources.set_account_enabled, actor=actors.user, account_id=acc,
             enabled=True, auth={'ok': True, 'detail': 'the probe said so'})
    assert out['health'] == 'AVAILABLE'


# ── 3. resources.py:201-203 — a reset that moved is news even inside the window ──
# Mutation caught: loosening the skip by dropping its third clause
# (`have.get('resets_at', {}).get(w) == resets.get(w)`) keeps the same pct and
# freshness as "not news", so the router keeps ordering accounts by a reset
# instant that has already passed. The existing staleness test
# (test_gaps_core_application_resources.py:351) never changes resets_at.

def test_a_changed_reset_is_news_even_inside_the_staleness_window(db, actors):
    acc = account(db, actors)
    quiet = account(db, actors, label='B')

    def observe(at, resets, pct=10.0):
        do(db, resources.observe, actor=actors.system, readings={
            acc: {'observed_at': at, 'windows': {'5h': pct}, 'source': 'scripted',
                  'resets_at': {'5h': resets}},
            quiet: {}})

    def stored():
        return sorted(r.entity.resets_at for r in
                      read(db, lambda c: rows.where(c, entities.UsageSnapshot,
                                                     account_id=acc)))
    observe(NOW, '2026-09-17T00:00:00+02:00')
    assert stored() == ['2026-09-17T00:00:00+02:00']
    observe(NOW + 60, '2026-09-18T00:00:00+02:00')        # same pct, fresh, reset moved
    assert stored() == ['2026-09-17T00:00:00+02:00', '2026-09-18T00:00:00+02:00']
    observe(NOW + 70, '2026-09-18T00:00:00+02:00')        # the same again is still not news
    assert stored() == ['2026-09-17T00:00:00+02:00', '2026-09-18T00:00:00+02:00']


# ── 4. resources.py:231-232 — the own-call scan reads own calls only ────────────
# Mutation caught: dropping the `kind == 'archeus_call'` filter (or the `or {}`
# guard) lets a task's RouteDecision — no outcome, `selected`, of today — into
# `own_calls` and so into `live_counts`: the account holds a concurrency slot
# for a routing record of a dispatch that has nothing of its own running. The
# helpers of test_gaps_core_application_resources.py write their task decisions
# as archeus_call too, and no test mixes the two kinds in one scan.

def test_the_own_call_scan_names_only_archeus_call_decisions(db, actors):
    acc = account(db, actors)
    flying = put_decision(db, actors, subject=Ref('archeus_call', 'brain'), purpose='brain',
                          result='selected', account_id=acc, harness_id=HARNESS, at=NOW)
    put_decision(db, actors, subject=Ref('task', ids.new_id('task')), result='selected',
                 account_id=acc, harness_id=HARNESS, at=NOW)
    with db.read() as conn:
        got = [r.entity.id for r in resources.own_calls(conn, NOW)]
        assert got == [flying]                           # the task's row is not an own call
        assert resources.live_counts(conn, TODAY, NOW) == {acc: {'running': 1,
                                                                 'lapsed': False}}


# ── 5. resources.py:315-323 — a cap is crossed AT the cap, on the measure it caps ─
# Mutation caught: `>=` turned into `>` (a spend that sits exactly on the user's
# cap never pauses the mission) and a swap of the (key, measure, unit) mapping
# (the cost cap judged on tokens). The existing crossings
# (test_spend_breaker.py:78, :95) use 500/400 and 2.25/1.5, never an equality,
# and no test names `spend_over_cap` itself.

def test_spend_over_cap_crosses_at_the_cap_itself():
    def mission(**rp):
        return SimpleNamespace(resource_preferences=rp)

    def spend(tokens=None, cost=None):
        return {'tokens': tokens, 'cost': cost}
    assert resources.spend_over_cap(spend(tokens=400), mission(max_tokens=400)) == \
        'spend cap reached: 400 of 400 tokens'            # exactly on the cap: crossed
    assert resources.spend_over_cap(spend(tokens=399), mission(max_tokens=400)) is None
    assert resources.spend_over_cap(spend(cost=1.0), mission(max_cost_usd=1.0)) == \
        'spend cap reached: 1.0 of 1.0 USD'               # the USD cap reads `cost`
    assert resources.spend_over_cap(spend(cost=0.9), mission(max_cost_usd=1.0)) is None
    # the guards: no cap, and a measure nothing reported, never cross
    assert resources.spend_over_cap(spend(tokens=10 ** 9, cost=99.0),
                                    SimpleNamespace(resource_preferences=None)) is None
    assert resources.spend_over_cap(spend(), mission(max_tokens=1, max_cost_usd=0.0)) is None


# ── 6. resources.py:544 — the escalation stops at the top tier and at an unknown ─
# Mutation caught: dropping `low not in R.TIERS` makes R.TIERS.index(low) raise
# on a recorded tier that is not a tier, and dropping `+1 >= len(R.TIERS)` makes
# R.TIERS[index + 1] raise (or invent an index past the end) for a call already
# lowered to the top tier. test_gaps20_application_resources_a.py:94 only ever
# lowers from a middle tier.

@pytest.mark.parametrize('lowered, want', [
    ('mid', {'from': 'mid', 'to': 'large'}),              # the control: one tier up
    ('large', None),                                      # already top: nothing above it
    ('no-such-tier', None),                               # garbage in the record: no escalation
], ids=('mid-up', 'already-top', 'unknown-tier'))
def test_escalation_stops_at_the_top_tier_and_on_an_unknown_tier(db, actors, lowered, want):
    mid, pid, tid = _world(db, actors)
    put_decision(db, actors, subject=Ref('task', tid), result='selected', mission_id=mid,
                 task_id=tid, harness_id=HARNESS, at=NOW,
                 candidates=({'lowered_to': lowered, 'eliminated_at_step': None},))
    ver = entities.Verification(id=ids.new_id('verification'), subject=Ref('task', tid),
                                verifier='code', plan_id=pid, state='FAILED')

    def stamp(tx, **_):
        tx.insert(ver, actor=actors.system)
        tx.append(new_event('verification.state_changed', Ref('verification', ver.id),
                            actors.system, payload={'state': 'FAILED'}))
        iso = resources._iso(NOW + 60)                    # the failure is after the route
        tx.conn.execute('UPDATE verifications SET created_at = ?, updated_at = ? WHERE id = ?',
                        (iso, iso, ver.id))
    do(db, stamp)
    task = SimpleNamespace(id=tid, plan_id=pid)
    assert read(db, resources._escalation, task) == want


# ── 7. resources.py:570-571 — only a route the O7 breaker eliminated makes a wait ─
# Mutation caught: dropping the `any(c.get('eliminated_at_step') == 'breaker')`
# test makes any blocked decision with a future `unblock_at` hold the task out
# of routing (O7), even one blocked for a reason the breaker knows nothing
# about. The existing route_wait tests
# (test_gaps3_core_application_resources_breaker.py:261, :265) only ever write
# blocked decisions whose candidates carry the breaker step.

def test_route_waits_only_for_a_breaker_elimination(db, actors):
    mid, _pid, tid_a = _world(db, actors)
    tid_b = ids.new_id('task')

    def other_task(tx, **_):
        tx.insert(entities.Task(id=tid_b, plan_id=_pid, mission_id=mid, key='t2', title='T2',
                                kind='code_change', state='RUNNING', max_attempts=3),
                  actor=actors.system)
        tx.append(new_event('mission.updated', Ref('mission', mid), actors.system,
                            payload={}))
    do(db, other_task)
    unblock = NOW + 3600
    put_decision(db, actors, subject=Ref('task', tid_a), result='blocked', mission_id=mid,
                 task_id=tid_a, unblock_at=resources._iso(unblock), at=NOW,
                 candidates=({'resource': HARNESS, 'eliminated_at_step': 'capacity'},))
    put_decision(db, actors, subject=Ref('task', tid_b), result='blocked', mission_id=mid,
                 task_id=tid_b, unblock_at=resources._iso(unblock), at=NOW,
                 candidates=({'resource': HARNESS, 'eliminated_at_step': 'breaker'},))
    assert read(db, resources.route_wait, tid_b, NOW) == unblock    # the breaker: it waits
    assert read(db, resources.route_wait, tid_a, NOW) is None       # another step: no O7 wait


# ── 8. resources.py:705-710 — the terms gate reads the user's answer, nothing else ─
# Mutation caught: dropping `t is not None` raises on a harness the user never
# answered (or lets it run), and loosening `== 'permitted'` (to a truthiness or
# a membership test) makes the default `unknown` — and `refused` — permit real
# automated headless calls. Every existing test replaces `resources.terms_permit`
# wholesale (monkeypatched in test_execution_units, test_gaps25_manager_a,
# test_pins_core_execution_manager); none calls the real one.

class RealAdapter:
    """An adapter that is neither FakeCaller nor FakeHarness: the gate applies."""
    id = 'realprov'


@pytest.mark.parametrize('row, want', [
    (None, False), ('permitted', True), ('refused', False), ('unknown', False),
], ids=('unanswered', 'permitted', 'refused', 'unknown'))
def test_terms_permit_reads_the_users_answer_and_nothing_else(db, actors, row, want):
    if row is not None:
        def seed(tx, **_):
            tx.insert(entities.ProviderTerms(id=RealAdapter.id, headless=row),
                      actor=actors.system)
            tx.append(new_event('provider_terms.decided', Ref('provider_terms', RealAdapter.id),
                                actors.system, payload={'headless': row}))
        do(db, seed)
    assert read(db, resources.terms_permit, RealAdapter()) is want


def test_terms_permit_exempts_the_scripted_adapters_only_by_class():
    from archeus.harnesses.fake import FakeCaller, FakeHarness
    assert resources.terms_permit(None, FakeCaller('gate-fake')) is True
    assert resources.terms_permit(None, FakeHarness('gate-fake')) is True
