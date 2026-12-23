"""fyq1757 (owner Q449): which model answered a call, and how the router picks another one."""

import pytest

from archeus.core.routing import router as R
from archeus.harnesses.calls import _took_part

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


@pytest.mark.parametrize('envelope,models', [
    ({'modelUsage': {'claude-haiku-5-5': {'outputTokens': 400},
                     'claude-opus-5-6': {'outputTokens': 179}}}, ('claude-haiku-5-5', 'claude-opus-5-6')),
    ({'modelUsage': {}}, ()), ({'modelUsage': ['x']}, ()), ({}, ()), (None, ())])
def test_every_model_that_took_part_is_reported(envelope, models):
    assert _took_part(envelope) == models


def test_a_busy_helper_does_not_let_the_reviewer_check_itself():
    assert _pick(CLAUDE, ['claude-haiku-5-5', 'claude-opus-5-6']) == 'sonnet'
