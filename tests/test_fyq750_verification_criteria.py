"""Verification.criteria: a reading's index and text are checked, not only result and check.

Finding fyq750 #415-4. The loop checked result and check only, so a reading with a non-string
text or a bad index was stored. Every producer sets an int index and a str text.
"""
import pytest

from archeus.core.domain import entities as E, ids
from archeus.core.domain.values import Ref


def _verification(**kw):
    kw.setdefault('subject', Ref('task', ids.new_id('task')))
    kw.setdefault('verifier', 'code')
    return E.Verification(id=ids.new_id('verification'), **kw)


@pytest.mark.parametrize('reading', [
    {'index': 0, 'text': 'works', 'check': 'automatic', 'result': 'satisfied'},
    {'index': 3, 'text': 'owner agrees', 'check': 'human', 'result': 'unknown'},
    {'index': 0, 'text': '', 'check': 'automatic', 'result': 'satisfied'},
    {'text': 'x', 'check': 'automatic', 'result': 'satisfied'},
], ids=['shaped', 'human-unknown', 'blank-text', 'no-index'])
def test_a_well_shaped_reading_still_builds(reading):
    assert _verification(criteria=(reading,)).criteria == (reading,)


@pytest.mark.parametrize('reading', [
    {'index': 0, 'text': 123, 'check': 'automatic', 'result': 'satisfied'},
    {'index': '0', 'text': 'x', 'check': 'automatic', 'result': 'satisfied'},
    {'index': True, 'text': 'x', 'check': 'automatic', 'result': 'satisfied'},
    {'index': -1, 'text': 'x', 'check': 'automatic', 'result': 'satisfied'},
], ids=['text-int', 'index-str', 'index-bool', 'index-negative'])
def test_a_reading_with_a_bad_index_or_text_is_refused(reading):
    with pytest.raises(ValueError, match='criterion reading is'):
        _verification(criteria=(reading,))


def test_a_bad_result_is_still_refused_with_the_same_message():
    with pytest.raises(ValueError, match='criterion reading is'):
        _verification(criteria=({'index': 0, 'text': 'x', 'check': 'automatic',
                                 'result': 'nope'},))
