"""T-1765: probes for `archeus/core/application/authorization.py` branches that no
test in tests/v1 pins. Read against the existing gap files first: GAP 1-10 of
test_gaps_core_application_authorization_b.py, the a-file of the same name,
test_fix_authorization.py and the gaps3 authorization files already cover the
step-up proof of a local client, the DENY at approve time, the missing principal
row, the unknown scope_ref and the expiry edges. What is left:

PROBE 1  authorization.py:572-576 `_principal` and :665 `decide`: a REVOKED device's
         principal still decides an approval (strict xfail, see the test).
PROBE 2  authorization.py:574 `_principal`: a brain or an execution principal is refused
         the decision, and nothing is written.
PROBE 3  authorization.py:574 `_principal`: a user device without `approve` is refused
         the decision, and nothing is written.
PROBE 4  authorization.py:959-963 `create_rule`: a device with `approve` but not `admin`
         is refused before the owner row is inserted (no User, no PolicyRule).
PROBE 5  authorization.py:1019-1022 `set_profile`: the same device is refused the
         user's autonomy profile, which stays as it was.
PROBE 6  authorization.py:851-852 `gate_start`: a DENY on mission.start waits and
         writes neither a PolicyDecision nor an Approval.
PROBE 7  authorization.py:586-596 `_step_up_valid`: a paired client that offers no
         proof cannot step up a plan approval, and the move is rolled back.
PROBE 8  authorization.py:1147-1157 `simulate` / domain/actions.py:62-64: an action
         class outside the vocabulary is refused, never judged as allowed.

The fixtures are the real SQLite database of `archeus_home` (conftest.py) and the
Rig of test_policy.py. Nothing spawns a process, and nothing reads the network or a
real home directory.
"""

import pytest

from archeus.core import ports
from archeus.core.application import authorization, commands, lifecycle
from archeus.core.domain import entities
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from v1.integration.test_policy import AUTO, Rig, task

PIN = '123456'
TOKEN = 'a' * 64


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def r(db):
    return Rig(db)


def _device(r, scopes, pin=PIN, origin='paired', platform='web'):
    out = r.do(commands.register_device, who=r.system, name='browser', platform=platform,
               origin=origin, token_hash=TOKEN, scopes=scopes,
               pin_hash=None if pin is None else commands.hash_pin(pin))
    return out, Ref('user_device', out['principal_id'])


def _waiting_plan(r):
    mid = r.mission()
    r.propose(mid, task('t1', 'deploy'))
    return mid, r.pending(mid)


# PROBE 1: authorization.py:572-576 checks only the principal's kind and scopes, so a
# REVOKED device still decides. commands.py:165-168 revokes the device row and its tokens,
# and nothing the decision path reads looks at the device's state. The premise is the
# state machine: a REVOKED device is no longer a client (states.py:342 ACTIVE -> REVOKED).
@pytest.mark.xfail(strict=True, reason=(
    "authorization.py:572-576 _principal checks only the principal's kind and scopes; "
    "a REVOKED device's principal still decides (commands.py:165-168 revokes the device "
    "and its tokens, not the principal's scopes, and decide at :665 never reads the "
    "device's state)"))
def test_a_revoked_device_may_not_decide_an_approval(r):
    mid, a = _waiting_plan(r)
    out, who = _device(r, ('observe', 'approve'))
    r.do(commands.revoke_device, who=r.system, device_id=out['device_id'])
    with pytest.raises(authorization.NotPermitted):
        r.decide(a, who=who, step_up=PIN)
    assert r.one(entities.Approval, id=a.id).state == 'PENDING'
    assert r.m(mid).state == 'APPROVAL_REQUIRED'


def test_a_brain_or_an_execution_is_refused_the_decision_and_nothing_is_written(r):
    _mid, a = _waiting_plan(r)
    head = r.head()
    for who in (r.brain, r.execution):
        with pytest.raises(authorization.NotPermitted):
            r.decide(a, who=who)
    assert r.head() == head
    assert r.one(entities.Approval, id=a.id).state == 'PENDING'


def test_a_user_device_without_the_approve_scope_is_refused_and_writes_nothing(r):
    _mid, a = _waiting_plan(r)
    head = r.head()
    with pytest.raises(authorization.NotPermitted):
        r.decide(a, who=r.control)
    assert r.head() == head
    assert r.one(entities.Approval, id=a.id).state == 'PENDING'


def test_approve_does_not_grant_admin_so_no_rule_or_owner_row_is_written(r):
    _out, who = _device(r, ('observe', 'approve'), pin=None, origin='local')
    users, rules = len(r.all(entities.User)), len(r.all(entities.PolicyRule))
    with pytest.raises(authorization.NotPermitted):
        r.do(authorization.create_rule, who=who, scope_level='USER', action_class='deploy',
             decision='ASK')
    assert len(r.all(entities.User)) == users
    assert len(r.all(entities.PolicyRule)) == rules


def test_approve_does_not_grant_admin_so_the_user_profile_is_unchanged(r):
    _out, who = _device(r, ('observe', 'approve'), pin=None, origin='local')
    before = [u.autonomy_profile for u in r.all(entities.User)]
    with pytest.raises(authorization.NotPermitted):
        r.do(authorization.set_profile, who=who, scope='user', profile='autonomous')
    assert [u.autonomy_profile for u in r.all(entities.User)] == before


def test_a_denied_start_waits_and_records_neither_a_decision_nor_an_approval(db):
    r = Rig(db, policy=ports.FixedPolicy(by_class={'mission.start': 'DENY'}))
    mid = r.do(commands.create_mission, who=r.user, title='M', objective='o',
               success_criteria=[AUTO])['id']
    decisions = len(r.all(entities.PolicyDecision))
    approvals = len(r.all(entities.Approval))
    out = r.do(r.authz.gate_start, mission_id=mid)
    assert out == {'started': False, 'waiting': 'policy_denied'}
    assert r.m(mid).state == 'CREATED'
    assert len(r.all(entities.PolicyDecision)) == decisions
    assert len(r.all(entities.Approval)) == approvals


def test_a_paired_client_that_offers_no_proof_cannot_step_up_and_the_move_rolls_back(r):
    _mid, a = _waiting_plan(r)
    _out, who = _device(r, ('observe', 'approve'))
    head = r.head()
    with pytest.raises(lifecycle.GuardFailed, match='step-up'):
        r.decide(a, who=who)
    assert r.head() == head
    assert r.one(entities.Approval, id=a.id).state == 'PENDING'


def test_an_action_class_outside_the_vocabulary_is_refused_not_judged_allowed(r):
    with r.db.read() as conn:
        with pytest.raises(ValueError, match='unknown action class'):
            r.authz.simulate(conn, now='2026-11-14T00:00:00.000Z',
                             action={'class': 'telepathy', 'target': 'x'})
