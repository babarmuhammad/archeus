"""T-1075 end to end (owner 118, 123): a CONSTRAINED account routes a task one model tier
down; a failed verification of that attempt routes the retry one tier up, once, and the
RouteDecision records both. The pure half is test_t1075_tier_lowering (unit)."""

from archeus.core.application import lifecycle, verification as V
from archeus.core.domain import entities
from archeus.harnesses.base import ModelInfo
from archeus.harnesses.fake import FakeHarness

from v1.integration.test_policy import task
from v1.integration.test_provenance import _verify
from v1.integration.test_routing import Rig

EFFORTS = ('low', 'medium', 'high')
MODELS = (ModelInfo('m-small', 'small'), ModelInfo('m-mid', 'mid'), ModelInfo('m-large', 'large'))


def _rig(db, constrained):
    rig = Rig(db, adapters=[FakeHarness(models=MODELS, efforts=EFFORTS)])
    acct = rig.account('A')
    if constrained:
        def near_ceiling(tx, *, actor):
            lifecycle.fire(tx, entities.Account, acct, 'near_ceiling', actor=actor,
                           reason='test: near its ceiling')
        rig.do(near_ceiling)
    return rig


def _attempt(rig, mid, verdict):
    """One attempt of t1, its verification recorded as *verdict*; returns its execution."""
    out = rig.dispatch(mid)
    v, e = _verify(rig, out)
    rig.do(V.record, missions=rig.missions, verification_id=v.id,
           checks=[{'name': 'tests', 'kind': 'command', 'result': verdict}])
    return e


def _decisions(rig, mid):
    return rig.rds(mission_id=mid)                  # oldest first


def test_a_failed_check_on_a_lowered_attempt_retries_once_one_tier_up_and_is_recorded(db):
    rig = _rig(db, constrained=True)
    mid = rig.ready(task('t1', 'write_repo', min_model_tier='mid', effort='high'))
    e1 = _attempt(rig, mid, 'fail')
    e2 = _attempt(rig, mid, 'pass')
    first, retry = _decisions(rig, mid)
    assert (e1.model, e1.effort) == ('m-small', 'high')
    assert (first.model, first.requirements.get('escalated_from')) == ('m-small', None)
    assert (retry.model, retry.effort) == ('m-mid', 'high')
    assert retry.requirements['escalated_from'] == 'small'
    assert retry.requirements['min_model_tier'] == 'mid'
    assert 'one tier up, to mid, after a failed small-tier verification' in retry.explanation
    assert (e2.model, e2.effort) == ('m-mid', 'high')


def test_a_passed_check_on_a_lowered_attempt_retries_nothing(db):
    rig = _rig(db, constrained=True)
    mid = rig.ready(task('t1', 'write_repo', min_model_tier='mid'))
    _attempt(rig, mid, 'pass')
    (only,) = _decisions(rig, mid)
    assert only.model == 'm-small' and 'escalated_from' not in only.requirements


def test_a_failed_check_on_an_attempt_that_was_not_lowered_escalates_nothing(db):
    rig = _rig(db, constrained=False)
    mid = rig.ready(task('t1', 'write_repo', min_model_tier='mid'))
    _attempt(rig, mid, 'fail')
    rig.dispatch(mid)
    first, retry = _decisions(rig, mid)
    assert (first.model, retry.model) == ('m-mid', 'm-mid')
    assert 'escalated_from' not in retry.requirements
