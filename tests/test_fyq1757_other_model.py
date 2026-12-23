"""fyq1757 (owner Q449): which model answered a call, and how the router picks another one."""

import pytest

from archeus.core.routing import router as R
from archeus.harnesses.calls import _answered

CLAUDE = [{'id': i, 'tier': t} for i, t in (
    ('haiku', 'small'), ('sonnet', 'mid'), ('opus', 'large'), ('fable', 'large'),
    ('claude-opus-5-6', 'large'), ('claude-sonnet-5-6', 'mid'))]


def _pick(offers, barred, **req):
    c = {'_h': {'id': 'h', 'efforts': []}, '_a': {'models': offers}, 'harness': 'h', 'model': None}
    why = R._model(c, dict({'forbidden': {'models': barred}}, **req), {})
    return why or c['model']


@pytest.mark.parametrize('answered,picked', [
    ('claude-opus-5-6', 'sonnet'), ('opus', 'sonnet'), ('claude-sonnet-5-6', 'opus'),
    ('claude-haiku-5-5', 'sonnet')])
def test_another_family_is_picked_and_not_the_smallest(answered, picked):
    assert _pick(CLAUDE, [answered]) == picked


def test_a_preferred_model_is_kept_unless_it_is_the_barred_one():
    assert _pick(CLAUDE, ['opus'], models={'h': 'haiku'}) == 'haiku'
    assert _pick(CLAUDE, ['claude-opus-5-6'], models={'h': 'opus'}) == 'sonnet'


def test_the_same_model_behind_a_provider_name_is_the_same():
    pi = [{'id': 'anthropic/claude-opus-5-6', 'tier': None}, {'id': 'openai/gpt-x', 'tier': None}]
    assert _pick(pi, ['claude-opus-5-6']) == 'openai/gpt-x'
    assert _pick(pi[:1], ['opus']) == 'offers no other model of tier any'


def test_no_bar_leaves_the_harness_its_default():
    assert _pick(CLAUDE, []) is None


@pytest.mark.parametrize('envelope,model', [
    ({'modelUsage': {'claude-haiku-5-5': {'outputTokens': 9},
                     'claude-opus-5-6': {'outputTokens': 179}}}, 'claude-opus-5-6'),
    ({'modelUsage': {}}, None), ({'modelUsage': {'x': {'outputTokens': 'many'}}}, None),
    ({'modelUsage': ['x']}, None), ({}, None), (None, None)])
def test_the_model_that_answered_is_the_one_with_the_most_output(envelope, model):
    assert _answered(envelope) == model
