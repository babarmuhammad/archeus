"""T-3237: one unreadable `observed_at` in one candidate must not kill the package.

`_recency` is one term of the score and already answers `0.0` for a missing
stamp; a stamp that is present but unreadable is the same epistemic state and
must degrade the same way (the fail-open-for-unreadable-value rule the module's
own neighbours follow, e.g. `limit_passed` in executions.py). Today the bare
`_when` call raises out of `select()` and the mission loses its whole context
over one string no one can read.

Pure select() and _recency only: no database, no model, no process, no
network, no home, no clock. The probes construct the row rather than observe
one; the rig is copied from tests/v1/unit/test_context_units.py.
"""

import pytest

from archeus.core.context import assemble as A
from archeus.core.context import levels as P

AS_OF = '2026-09-25T12:00:00.000Z'


def cand(id_, level='L1', store='knowledge', text='x', authority='confirmed', stale=False,
         observed_at=AS_OF, kind='knowledge_item', **extra):
    return A._cand({'kind': kind, 'id': id_}, level, store, 'FACT', kind, id_, observed_at,
                   text, authority, 'because', stale=stale, **extra)


def gathered(cands, excluded=(), query='', missing=()):
    return {'query': query, 'as_of_at': AS_OF, 'candidates': list(cands),
            'excluded': list(excluded), 'missing_information': list(missing)}


# (a) a stamp that is present but unreadable scores no recency, it does not raise
@pytest.mark.parametrize('observed', [
    '',                          # ValueError: the empty string
    'not a timestamp',           # ValueError: prose
    '2026-13-01T00:00:00Z',      # ValueError: month 13, right-shaped and not a date
    '2026-09-21T25:61:61.000Z',  # ValueError: hour 25, minute 61, second 61
    1730000000,                  # AttributeError: not a string at all
])
def test_an_unreadable_observed_at_scores_no_recency_instead_of_raising(observed):
    assert A._recency(observed, AS_OF) == 0.0


# (b) the harm, not the symptom: one bad row costs one candidate one term
def test_one_unreadable_candidate_costs_that_candidate_its_recency_and_nothing_else():
    out = A.select(gathered([cand('kno_a', observed_at='not a timestamp'),
                             cand('kno_b', observed_at=AS_OF)]), limit_tokens=1000)
    items = {i['ref']['id']: i for i in out['items']}
    assert set(items) == {'kno_a', 'kno_b'}                    # both come back: no package loss
    assert items['kno_a']['signals']['rec'] == 0.0             # the bad row: no recency
    assert items['kno_b']['signals']['rec'] == 1.0             # the good row: untouched
    assert set(items['kno_a']['signals']) == set(P.WEIGHTS)    # every term still present


# (c) the as_of side is answered the same way; the None answers are keepers
def test_an_unreadable_as_of_is_answered_the_same_way_from_either_side():
    assert A._recency(AS_OF, 'nonsense') == 0.0
    assert A._recency(AS_OF, '') == 0.0
    assert A._recency(None, AS_OF) == 0.0                       # keeper: must not regress
    assert A._recency(AS_OF, None) == 0.0                       # keeper: must not regress


# (d) the formula is untouched for every stamp that parses (pins copied from
# test_context_units.py:55-58 and test_gaps21_assemble_a.py:23-26)
def test_the_formula_is_untouched_for_every_stamp_that_parses():
    assert A._recency(AS_OF, AS_OF) == 1.0
    assert A._recency('2026-09-21T12:00:00.000Z', AS_OF) == pytest.approx(3 / 7)
    assert A._recency('2026-09-01T12:00:00.000Z', AS_OF) == 0.0
    assert A._recency(None, AS_OF) == 0.0
    # a bare date is UTC midnight (the comment at assemble.py:_when's return)
    want = 1 - 3 / P.HISTORY_WINDOW_DAYS
    assert A._recency('2026-09-21', '2026-09-24T00:00:00.000Z') == pytest.approx(want)


# (e) the degraded term is neither a bonus nor a veto and swallows no other term
def test_an_unreadable_stamp_never_becomes_a_bonus_and_never_an_exclusion():
    out = A.select(gathered([cand('kno_a', observed_at='not a timestamp'),
                             cand('kno_c', observed_at='', stale=True)]), limit_tokens=1000)
    items = {i['ref']['id']: i for i in out['items']}
    assert 'kno_a' in items                                 # a low score is not a veto
    assert items['kno_a']['signals']['rec'] == 0.0          # never 1.0 ...
    assert items['kno_a']['signals']['rec'] >= 0.0          # ... and never negative
    assert 'kno_c' in items
    assert items['kno_c']['signals']['rec'] == 0.0
    assert items['kno_c']['signals']['stale'] == 1.0        # a degraded term swallows nothing
