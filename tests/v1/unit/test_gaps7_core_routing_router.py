"""T-1323 — the ten highest-risk uncovered branches of archeus/core/routing/
router.py, the card's slice "lines 173-216 inclusive" of `_model` (its own
tip numbering). On THIS checkout that same code reads `def _model` 188-236,
`fits` 203-205 and the effort block 219-235 (the card's numbering sits 19-20
lines earlier), and every line number below is the CURRENT one so a reviewer
can follow it here. No source file is edited: this is branch ownership only,
and each test names the branch whose removal or inversion it catches.

Selected branches — denials and fail-closed first, then boundaries, then errors:

 1. 220, 234-235   a harness advertising an off-scale effort (turbo) and a model
    advertising only low: a required turbo refuses at the model step.
 2. 220, 234-235   several models AND several candidates: an off-scale required
    effort selects none of them and stamps no model of its own.
 3. 207-209, 220, 234-235  a chosen explicit model stating only recognised
    efforts under a harness listing an unknown one: eliminated at `model` BEFORE
    the election, while the optional form eliminates nobody.
 4. 223-229  disjoint stated sets, including a name the harness itself lists.
 5. 234-235  a required effort the harness does not list — known-unlisted and
    off-scale, over an empty and a non-empty list — refuses with the BARE reason.
 6. 230-233  a required recognised effort needing a clamp refuses in EITHER
    direction instead of substituting a level.
 7. 224, 230-231  an optional recognised effort clamps through stated ∩ harness
    ∩ EFFORTS; an off-scale stated name never enters the clamp.
 8. 223-227  an absent OR empty stated list is unspecified, not incompatible;
    a non-empty disjoint one is.
 9. 209-210  a required model refusal is reported before the effort is looked at.
10. 188-236  a refused request leaves no model or effort state behind: the next
    valid route on the same snapshot equals a fresh one.

Existing coverage, not copied: tests/v1/unit/test_gaps3_core_routing_router_a.py
(`test_a_required_effort_off_the_routers_own_scale_is_never_satisfied`: harness
(low, turbo) with an account on default models, and
`test_a_required_model_the_account_offers_but_cannot_meet_is_a_denial_not_a_substitute`)
and tests/v1/unit/test_routing_units.py / test_effort_selection.py (the clamp
downward, `effort='max'`, the stated-efforts compositions). Two of those
assertions are substring ones that two different refusals both satisfy:
test_effort_selection.py:81 (the required-effort-the-model-cannot-take test)
accepts 'does not accept effort high', which router.py:233 also produces.
Probes 4-6 therefore pin the exact sentence and the elimination step, and
probes 2-3 add the second candidate none of them has. Nothing here is a defect
on this tip: no probe needed xfail (the composition the card calls the known
xfail carries NO xfail marker in this checkout, where the gaps3 test asserts
its denial unmarked — and the card names only this file to run, so no claim is
made about that file's result), and none needed a skip. The fixture builders
are copied here (not imported) so this file stands on its own; no sibling gap
test is imported.

Pure decision logic: every input is a JSON-shaped snapshot and request. No
clock, no file, no process, no OS call; runs the same on every platform.
"""

import copy
import json

from archeus.core.routing import router as R


def _harness(id_, efforts=(), models=('m-large:large',)):
    ms = []
    for m in models:
        mid, _, tier = m.partition(':')
        ms.append({'id': mid, 'tier': tier or None, 'context_window': None})
    return {'id': id_, 'installed': True, 'capabilities': ['code_edit', 'headless', 'shell'],
            'enforcement': 'hook', 'structured_output': 'native', 'efforts': list(efforts),
            'models': ms, 'exempt': True}


def _model(id_, efforts=None, tier='large'):
    m = {'id': id_, 'tier': tier, 'context_window': None}
    if efforts is not None:
        m['efforts'] = list(efforts)
    return m


def _acct(id_, harness_id, priority=1):
    return {'id': id_, 'ref': id_, 'harness': harness_id, 'label': id_.upper(),
            'auth_kind': 'api_key', 'registered': True, 'health': 'AVAILABLE', 'why_not': None,
            'policy': {'priority': priority, 'allocation_pct': 80, 'reserve_pct': 10,
                       'brain_reserve_pct': 10, 'fallback': 'ask', 'budgets': {},
                       'project_allow': [], 'project_deny': []},
            'usage': {'windows': {'5h': 0.0}, 'age_s': 0, 'resets_at': {}},
            'ledger': {'tokens_today': 0, 'cost_today': 0, 'running': 0}}


def _snap(harnesses, accounts):
    return {'now': '2026-09-26T10:00:00.000Z', 'harnesses': harnesses, 'accounts': accounts,
            'terms': {}, 'affinity': None, 'approved_fallbacks': []}


def _call(**kw):
    return dict({'subject': 'archeus_call', 'purpose': 'brain', 'capabilities': ['headless'],
                 'structured_output': True, 'min_model_tier': None, 'models': {},
                 'preferred': {}, 'forbidden': {}, 'required': {}, 'size': None,
                 'policy': None}, **kw)


def _steps(d):
    return {c['resource']: c['eliminated_at_step'] for c in d['candidates']}


def _with_models(h, *models):
    h['models'] = list(models)
    return h


def test_a_required_off_scale_effort_refuses_when_the_model_states_only_low():
    """Kills: dropping the `effort in EFFORTS` guard of router.py:220 without
    keeping a refusal — with the harness listing turbo the effort then enters the
    stated block, whose empty intersection refuses at router.py:229 with a
    DIFFERENT sentence, so the exact reason below is what pins this branch (and
    a `fit` call reached with an allowed set of off-scale names only raises
    IndexError) — and inverting the `effort_required` test of router.py:234.
    An optional turbo on the same snapshot must still route, with no effort set."""
    h = _with_models(_harness('h', efforts=('low', 'turbo')), _model('lo', ['low']))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'lo'}, effort='turbo', effort_required=True), s)
    assert (d['result'], d['model'], d['effort']) == ('blocked', None, None)
    assert _steps(d) == {'acc_a': 'model'}
    assert d['candidates'][0]['reason'] == 'does not accept effort turbo'
    assert d['candidates'][0]['effort'] is None           # the off-scale name is never recorded
    d = R.route(_call(models={'h': 'lo'}, effort='turbo'), s)
    assert (d['selected'], d['effort']) == ('acc_a', None)


def test_several_models_never_let_an_off_scale_required_effort_pick_one_without_it():
    """Kills: a model-selection change (router.py:211-218) that returns the first
    offer ahead of the effort refusal at router.py:234-235, and dropping the
    `effort in EFFORTS` term of router.py:220 so the refusal comes from the
    stated arm at router.py:229 instead — the exact per-candidate sentence is
    what tells the two apart. With two offers, one stating only low and one
    stating low and high, a required turbo still refuses every one of them with
    no model and no effort recorded; and with a SECOND candidate whose own model
    advertises turbo itself, neither survives, so the one that could never take
    it is never preferred over it."""
    h = _with_models(_harness('h', efforts=('low', 'high', 'turbo')),
                     _model('a', ['low']), _model('b', ['low', 'high']))
    s = _snap([h], [_acct('acc_a', 'h')])
    for models in ({}, {'h': 'a'}, {'h': 'b'}):
        d = R.route(_call(models=models, effort='turbo', effort_required=True), s)
        assert (d['result'], d['selected'], d['model'], d['effort']) == (
            'blocked', None, None, None), models
        assert _steps(d) == {'acc_a': 'model'}, models
        assert [c['reason'] for c in d['candidates']] == [        # the scale leg, not 229
            'does not accept effort turbo'], models
        assert [c['effort'] for c in d['candidates']] == [None], models
    two = _snap([_with_models(_harness('h1', efforts=('low', 'turbo')),
                              _model('t', ['low', 'turbo'])),
                 _with_models(_harness('h2', efforts=('low',)), _model('l', ['low']))],
                [_acct('acc_a', 'h1'), _acct('acc_b', 'h2')])
    d = R.route(_call(effort='turbo', effort_required=True), two)
    assert (d['result'], d['selected'], d['model'], d['effort']) == (
        'blocked', None, None, None)
    assert _steps(d) == {'acc_a': 'model', 'acc_b': 'model'}
    assert [c['reason'] for c in d['candidates']] == [
        'does not accept effort turbo', 'does not accept effort turbo']
    assert [c['model'] for c in d['candidates']] == [None, None]   # nothing stamped either


def test_an_explicit_model_with_only_known_efforts_refuses_an_unknown_required_effort():
    """Kills: the effort refusal of router.py:234-235 being an after-the-fact
    downgrade instead of an elimination — a candidate the effort stops must stop
    at `model` (the step `route` writes at router.py:477-484), never be ranked at
    the election (router.py:503) — and the `effort_required` gate of router.py:234
    being dropped, which would refuse the OPTIONAL form too and block a task that
    never asked. The chosen explicit model of the priority-1 account states only
    recognised levels while its harness lists the unknown turbo; the effort it
    cannot take is a refusal, and the lower-priority account that can take it
    still runs."""
    h1 = _with_models(_harness('h1', efforts=('low', 'turbo')), _model('m1', ['low']))
    h2 = _with_models(_harness('h2', efforts=('low', 'high')), _model('m2', ['low', 'high']))
    s = _snap([h1, h2], [_acct('acc_a', 'h1'), _acct('acc_b', 'h2', priority=2)])
    want = {'h1': 'm1', 'h2': 'm2'}
    d = R.route(_call(models=want, model_required=True, effort='high', effort_required=True), s)
    assert (d['result'], d['selected'], d['model'], d['effort']) == (
        'selected', 'acc_b', 'm2', 'high')
    assert _steps(d) == {'acc_a': 'model', 'acc_b': None}          # never 'election'
    by = {c['resource']: c for c in d['candidates']}
    assert by['acc_a']['reason'] == 'does not accept effort high'
    assert (by['acc_a']['model'], by['acc_a']['effort']) == ('m1', None)
    assert d['fallback_from'] == []
    # the unknown name the harness itself advertises decides nothing: a required
    # turbo is refused for BOTH candidates by the scale leg, whichever would rank
    # first by id and priority
    d = R.route(_call(models=want, model_required=True, effort='turbo',
                      effort_required=True), s)
    assert (d['result'], d['selected'], d['model'], d['effort']) == (
        'blocked', None, None, None)
    assert _steps(d) == {'acc_a': 'model', 'acc_b': 'model'}
    assert [c['reason'] for c in d['candidates']] == [
        'does not accept effort turbo'] * 2
    # and the same request optional eliminates nobody: the priority-1 account that
    # cannot take 'high' is still the one chosen, with no effort recorded for it
    d = R.route(_call(models=want, effort='high'), s)
    assert (d['selected'], d['model'], d['effort']) == ('acc_a', 'm1', None)
    assert _steps(d) == {'acc_a': None, 'acc_b': 'election'}


def test_disjoint_stated_efforts_refuse_both_a_known_and_an_unknown_required_effort():
    """Kills: dropping the `stated and not allowed` arm of router.py:225-229, and
    dropping the `& set(EFFORTS)` term of router.py:224 — with the model stating
    only `turbo`, a name the harness also lists, the intersection without that
    term is non-empty, the branch at router.py:230 is taken and `fit` is handed
    an allowed set containing nothing the scale knows, where it raises IndexError
    (or, with a recognised extra stated, silently substitutes it). Three
    compositions: the model stating only low under a harness listing high and
    turbo, the same off-scale name required, and a model whose ONLY stated level
    is the one the harness advertises."""
    h = _with_models(_harness('h', efforts=('high', 'turbo')), _model('lo', ['low']))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'lo'}, effort='high', effort_required=True), s)
    assert (d['result'], _steps(d)) == ('blocked', {'acc_a': 'model'})
    assert d['candidates'][0]['reason'] == 'model lo accepts none of the efforts of its harness'
    assert d['candidates'][0]['effort'] is None
    d = R.route(_call(models={'h': 'lo'}, effort='turbo', effort_required=True), s)
    assert (d['result'], _steps(d)) == ('blocked', {'acc_a': 'model'})
    assert d['candidates'][0]['reason'] == 'does not accept effort turbo'
    # the stated name IS one the harness lists; being off the router's own scale
    # is alone enough to leave nothing to clamp to
    h = _with_models(_harness('h', efforts=('low', 'turbo')), _model('both', ['turbo']))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'both'}, effort='low', effort_required=True), s)
    assert (d['result'], _steps(d)) == ('blocked', {'acc_a': 'model'})
    assert d['candidates'][0]['reason'] == (
        'model both accepts none of the efforts of its harness')
    assert d['candidates'][0]['effort'] is None
    # optional: the request runs and the un-clampable level is simply not recorded
    d = R.route(_call(models={'h': 'both'}, effort='low'), s)
    assert (d['selected'], d['model'], d['effort']) == ('acc_a', 'both', None)


def test_a_required_effort_the_harness_does_not_list_refuses_and_optional_runs():
    """Kills: the `elif effort and req.get('effort_required')` leg of
    router.py:234-235 being dropped (the candidate then runs unrefused at no
    effort while the user asked for one), and its reason being given the
    'model %s does not accept effort %s' form of router.py:233 — no existing test
    tells those two sentences apart (test_effort_selection.py:81 asserts a
    substring both of them produce). Four compositions: a known level and an
    off-scale one, over a harness listing NOTHING and one listing low and
    medium, so a required effort is refused for being unlisted and not only for
    being off scale."""
    for listed in ((), ('low', 'medium')):
        h = _with_models(_harness('h', efforts=listed), _model('mdl'))
        s = _snap([h], [_acct('acc_a', 'h')])
        for effort in ('high', 'turbo'):
            d = R.route(_call(effort=effort, effort_required=True), s)
            assert (d['result'], d['effort']) == ('blocked', None), (listed, effort)
            assert _steps(d) == {'acc_a': 'model'}, (listed, effort)
            assert [c['reason'] for c in d['candidates']] == [
                'does not accept effort %s' % effort], (listed, effort)
            assert [c['effort'] for c in d['candidates']] == [None], (listed, effort)
            d = R.route(_call(effort=effort), s)
            assert (d['selected'], d['effort']) == ('acc_a', None), (listed, effort)


def test_a_required_recognised_effort_that_needs_a_clamp_refuses_instead_of_substituting():
    """Kills: dropping the `c['effort'] != effort and req.get('effort_required')`
    test of router.py:232-233, in either direction. The harness takes high, the
    model takes low and medium: a required high must not run as medium (the arm
    at router.py:230-231 alone). The second composition turns the other way: the
    model takes medium and high only, and a required LOW must not be raised into
    medium by `fit`'s lowest-allowed leg either — while the optional form of both
    still runs at the fitted level, which is what keeps the required legs from
    having quietly deleted the clamp."""
    h = _with_models(_harness('h', efforts=('low', 'medium', 'high')),
                     _model('mdl', ['low', 'medium']))
    s_down = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'mdl'}, effort='high', effort_required=True), s_down)
    assert (d['result'], d['selected'], d['effort']) == ('blocked', None, None)
    assert _steps(d) == {'acc_a': 'model'}
    assert d['candidates'][0]['reason'] == 'model mdl does not accept effort high'
    assert d['candidates'][0]['effort'] == 'medium'      # the record fits; the refusal decides
    h = _with_models(_harness('h', efforts=('low', 'medium', 'high')),
                     _model('up', ['medium', 'high']))
    s_up = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'up'}, effort='low', effort_required=True), s_up)
    assert (d['result'], d['selected'], d['effort']) == ('blocked', None, None)
    assert _steps(d) == {'acc_a': 'model'}
    assert d['candidates'][0]['reason'] == 'model up does not accept effort low'
    assert d['candidates'][0]['effort'] == 'medium'
    # optional: neither direction is a refusal any more, both run at the fitted level
    d = R.route(_call(models={'h': 'mdl'}, effort='high'), s_down)
    assert (d['selected'], d['model'], d['effort']) == ('acc_a', 'mdl', 'medium')
    d = R.route(_call(models={'h': 'up'}, effort='low'), s_up)
    assert (d['selected'], d['model'], d['effort']) == ('acc_a', 'up', 'medium')


def test_an_optional_recognised_effort_clamps_to_the_allowed_level_below_it():
    """Kills: `fit` being skipped or returning the request unchanged
    (router.py:230-231), the intersection of router.py:224 losing its harness term
    (a level the harness does not take could then be clamped to), and an
    off-scale name in the model's own list entering the allowed set — which with
    nothing else in it makes `fit` raise. An optional high on a model that takes
    low and medium runs as medium, the highest allowed level at or below it; the
    same request required still refuses (so probes 1-5 did not buy their refusal
    by weakening this), and an optional off-scale level runs with nothing set."""
    h = _with_models(_harness('h', efforts=('low', 'medium', 'high')),
                     _model('mdl', ['low', 'medium']))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'mdl'}, effort='high'), s)
    assert (d['selected'], d['model'], d['effort']) == ('acc_a', 'mdl', 'medium')
    h = _with_models(_harness('h', efforts=('low', 'medium', 'high', 'turbo')),
                     _model('wide', ['low', 'medium', 'turbo']))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'wide'}, effort='high'), s)
    assert (d['selected'], d['model'], d['effort']) == ('acc_a', 'wide', 'medium')
    d = R.route(_call(models={'h': 'wide'}, effort='high', effort_required=True), s)
    assert (d['result'], d['effort'], _steps(d)) == ('blocked', None, {'acc_a': 'model'})
    assert d['candidates'][0]['reason'] == 'model wide does not accept effort high'
    d = R.route(_call(models={'h': 'wide'}, effort='turbo'), s)
    assert (d['selected'], d['effort']) == ('acc_a', None)


def test_an_unspecified_model_effort_list_is_not_an_incompatible_one():
    """Kills: turning the `if stated and not allowed` guard of router.py:225 into
    `if not allowed` — an unspecified list would then deny a required effort the
    harness does take and block a runnable task — and the opposite, letting a
    non-empty disjoint list pass as unspecified. Four states of the model's own
    list on one harness that takes low, medium and high: key absent, key present
    and empty, a narrow list that overlaps, and a list of names the harness and
    the scale both reject."""
    h = _with_models(_harness('h', efforts=('low', 'medium', 'high')), _model('open'))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'open'}, effort='high', effort_required=True), s)
    assert (d['result'], d['selected'], d['model'], d['effort']) == (
        'selected', 'acc_a', 'open', 'high')
    assert _steps(d) == {'acc_a': None}
    h = _with_models(_harness('h', efforts=('low', 'medium', 'high')), _model('empty', []))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'empty'}, effort='high', effort_required=True), s)
    assert (d['result'], d['selected'], d['model'], d['effort']) == (
        'selected', 'acc_a', 'empty', 'high')
    # explicit and incompatible in the two different ways: a narrow list that
    # still overlaps refuses at the clamp (router.py:232-233), one that intersects
    # nothing refuses at router.py:225-229; neither is the unspecified case above
    h = _with_models(_harness('h', efforts=('low', 'medium', 'high')), _model('narrow', ['low']))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'narrow'}, effort='high', effort_required=True), s)
    assert (d['result'], _steps(d)) == ('blocked', {'acc_a': 'model'})
    assert d['candidates'][0]['reason'] == 'model narrow does not accept effort high'
    h = _with_models(_harness('h', efforts=('low', 'medium', 'high')), _model('weird', ['zap']))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'weird'}, effort='high', effort_required=True), s)
    assert (d['result'], _steps(d)) == ('blocked', {'acc_a': 'model'})
    assert d['candidates'][0]['reason'] == (
        'model weird accepts none of the efforts of its harness')
    assert d['candidates'][0]['effort'] is None


def test_a_required_model_refusal_is_reported_before_any_effort_check():
    """Kills: running the effort block (router.py:219) ahead of the required-model
    branch at router.py:209-210, and falling through that branch into the
    smallest-fit search of router.py:211-218. A model the account cannot meet and
    an off-scale effort both fail; the reason named is the model's — no effort
    wording in it, no model and no effort stamped — and dropping either
    requirement changes which sentence the account is refused with."""
    h = _with_models(_harness('h', efforts=('low', 'turbo')), _model('big', None, tier='small'))
    s = _snap([h], [_acct('acc_a', 'h')])
    d = R.route(_call(models={'h': 'big'}, model_required=True, min_model_tier='mid',
                      effort='turbo', effort_required=True), s)
    assert (d['result'], d['selected'], d['model'], d['effort']) == ('blocked', None, None, None)
    assert _steps(d) == {'acc_a': 'model'}
    c = d['candidates'][0]
    assert (c['model'], c['effort']) == (None, None)      # never chosen, nothing stamped
    assert c['reason'] == (
        'model big is not an offer of this account that meets the requirement')
    assert 'turbo' not in c['reason'] and 'effort' not in c['reason']
    # the two failures are separately attributable: without the model requirement
    # the tier speaks, and without the tier minimum the effort does
    d = R.route(_call(models={'h': 'big'}, min_model_tier='mid', effort='turbo',
                      effort_required=True), s)
    assert d['candidates'][0]['reason'] == 'offers no model of tier mid'
    d = R.route(_call(models={'h': 'big'}, model_required=True, effort='turbo',
                      effort_required=True), s)
    assert d['candidates'][0]['reason'] == 'does not accept effort turbo'


def test_a_refused_off_scale_request_leaves_nothing_behind_for_the_next_decision():
    """Kills: a route that writes the refused effort or model onto the shared
    snapshot, or that keeps a candidate list between calls (the candidate dicts
    are rebuilt per call, so the snapshot and the decision are the only evidence).
    Refused, valid, refused again on ONE snapshot object, then a request naming no
    model at all: the snapshot compares equal to its own deep copy throughout, the
    refused decisions carry no model and no effort, and every later decision is
    byte-identical to the same request routed on a fresh copy — including `why`
    and every candidate's step and reason."""
    h = _with_models(_harness('h', efforts=('low', 'high', 'turbo')),
                     _model('mdl', ['low', 'high']))
    s = _snap([h], [_acct('acc_a', 'h')])
    before = copy.deepcopy(s)
    d = R.route(_call(models={'h': 'mdl'}, effort='turbo', effort_required=True), s)
    assert (d['selected'], d['model'], d['effort']) == (None, None, None)
    assert s == before
    named = R.route(_call(models={'h': 'mdl'}, effort='low', effort_required=True), s)
    assert (named['selected'], named['model'], named['effort']) == ('acc_a', 'mdl', 'low')
    assert s == before
    again = R.route(_call(models={'h': 'mdl'}, effort='turbo', effort_required=True), s)
    assert (again['result'], again['selected'], again['model'], again['effort']) == (
        'blocked', None, None, None)
    assert s == before
    # and the next valid decision carries NOTHING from the refused one: this one
    # names no model and sets no tier minimum, so it records no model even though
    # the refused requests above stamped 'mdl' on their own candidate
    no_model = R.route(_call(effort='low', effort_required=True), s)
    assert (no_model['selected'], no_model['model'], no_model['effort']) == ('acc_a', None, 'low')
    assert _steps(no_model) == {'acc_a': None}
    assert s == before
    # every decision above is what a fresh snapshot would have decided as well
    assert named == R.route(_call(models={'h': 'mdl'}, effort='low', effort_required=True),
                            copy.deepcopy(s))
    assert no_model == R.route(_call(effort='low', effort_required=True), copy.deepcopy(s))
    assert 'lowered_to' not in json.dumps([named, again, no_model])
