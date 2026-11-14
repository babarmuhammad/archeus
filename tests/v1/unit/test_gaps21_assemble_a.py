"""T-1693: budget, empty-query and ordering probes for context assemble.

Covered, not repeated here: the budget boundary and carry, conflicts, recency
clamping, memory_text, the subject and level guards. Pure select() and _recency only.
"""

import pytest

from archeus.core.context import assemble as A
from archeus.core.context import levels as P


def _cand(kind, ident, text, level='L1', store='state'):
    return A._cand({'kind': kind, 'id': ident, 'version': 1}, level, store, kind.upper(), kind,
                   ident, None, text, 'explicit', 'probe')


def _gathered(query, cands):
    return {'workspace_id': 'wsp', 'project_id': None, 'query': query, 'as_of_seq': 0,
            'as_of_at': None, 'candidates': cands, 'excluded': [], 'missing_information': []}


def test_a_bare_date_is_read_as_utc_midnight_for_recency():
    want = 1 - 3 / P.HISTORY_WINDOW_DAYS
    assert A._recency('2026-09-21', '2026-09-24T00:00:00.000Z') == pytest.approx(want)
    assert A._recency('2026-09-21T00:00:00', '2026-09-24T00:00:00.000Z') == pytest.approx(want)


def test_an_explicit_empty_query_wins_over_the_subject_query():
    g = _gathered('dashboard', [_cand('knowledge_item', 'kno_a', 'the dashboard ships dark',
                                      store='knowledge')])
    pkg = A.select(g, query='')
    assert pkg['query'] == ''
    assert pkg['items'][0]['signals']['lex'] == 0


def test_no_levels_in_scope_chooses_nothing_and_names_every_candidate_as_out_of_scope():
    g = _gathered('x', [_cand('project', 'p1', 'alpha', level='L1'),
                        _cand('mission', 'm1', 'beta', level='L0')])
    pkg = A.select(g, levels=())
    assert pkg['items'] == [] and pkg['levels'] == []
    assert pkg['budget']['used_tokens'] == 0
    assert sorted(e['reason'] for e in pkg['excluded']) == [
        'level L0 is not in scope', 'level L1 is not in scope']
    assert all(v == {'limit_tokens': 0, 'used_tokens': 0}
               for v in pkg['budget']['levels'].values())


def test_candidates_tied_on_level_store_and_relevance_order_by_ref_kind_then_id():
    g = _gathered('', [_cand('project', 'p9', 'same'), _cand('mission', 'm1', 'same')])
    pkg = A.select(g)
    assert [i['ref']['id'] for i in pkg['items']] == ['m1', 'p9']
