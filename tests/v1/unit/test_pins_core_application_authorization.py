"""T-406: hand mutants of `archeus/core/application/authorization.py` that no existing test kills.

Every test names one condition of the module (file:line, with the verdict on all twenty, in the
T-406 report) and fails when that condition is inverted, removed or loosened. Conditions the
repo's existing suites already kill are listed as COVERED in that report and are not repeated
here; only the UNCOVERED ones get a test below.

Same seams as the sibling unit tests of the application layer
(tests/v1/unit/test_gaps_core_application_authorization_a.py, whose seeded world the dispatch
probe reuses; tests/v1/integration/test_gaps3_core_application_authorization_a.py, whose
`world` the live-row probes inspired): the real database on the test's own `ARCHEUS_HOME`
(the autouse fixture of tests/v1/conftest.py) for the command-level probe, and pure
`SimpleNamespace` fakes with `rows.where` / `intact` / `plan_hash` monkeypatched for the
read-side probes. No process, no network, no OS call, no sleep, no clock, no localized text:
every value compared here is one the test wrote itself.
"""

import contextlib
from types import SimpleNamespace

import pytest

from archeus.core.application import authorization
from archeus.core.domain import entities
from v1.unit.test_gaps_core_application_authorization_a import (
    _check_dispatch,
    _decisions,
    _row,
    _world,
)

#: the reason check_dispatch records when the plan carries no authorisation at all
#: (authorization.py:558-560) — the exact string the operator is shown (§12.2)
NO_AUTHORISATION = 'plan v1 has no authorisation (it was never approved under a real policy)'


# ── the ask of a plan nobody ever approved under a real policy ────────────────
# authorization.py:557-560 — `why = ([i['reason'] for i in uncovered] or
# ['plan v%d has no authorisation ...' % plan.plan_version])`. Every existing
# dispatch probe (test_gaps_core_application_authorization_a.py:240,
# test_t150_gaps.py:486, test_r52_core_authorization_3.py) asks with at least
# one ASK item, so the `or [...]` operand is evaluated by no test in the repo:
# deleting it (reason becomes the empty join `''`) or rewording the fail-closed
# explanation survives the whole suite. The control below — the same world with
# an APPROVED plan, which must come back `covered` with the `may dispatch`
# reason — is what proves the refusal is the plan's missing approval and not a
# broken digest, an ASK item or a denied class.

def test_a_task_whose_plan_was_never_approved_is_asked_for_with_that_reason():
    """authorization.py:533 (`plan_ok = whole and plan.state == 'APPROVED'`) and
    557-560 (the fallback reason) — a PROPOSED plan, an all-ALLOW task and no
    approval row: nothing to cover the dispatch, no item to blame, so the
    recorded ASK must say the plan itself was never authorised."""
    db, _u, sys_ref, k = _world(classes=('read',), plan_state='PROPOSED', approvals=())
    try:
        out = _check_dispatch(db, sys_ref, k)
        assert out['outcome'] == 'asked'
        (d,) = _decisions(db, mission_id=k['mid'])
        assert (d.decision, d.outcome, d.stage) == ('ASK', 'asked', 'dispatch')
        assert d.reason == NO_AUTHORISATION      # not '', not an item's reason
        assert all(i['decision'] == 'ALLOW' for i in d.items)   # no item to blame
        a = _row(db, entities.Approval, out['approval_id']).entity
        assert (a.kind, a.state, a.mission_id) == ('task', 'PENDING', k['mid'])
        assert _row(db, entities.Mission, k['mid']).entity.state == 'BLOCKED'
    finally:
        db.close()


def test_a_task_of_a_plan_approved_under_a_policy_is_covered_and_asks_no_one():
    """The control for the probe above (same seams, plan APPROVED): with the
    plan's own approval the same all-ALLOW task dispatches `covered`, the
    recorded reason is the `may dispatch` one (authorization.py:546-550), no
    approval row is created and the mission is not blocked. Kills a mutated
    `plan_ok` that never becomes True — the fallback probe alone would still
    pass with everything always asked."""
    db, _u, sys_ref, k = _world(classes=('read',), plan_state='APPROVED', approvals=())
    try:
        out = _check_dispatch(db, sys_ref, k)
        assert out['outcome'] == 'covered'
        (d,) = _decisions(db, mission_id=k['mid'])
        assert (d.decision, d.outcome) == ('ALLOW', 'covered')
        assert d.reason == 'task t1 may dispatch under plan v1'
        assert _decisions(db, mission_id=k['mid'], stage='dispatch') == [d]
        with db.read() as r:
            assert authorization.rows.where(r, entities.Approval, mission_id=k['mid']) == []
        assert _row(db, entities.Mission, k['mid']).entity.state == 'EXECUTING'
    finally:
        db.close()


# ── the approve guard reads the LAST approval row of the plan's identity ─────
# authorization.py:256-257 — `got = rows.where(conn, entities.Approval,
# action_hash=plan_hash(conn, plan)); return got[-1].entity.state if got else
# None`. Every existing reading (test_gaps_core_application_authorization_a.py:190,
# test_gaps3_core_application_authorization_a.py:306-330) seeds exactly ONE row
# for the identity, where `got[-1]` and `got[0]` agree; the re-ask flow leaves
# several rows of one plan identity behind (a REJECTED one, then a fresh row
# that gets APPROVED), and reading the first row then answers the mission's
# `approve` guard (D10) with a refusal the user already replaced. The lookup is
# keyed on the RECOMPUTED hash, not the stored digest (D10 again): an approval
# recorded for a different content must never be found by digest equality.

def _arow(state):
    return SimpleNamespace(entity=SimpleNamespace(state=state))


@pytest.mark.parametrize('states, want', [
    (['REJECTED', 'APPROVED'], 'APPROVED'),
    (['APPROVED', 'REJECTED'], 'REJECTED'),
    (['SUPERSEDED'], 'SUPERSEDED'),
], ids=['approved-last', 'rejected-last', 'single-row-passthrough'])
def test_the_newest_approval_row_of_a_plan_identity_answers_the_approve_guard(monkeypatch,
                                                                              states, want):
    """authorization.py:256-257 (`got[-1].entity.state`): the last-inserted row
    of the plan identity is the answer, and it is looked up by the recomputed
    `plan_hash` — here deliberately unlike the stored digest, so keying the
    lookup on `plan.digest` fails the kwargs assertion instead of passing."""
    seen = {}

    def fake_where(conn, cls, **kw):
        seen['cls'] = cls
        seen['kw'] = kw
        return [_arow(s) for s in states]

    monkeypatch.setattr(authorization.rows, 'where', fake_where)
    monkeypatch.setattr(authorization, 'intact', lambda conn, plan: True)
    monkeypatch.setattr(authorization, 'plan_hash', lambda conn, plan: 'a' * 64)
    plan = SimpleNamespace(id='pl_1', digest='d' * 64)
    assert authorization.plan_approval_state(None, plan) == want
    assert seen['cls'] is entities.Approval
    assert seen['kw'] == {'action_hash': 'a' * 64}   # recomputed, never plan.digest


def test_a_plan_that_cannot_be_recomputed_or_never_authorized_answers_no_state(monkeypatch):
    """authorization.py:253-255 (the None guards) and 257 (`if got else None`):
    a missing plan, a plan with no digest and a plan whose rows do not recompute
    are refused before the approval table is opened — a mutated guard that
    consults the table anyway fails the call counter — and an identity with no
    approval rows at all answers None rather than a state."""
    calls = []
    monkeypatch.setattr(authorization.rows, 'where',
                        lambda *a, **k: calls.append(a) or [])
    monkeypatch.setattr(authorization, 'intact', lambda conn, plan: True)
    assert authorization.plan_approval_state(None, None) is None
    assert authorization.plan_approval_state(None, SimpleNamespace(id='pl_1', digest='')) is None
    monkeypatch.setattr(authorization, 'intact', lambda conn, plan: False)
    assert authorization.plan_approval_state(None, SimpleNamespace(id='pl_1', digest='d' * 64)) \
        is None
    assert calls == []                                # the table was never opened
    monkeypatch.setattr(authorization, 'intact', lambda conn, plan: True)
    monkeypatch.setattr(authorization, 'plan_hash', lambda conn, plan: 'a' * 64)
    assert authorization.plan_approval_state(None, SimpleNamespace(id='pl_1', digest='d' * 64)) \
        is None
    assert len(calls) == 1                            # the no-rows identity did consult it


# ── paired is Core's origin record — with the pre-P15 platform rule kept ─────
# authorization.py:592 — `return device.origin == 'paired' or
# device.platform in PAIRED_PLATFORMS`. The existing probes pin one half each
# only through `decide` with devices registered by `commands.register_device`,
# which always writes an origin: test_gaps_core_application_authorization_b.py
# GAP 3 proves origin alone pairs (a `web` browser), and no test in the repo
# ever holds a device whose origin is NOT 'paired' while its platform is
# 'ios'/'android' — the legacy clause (clients registered before P15 recorded
# an origin) is evaluated false-side only. Dropping the `or platform` clause
# un-pairs every pre-P15 phone (its PIN then answers nothing), and collapsing
# the `or` into `and` un-pairs every paired browser; both survive the suite.

@pytest.mark.parametrize('origin, platform, paired', [
    ('paired', 'web', True),
    ('paired', 'ios', True),
    ('installed', 'ios', True),
    ('installed', 'android', True),
    (None, 'ios', True),
    (None, 'web', False),
    ('installed', 'web', False),
    ('installed', 'desktop', False),
    ('Paired', 'web', False),
], ids=['paired-web', 'paired-ios', 'legacy-ios', 'legacy-android', 'originless-ios',
        'originless-web', 'installed-web', 'installed-desktop', 'origin-is-exact'])
def test_a_pre_p15_phone_is_paired_by_its_platform_alone(origin, platform, paired):
    """authorization.py:592: the origin record OR the legacy platform; each
    operand alone is a mutation (an `and` refuses paired browsers, dropping the
    platform clause refuses originless phones, and `== 'paired'` loosened to a
    case-insensitive or substring match fails 'Paired')."""
    device = SimpleNamespace(origin=origin, platform=platform)
    assert authorization.is_paired(device) is paired


def test_only_the_actors_paired_devices_are_asked_for_a_proof(monkeypatch):
    """authorization.py:595-597 (`_paired_devices`: rows.where on the ACTOR,
    then `if is_paired(d.entity)`) — the filter `pin_verdict` (603-607) and
    `_step_up_valid` (610-617) decide "local" vs "needs a proof" from. An
    unpaired `web` device of the actor must drop out (its absent PIN would
    otherwise veto every step-up through `all(...)`), an originless `ios` one
    must remain (it is paired the legacy way), and the lookup must stay keyed
    on the acting principal."""
    seen = {}
    devices = [SimpleNamespace(id='dv_1', origin='paired', platform='web'),
               SimpleNamespace(id='dv_2', origin='installed', platform='web'),
               SimpleNamespace(id='dv_3', origin=None, platform='android')]
    monkeypatch.setattr(authorization.rows, 'where',
                        lambda conn, cls, **kw: seen.update(cls=cls, kw=kw)
                        or [SimpleNamespace(entity=d) for d in devices])
    got = authorization._paired_devices(None, SimpleNamespace(id='pr_1'))
    assert [d.id for d in got] == ['dv_1', 'dv_3']
    assert seen['cls'] is entities.Device
    assert seen['kw'] == {'principal_id': 'pr_1'}


def test_pin_verdict_maps_a_paired_device_id_to_its_principal(monkeypatch):
    """authorization.pin_verdict (owner answer 410): the API actor may be a device id;
    the device is mapped to its principal before the paired devices are listed, so the
    PIN of the device's own principal is the one checked."""
    from archeus.core.application import commands
    dev = SimpleNamespace(id='dv_1', principal_id='pr_1', origin='paired', platform='web',
                          pin_hash='H')
    seen = {}
    monkeypatch.setattr(authorization.rows, 'get',
                        lambda conn, cls, key: SimpleNamespace(entity=dev)
                        if cls is entities.Device and key == 'dv_1' else None)
    monkeypatch.setattr(authorization.rows, 'where',
                        lambda conn, cls, **kw: seen.update(kw=kw)
                        or [SimpleNamespace(entity=dev)])
    monkeypatch.setattr(commands, 'pin_matches', lambda h, proof: (h, proof) == ('H', 'P'))
    db = SimpleNamespace(read=lambda: contextlib.nullcontext(None))
    assert authorization.pin_verdict(db, SimpleNamespace(id='dv_1'), 'P') is True
    assert seen['kw'] == {'principal_id': 'pr_1'}
