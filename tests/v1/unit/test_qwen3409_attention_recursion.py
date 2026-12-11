"""T-3409: a route body nested too deep is read as *not a route*, fail-closed.

`attention._body` (archeus/core/application/attention.py:28-36) is the one place
a `route_decisions.body` column is decoded, and its docstring promises the same
fail-closed answer an unreadable body already gets: `None`, which makes
`_no_resource` claim nothing and keeps the mission out of the "Needs you" strip.
The `except` tuple named only `(ValueError, TypeError)`, so a body written as
JSON deeply enough that the parser gives up raised `RecursionError` straight
through the helper and into the attention view — the one answer the helper is
not allowed to give (it is neither a route nor a refusal).

The tests call the helper directly, which is where the contract lives; the
trigger (`_body('[' * 100000)`) is checked twice: once as the behaviour the
caller depends on, and once as the raw `json.loads` failure the fix has to
absorb. The plain cases (an object, `'null'`, a non-object, a non-string) are
pinned alongside it so a widened `except` cannot quietly turn a real route into
`None`, or a `None` column into a crash.
"""

import json

import pytest

from archeus.core.application.attention import _body

#: deep enough that the JSON scanner exceeds the default recursion limit
DEEP = '[' * 100000


def test_the_trigger_is_a_recursion_error_from_the_parser_itself():
    """What the fix must absorb: `json.loads` does not answer this body with a
    `JSONDecodeError` (a `ValueError`, already caught) but gives up with a
    `RecursionError`, which the base `except` tuple let through."""
    with pytest.raises(RecursionError):
        json.loads(DEEP)


def test_a_body_nested_too_deep_is_answered_not_a_route():
    """accept: `_body('[' * 100000)` is None. At base 95a3b91e this raises, so
    the test is red before the fix and green after it; remove `RecursionError`
    from the `except` tuple and it raises again."""
    assert _body(DEEP) is None


def test_the_same_fail_closed_answer_as_any_other_unreadable_body():
    """The branch the pin at test_gaps_core_application_attention.py:415 keeps:
    `'null'` (no body), a body that is valid JSON but not an object, and a
    column that is not text at all are all `None` — and stay `None` now that
    the `except` tuple is wider."""
    assert _body('null') is None          # the pin's case: no body
    assert _body('not json') is None      # not JSON at all
    assert _body('[1, 2]') is None        # JSON, but not an object
    assert _body('"a string"') is None    # JSON, but not an object
    assert _body(None) is None            # not text (TypeError)
    assert _body('') is None              # empty column


def test_a_real_route_still_decodes():
    """The widening must cost nothing: the object `_no_resource` reads its
    `result`, `explanation` and `unblock_at` out of is still returned as is."""
    text = json.dumps({'result': 'blocked', 'explanation': 'no eligible resource',
                       'unblock_at': '2999-01-01T15:00:00.000Z'})
    assert _body(text) == {'result': 'blocked', 'explanation': 'no eligible resource',
                           'unblock_at': '2999-01-01T15:00:00.000Z'}
