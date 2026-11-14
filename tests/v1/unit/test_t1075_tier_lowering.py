"""T-1075 (owner 118, 123): a CONSTRAINED account lowers the model tier only, never the
effort; a failed verification of a lowered attempt retries once one tier up, recorded in
the decision; neither overrides the ceiling, a user's model or a required model. The pure
half: the router as a function of (requirements, snapshot)."""

from archeus.core.routing import router as R

from .test_routing_units import acct, call, harness, own, snap, task

TIERS_3 = (('m-small', 'small'), ('m-mid', 'mid'), ('m-large', 'large'))
EFFORTS = ('low', 'medium', 'high')


def _h():
    return harness('h', models=tuple('%s:%s' % m for m in TIERS_3), efforts=EFFORTS)


def _constrained(**kw):
    return snap([_h()], [acct('acc_a', 'h', health='CONSTRAINED', usage=10.0, **kw)])


def _available():
    return snap([_h()], [acct('acc_a', 'h', health='AVAILABLE', usage=10.0)])


def test_a_constrained_account_runs_the_floor_one_tier_down_and_available_runs_the_floor():
    s = _constrained()
    d = R.route(task(min_model_tier='mid', effort='high'), s)
    assert (d['selected'], d['model'], d['effort']) == ('acc_a', 'm-small', 'high')
    assert d['candidates'][0]['lowered_to'] == 'small'
    assert R.replay({'requirements': task(min_model_tier='mid', effort='high'),
                     'input_snapshot': s}) == d
    d = R.route(task(min_model_tier='mid', effort='high'), _available())
    assert (d['model'], d['effort']) == ('m-mid', 'high')
    assert 'lowered_to' not in d['candidates'][0]


def test_lowering_is_the_tier_only_so_a_requested_effort_is_never_lowered():
    d = R.route(task(min_model_tier='large', effort='high'), _constrained())
    assert (d['model'], d['effort']) == ('m-mid', 'high')
    assert d['candidates'][0]['lowered_to'] == 'mid'


def test_a_floor_already_at_the_bottom_is_not_lowered():
    d = R.route(task(min_model_tier='small'), _constrained())
    assert d['model'] == 'm-small' and 'lowered_to' not in d['candidates'][0]


def test_the_lowered_decision_says_so_in_its_explanation():
    d = R.route(task(min_model_tier='mid'), _constrained())
    assert 'Its model tier was lowered to small: the account is CONSTRAINED.' in R.explain(
        d, task(min_model_tier='mid'))


def test_lowering_never_passes_the_allocation_ceiling():
    # a task's ceiling is 60% (80 - 10 - 10); a large task projects +8, so 55% + 8 is over it
    s = snap([_h()], [acct('acc_a', 'h', health='CONSTRAINED', usage=55.0)])
    d = R.route(task(min_model_tier='mid', size='L'), s)
    assert d['selected'] is None
    assert 'is not under its 60% ceiling' in d['candidates'][0]['reason']


def test_a_model_the_user_named_keeps_the_floor_on_a_constrained_account():
    named = dict(task(min_model_tier='mid'), models={'h': 'm-mid'})
    assert R.route(named, _constrained())['model'] == 'm-mid'
    required = dict(named, model_required=True)
    assert R.route(required, _constrained())['model'] == 'm-mid'


def test_an_escalated_retry_runs_one_tier_up_and_is_not_lowered_again():
    req = task(min_model_tier='mid', effort='high', escalated_from='small')
    d = R.route(req, _constrained())
    assert (d['model'], d['effort']) == ('m-mid', 'high')
    assert 'lowered_to' not in d['candidates'][0]
    assert 'This retry goes one tier up, to mid, after a failed small-tier verification.' \
        in R.explain(d, req)
    assert R.replay({'requirements': req, 'input_snapshot': _constrained()}) == d
